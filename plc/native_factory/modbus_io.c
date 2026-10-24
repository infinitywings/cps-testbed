/* Narrow Modbus/TCP I/O adapter for the unmodified OpenPLC v4 runtime.
 * Control logic lives in CellControl.st, never in this adapter.
 * SPDX-License-Identifier: MIT
 */
#define _POSIX_C_SOURCE 200809L
#include "plugin_types.h"
#include <arpa/inet.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static plugin_runtime_args_t rt; /* init's argument is freed by the runtime. */
static int listener = -1, peer = -1, started = 0;
static atomic_int running = 0;
static pthread_t thread;
static pthread_mutex_t peer_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t output_lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned short completed_outputs[13];

/* Called by the official dispatcher only after this frame's tasks have
 * finished and their output journal has been committed. Reading the live
 * image from the network thread could otherwise flush a partially enqueued
 * copy-out (e.g. new Ack but old ClockEcho). This is an I/O snapshot, not PLC
 * control logic. Modbus output reads see one completed scan image. */
void cycle_end(void) {
    unsigned short values[13];
    rt.image_lock();
    for (unsigned i=0;i<13;++i) values[i]=rt.int_output[i] ? *rt.int_output[i] : 0;
    rt.image_unlock();
    pthread_mutex_lock(&output_lock);
    memcpy(completed_outputs,values,sizeof(values));
    pthread_mutex_unlock(&output_lock);
}

static unsigned u16(const unsigned char *p) { return ((unsigned)p[0] << 8) | p[1]; }
static void put16(unsigned char *p, unsigned x) { p[0] = x >> 8; p[1] = x & 255; }
static int read_exact(int fd, unsigned char *p, size_t n) {
    while (n && atomic_load(&running)) {
        ssize_t k = recv(fd, p, n, 0);
        if (k <= 0) { if (k < 0 && errno == EINTR) continue; return -1; }
        p += k; n -= k;
    }
    return n ? -1 : 0;
}
static int send_exact(int fd, const unsigned char *p, size_t n) {
    while (n) {
        ssize_t k = send(fd, p, n, MSG_NOSIGNAL);
        if (k <= 0) { if (k < 0 && errno == EINTR) continue; return -1; }
        p += k; n -= k;
    }
    return 0;
}
static int readable(unsigned a, unsigned n) {
    return n && n <= 125 && a + n <= (unsigned)rt.buffer_size &&
        ((a < 16 && a + n <= 16) || (a >= 64 && a + n <= 77));
}
static int writable(unsigned a, unsigned n) { return n && a < 16 && a + n <= 16; }
static unsigned request(unsigned char *p, unsigned n, unsigned char *out) {
    unsigned f = p[0], a = n >= 5 ? u16(p + 1) : 65535;
    unsigned count = n >= 5 ? u16(p + 3) : 0;
    unsigned error = 0, size = 0;
    if (f == 3 && n == 5) {
        if (!readable(a, count)) error = 2;
        else {
            out[0] = 3; out[1] = count * 2;
            if (a<16) {
                rt.image_lock();
                for (unsigned i=0;i<count;++i) put16(out+2+2*i,rt.int_input[a+i] ? *rt.int_input[a+i] : 0);
                rt.image_unlock();
            } else {
                pthread_mutex_lock(&output_lock);
                for (unsigned i=0;i<count;++i) put16(out+2+2*i,completed_outputs[a-64+i]);
                pthread_mutex_unlock(&output_lock);
            }
            size = 2 + 2*count;
        }
    } else if (f == 6 && n == 5) {
        if (!writable(a, 1)) error = 2;
        else if (rt.journal_write_int(5, a, count) != 0) error = 4;
        else { memcpy(out, p, 5); size = 5; }
    } else if (f == 16 && n >= 6) {
        if (!writable(a, count)) error = 2;
        else if (count > 123 || p[5] != 2*count || n != 6+2*count) error = 3;
        else {
            /* Sequence register zero is committed last, after all sensor data. */
            for (unsigned i = 0; i < count; ++i) {
                if (a+i == 0) continue;
                if (rt.journal_write_int(5, a+i, u16(p+6+2*i)) != 0) error = 4;
            }
            if (!error && a == 0 && rt.journal_write_int(5, 0, u16(p+6)) != 0) error = 4;
            if (!error) { memcpy(out, p, 5); size = 5; }
        }
    } else error = (f == 3 || f == 6 || f == 16) ? 3 : 1;
    if (error) { out[0] = f | 128; out[1] = error; size = 2; }
    return size;
}
static void *serve(void *unused) {
    (void)unused;
    while (atomic_load(&running)) {
        int fd = accept(listener, NULL, NULL);
        if (fd < 0) { if (errno == EINTR) continue; break; }
        struct timeval timeout = {2, 0};
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));
        pthread_mutex_lock(&peer_lock); peer = fd; pthread_mutex_unlock(&peer_lock);
        unsigned char in[260], out[260];
        while (atomic_load(&running) && !read_exact(fd, in, 7)) {
            unsigned len = u16(in+4);
            if (u16(in+2) != 0 || len < 2 || len > 254 || read_exact(fd, in+7, len-1)) break;
            memcpy(out, in, 7);
            unsigned size = request(in+7, len-1, out+7);
            put16(out+4, size+1);
            if (send_exact(fd, out, size+7)) break;
        }
        pthread_mutex_lock(&peer_lock); peer = -1; close(fd); pthread_mutex_unlock(&peer_lock);
    }
    return NULL;
}
int init(void *args) {
    if (!args) return -1;
    memcpy(&rt, args, sizeof(rt));
    const char *env = getenv("CPS_PLC_PORT");
    long port = env ? strtol(env, NULL, 10) : 15202;
    if (port < 1024 || port > 65535 || rt.buffer_size < 77 ||
        !rt.image_lock || !rt.image_unlock || !rt.journal_write_int) return -1;
    listener = socket(AF_INET, SOCK_STREAM, 0);
    int yes = 1;
    setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in address = {.sin_family = AF_INET, .sin_port = htons((unsigned)port)};
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (listener < 0 || bind(listener, (struct sockaddr *)&address, sizeof(address)) || listen(listener, 4)) {
        if (listener >= 0) close(listener);
        listener = -1; return -1;
    }
    memset(completed_outputs,0,sizeof(completed_outputs));
    rt.log_info("[CPS_IO] Modbus/TCP loopback:%ld; HR0..15 -> IW0..15; HR64..76 <- completed QW0..12", port);
    return 0;
}
void start_loop(void) {
    if (started || listener < 0) return;
    atomic_store(&running, 1);
    if (!pthread_create(&thread, NULL, serve, NULL)) started = 1;
    else atomic_store(&running, 0);
}
void stop_loop(void) {
    atomic_store(&running, 0);
    if (listener >= 0) shutdown(listener, SHUT_RDWR);
    pthread_mutex_lock(&peer_lock);
    if (peer >= 0) shutdown(peer, SHUT_RDWR);
    pthread_mutex_unlock(&peer_lock);
    if (started) { pthread_join(thread, NULL); started = 0; }
}
void cleanup(void) {
    stop_loop();
    if (listener >= 0) { close(listener); listener = -1; }
}

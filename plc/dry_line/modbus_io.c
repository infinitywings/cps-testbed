/* Modbus/TCP I/O adapter for the dry-line PLC (sub-phase R4) on the unmodified OpenPLC v4 runtime.
 * Derived from plc/wet_line/modbus_io.c; control logic lives in DryLineControl.st, never here. Sizes from sim/materialflow/dry_io.py.
 *
 *   HR0..518    write/read  -> IW0..518 (Req in HR0)
 *   HR519..1046  write/read  -> IL0..131, four registers per word, most significant first
 *   HR2048..   read only   <- QW0..299 of the last completed scan
 *   HR4096..   read only   <- QL0..161 of the last completed scan
 * The image (152 registers) exceeds one Modbus write (123), so a write may cover any part of HR0..151. The client
 * writes the data parts first and HR0 (Req) alone and last; within one request HR0 is journaled after every data
 * register. The program acts only on a new Req, so a scan between parts changes nothing.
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

#define N_IW 576
#define N_IL 132
#define N_QW 372
#define N_QL 162
#define IMAGE_REGS (N_IW + 4 * N_IL)
#define QW_BASE 2048
#define QL_BASE 4096

static plugin_runtime_args_t rt; /* init's argument is freed by the runtime. */
static int listener = -1, peer = -1, started = 0;
static atomic_int running = 0;
static pthread_t thread;
static pthread_mutex_t peer_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t output_lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned short completed_qw[N_QW];
static unsigned long long completed_ql[N_QL];

/* Called by the official dispatcher only after this frame's tasks have finished and their output journal has been
 * committed, so a Modbus read sees one completed scan image (see the native-factory adapter). */
void cycle_end(void) {
    unsigned short qw[N_QW];
    unsigned long long ql[N_QL];
    rt.image_lock();
    for (unsigned i = 0; i < N_QW; ++i) qw[i] = rt.int_output[i] ? *rt.int_output[i] : 0;
    for (unsigned i = 0; i < N_QL; ++i) ql[i] = rt.lint_output[i] ? *rt.lint_output[i] : 0;
    rt.image_unlock();
    pthread_mutex_lock(&output_lock);
    memcpy(completed_qw, qw, sizeof(qw));
    memcpy(completed_ql, ql, sizeof(ql));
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
static int in_range(unsigned a, unsigned n, unsigned base, unsigned size) { return a >= base && a + n <= base + size; }
static int readable(unsigned a, unsigned n) {
    return n && n <= 125 && (in_range(a, n, 0, IMAGE_REGS) || in_range(a, n, QW_BASE, N_QW) || in_range(a, n, QL_BASE, 4 * N_QL));
}
/* Register r of a 64-bit word, most significant first. */
static unsigned word16(unsigned long long w, unsigned r) { return (unsigned)(w >> (16 * (3 - r))) & 65535; }

static unsigned request(unsigned char *p, unsigned n, unsigned char *out) {
    unsigned f = p[0], a = n >= 5 ? u16(p + 1) : 65535;
    unsigned count = n >= 5 ? u16(p + 3) : 0;
    unsigned error = 0, size = 0;
    if (f == 3 && n == 5) {
        if (!readable(a, count)) error = 2;
        else {
            out[0] = 3; out[1] = count * 2;
            if (a < IMAGE_REGS) {
                rt.image_lock();
                for (unsigned i = 0; i < count; ++i) {
                    unsigned r = a + i, v;
                    if (r < N_IW) v = rt.int_input[r] ? *rt.int_input[r] : 0;
                    else { unsigned k = (r - N_IW) / 4; v = rt.lint_input[k] ? word16(*rt.lint_input[k], (r - N_IW) % 4) : 0; }
                    put16(out + 2 + 2 * i, v);
                }
                rt.image_unlock();
            } else {
                pthread_mutex_lock(&output_lock);
                for (unsigned i = 0; i < count; ++i) {
                    unsigned r = a + i;
                    put16(out + 2 + 2 * i, r < QL_BASE ? completed_qw[r - QW_BASE] : word16(completed_ql[(r - QL_BASE) / 4], (r - QL_BASE) % 4));
                }
                pthread_mutex_unlock(&output_lock);
            }
            size = 2 + 2 * count;
        }
    } else if (f == 16 && n >= 6) {
        if (!count || count > 123 || a + count > IMAGE_REGS) error = 2;
        else if (p[5] != 2 * count || n != 6 + 2 * count) error = 3;
        else {
            const unsigned char *v = p + 6;
            /* Data registers first (whole 64-bit words only), the Req register (HR0) last. */
            unsigned first = a < N_IW ? a : N_IW, last = a + count;
            if (a >= N_IW && (a - N_IW) % 4) error = 2;
            if (last > N_IW && (last - N_IW) % 4) error = 2;
            for (unsigned r = (a > 1 ? a : 1); r < N_IW && r < last && !error; ++r)
                if (rt.journal_write_int(5, r, u16(v + 2 * (r - a))) != 0) error = 4;
            for (unsigned r = (a > N_IW ? a : N_IW); r < last && !error; r += 4) {
                const unsigned char *w = v + 2 * (r - a);
                unsigned long long x = ((unsigned long long)u16(w) << 48) | ((unsigned long long)u16(w + 2) << 32) |
                                       ((unsigned long long)u16(w + 4) << 16) | (unsigned long long)u16(w + 6);
                if (rt.journal_write_lint(11, (r - N_IW) / 4, x) != 0) error = 4;
            }
            (void)first;
            if (!error && a == 0 && rt.journal_write_int(5, 0, u16(v)) != 0) error = 4;
            if (!error) { memcpy(out, p, 5); size = 5; }
        }
    } else error = (f == 3 || f == 16) ? 3 : 1;
    if (error) { out[0] = f | 128; out[1] = error; size = 2; }
    return size;
}
static void *serve(void *unused) {
    (void)unused;
    while (atomic_load(&running)) {
        int fd = accept(listener, NULL, NULL);
        if (fd < 0) { if (errno == EINTR) continue; break; }
        /* No receive timeout: in closed loop one simulated tick of the native plant can take longer than any fixed
         * wall bound, and the coordinator's connection must survive it. stop_loop() still shuts the peer down. */
        struct timeval timeout = {2, 0};
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));
        pthread_mutex_lock(&peer_lock); peer = fd; pthread_mutex_unlock(&peer_lock);
        unsigned char in[260], out[260];
        while (atomic_load(&running) && !read_exact(fd, in, 7)) {
            unsigned len = u16(in + 4);
            if (u16(in + 2) != 0 || len < 2 || len > 254 || read_exact(fd, in + 7, len - 1)) break;
            memcpy(out, in, 7);
            unsigned size = request(in + 7, len - 1, out + 7);
            put16(out + 4, size + 1);
            if (send_exact(fd, out, size + 7)) break;
        }
        pthread_mutex_lock(&peer_lock); peer = -1; close(fd); pthread_mutex_unlock(&peer_lock);
    }
    return NULL;
}
int init(void *args) {
    if (!args) return -1;
    memcpy(&rt, args, sizeof(rt));
    const char *env = getenv("CPS_PLC_PORT");
    long port = env ? strtol(env, NULL, 10) : 15205;
    if (port < 1024 || port > 65535 || rt.buffer_size < N_QW ||
        !rt.image_lock || !rt.image_unlock || !rt.journal_write_int || !rt.journal_write_lint) return -1;
    listener = socket(AF_INET, SOCK_STREAM, 0);
    int yes = 1;
    setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    struct sockaddr_in address = {.sin_family = AF_INET, .sin_port = htons((unsigned)port)};
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (listener < 0 || bind(listener, (struct sockaddr *)&address, sizeof(address)) || listen(listener, 4)) {
        if (listener >= 0) close(listener);
        listener = -1; return -1;
    }
    memset(completed_qw, 0, sizeof(completed_qw));
    memset(completed_ql, 0, sizeof(completed_ql));
    rt.log_info("[CPS_DRY_IO] Modbus/TCP loopback:%ld; image HR0.. -> IW + IL; HR2048.. <- QW; HR4096.. <- QL", port);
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

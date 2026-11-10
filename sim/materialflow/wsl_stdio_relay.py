"""Byte relay between Windows and a TCP port on the WSL distro's own loopback (R2-0, 10 November 2026).

WSL's mirrored networking fails on this host (CreateVm/ConfigureNetworking 0x8007054f) and falls back to networking
mode None, so a Windows process cannot open a TCP connection into the distro. The distro's loopback still works, and so
do the standard streams of `wsl.exe`. The relay carries the unchanged Modbus/TCP byte stream over those streams:

    Windows client  --stdin/stdout of wsl.exe-->  this script (in WSL)  --TCP 127.0.0.1:port-->  OpenPLC Modbus server

It is transport only: it never parses, reorders, merges or drops bytes, and it holds no control logic. On a Linux host
(or with working WSL networking) it is not used; the client connects to the port directly.

`WslRelaySocket` is the Windows end. It offers the subset of the socket interface the Modbus clients use
(`sendall`, `recv`, `settimeout`, `close`).
"""
from __future__ import annotations

import os
import queue
import socket
import subprocess
import sys
import threading
import time

DEFAULT_DISTRO = 'CPS-OpenModelica-1.27.1'
WSL_PYTHON = '/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/bin/python3'
READY = b'CPSRELAY1\n'  # written once on stdout after the TCP connection exists; never part of the stream


def _serve(port, connect_timeout):
    deadline = time.monotonic() + connect_timeout
    while True:
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=2)
            break
        except OSError:
            if time.monotonic() > deadline:
                sys.stderr.write(f'relay: no listener on 127.0.0.1:{port}\n')
                return 3
            time.sleep(.1)
    sock.settimeout(None)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    out = sys.stdout.buffer
    out.write(READY)
    out.flush()

    def down():  # PLC -> Windows
        try:
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                out.write(data)
                out.flush()
        finally:
            os._exit(0)

    threading.Thread(target=down, daemon=True).start()
    while True:  # Windows -> PLC
        data = os.read(0, 65536)
        if not data:
            break
        sock.sendall(data)
    sock.shutdown(socket.SHUT_WR)
    time.sleep(.5)
    return 0


class WslRelaySocket:
    """Windows end of the relay; behaves like a connected TCP socket for sendall/recv."""

    def __init__(self, port, repo_wsl_path, distro=DEFAULT_DISTRO, timeout=5., connect_timeout=30.):
        cmd = ['wsl.exe', '-d', distro, '--cd', repo_wsl_path, '--', WSL_PYTHON, '-u',
               'sim/materialflow/wsl_stdio_relay.py', '--port', str(port), '--connect-timeout', str(connect_timeout)]
        self.process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        bufsize=0, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.timeout = timeout
        self._queue = queue.Queue()
        self._buffer = b''
        head = b''
        deadline = time.monotonic() + connect_timeout + 15
        while len(head) < len(READY):
            if time.monotonic() > deadline:
                self.close()
                raise TimeoutError('relay did not report a connection')
            chunk = self.process.stdout.read(len(READY) - len(head))
            if not chunk:
                err = self.process.stderr.read().decode(errors='replace')
                raise ConnectionError('relay ended before connecting: ' + err.strip())
            head += chunk
        if head != READY:
            self.close()
            raise ConnectionError(f'unexpected relay banner {head!r}')
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        while True:
            data = self.process.stdout.read1(65536) if hasattr(self.process.stdout, 'read1') else os.read(self.process.stdout.fileno(), 65536)
            self._queue.put(data)
            if not data:
                return

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def recv(self, size):
        if not self._buffer:
            try:
                self._buffer = self._queue.get(timeout=self.timeout)
            except queue.Empty:
                raise socket.timeout('relay read timed out') from None
            if not self._buffer:
                self._queue.put(b'')
                return b''
        data, self._buffer = self._buffer[:size], self._buffer[size:]
        return data

    def close(self):
        try:
            if self.process.stdin:
                self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--connect-timeout', type=float, default=30.)
    a = parser.parse_args()
    sys.exit(_serve(a.port, a.connect_timeout))

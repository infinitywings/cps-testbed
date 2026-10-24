"""Own one official OpenPLC child in the dedicated WSL distro."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stop-file', type=Path, required=True)
    parser.add_argument('--port', type=int, default=15202)
    args = parser.parse_args()
    output = args.output.resolve(); output.mkdir(parents=True, exist_ok=False)
    build = args.build.resolve()
    receipt = json.loads((build / 'build_receipt.json').read_text())
    for record in receipt['files']:
        source = ROOT / record['path']
        if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256']:
            raise RuntimeError('PLC build receipt mismatch: '+record['path'])
    control = Path('/run/runtime/plc_runtime.socket')
    control.parent.mkdir(parents=True, exist_ok=True)
    if control.exists():
        probe = socket.socket(socket.AF_UNIX)
        try:
            probe.connect(str(control))
        except (ConnectionRefusedError, FileNotFoundError):
            pass
        else:
            raise RuntimeError('Another OpenPLC runtime owns this distro')
        finally:
            probe.close()
    target = output / 'build'; target.mkdir()
    for name in ('libplc_cps.so', 'cps_modbus.so'):
        shutil.copyfile(build / 'build' / name, target / name)
    shutil.copyfile(build / 'plugins.conf', output / 'plugins.conf')
    shutil.copyfile(build / 'build_receipt.json', output / 'build_receipt.json')
    process = None
    with (output / 'runtime.log').open('w') as log:
        try:
            process = subprocess.Popen([ROOT / 'external/openplc-runtime/build/plc_main', '--print-logs'],
                cwd=output, env=os.environ | {'LD_LIBRARY_PATH': '/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/lib',
                                             'CPS_PLC_PORT': str(args.port)}, stdout=log, stderr=subprocess.STDOUT)
            deadline = time.monotonic()+30; ready = False
            while time.monotonic() < deadline and process.poll() is None:
                status = socket.socket(socket.AF_UNIX)
                try:
                    status.settimeout(1); status.connect(str(control)); status.sendall(b'STATUS\n')
                    ready = b'STATUS:RUNNING' in status.recv(1024)
                except OSError:
                    pass
                finally:
                    status.close()
                if ready:
                    break
                time.sleep(.1)
            if not ready:
                raise RuntimeError('Official PLC did not enter RUNNING')
            (output / 'ready.json').write_text(json.dumps({'pid': process.pid, 'port': args.port, 'runtime_revision': receipt['runtime_revision']}))
            while not args.stop_file.exists():
                if process.poll() is not None:
                    raise RuntimeError(f'Official PLC exited unexpectedly {process.returncode}')
                time.sleep(.1)
        finally:
            if process and process.poll() is None:
                process.terminate(); process.wait(timeout=20)
            (output / 'exit.json').write_text(json.dumps({'runtime_exit': process.returncode if process else None,
                                                        'stop_file_seen': args.stop_file.exists()}))

if __name__ == '__main__':
    main()

"""Own the dry-line OpenPLC runtime for one closed-loop run (sub-phase R4c); runs inside the CPS WSL distro.

Starts the official runtime from the build in a fresh run directory, prints `READY <json>` and holds it until its
standard input closes (the cycle process ended, normally or not), then stops it and prints its exit code.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow.dry_plc import DryPLCRuntime, PlantPLCRuntime  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--run-dir', type=Path, required=True)
    p.add_argument('--plant', action='store_true', help='phase C1: the plant program (dry + wet channels)')
    a = p.parse_args()
    runtime = (PlantPLCRuntime if a.plant else DryPLCRuntime)(a.build, a.run_dir)
    receipt = runtime.start()
    print('READY ' + json.dumps({'pid': runtime.process.pid, 'runtime_revision': receipt['runtime_revision'],
                                 'run_dir': str(a.run_dir)}), flush=True)
    try:
        sys.stdin.read()
    finally:
        code = runtime.stop()
        print(json.dumps({'runtime_exit': code}), flush=True)


if __name__ == '__main__':
    main()

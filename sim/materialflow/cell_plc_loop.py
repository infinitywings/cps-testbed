"""Closed-loop robot-cell PLC for the native cycle driver (sub-phase R2d).

The cycle driver calls `scan()` once per handling scan with the plant/bus image. The image is quantized, committed
to the official OpenPLC runtime (inside WSL, through the stdio relay on Windows), and the PLC's output image is decoded
into the exact command dicts and messages the Python controllers would send. Only these decoded PLC outputs reach the
robot, the Q502 fixture and the transport endpoints.

The twin witness (cell_plc.CellTwin) is fed the same quantized image. On the first scan whose PLC output differs from
the twin's encoded outputs, or whose rebuilt commands differ, or on any PLC safe latch or tick-echo error, `scan()`
raises CellPLCDivergence: the driver ends the run with failure.json and sends no further command. The twin's
controller objects serve the driver's existing Python-format logs, which are therefore certified scan by scan.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace

from sim.materialflow import cell_plc
from sim.materialflow.wsl_stdio_relay import DEFAULT_DISTRO, WSL_PYTHON, WslRelaySocket

ROOT = Path(__file__).resolve().parents[2]


class CellPLCDivergence(RuntimeError):
    pass


def _plan_hash(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def _wsl_path(path):
    p = Path(path).resolve()
    if os.name != 'nt':
        return str(p)
    return '/mnt/' + p.drive[0].lower() + p.as_posix()[2:]


class CellPLCLoop:
    def __init__(self, build, output, transfer_plan, unload_plan, proof_plan, order_count):
        constants = json.loads((ROOT / 'plc/robot_cell/plan_constants.json').read_text())
        plans = {'robot_transfer_plan': transfer_plan, 'unload_plan': unload_plan, 'q502_proof_plan': proof_plan}
        actual = {k: _plan_hash(v) for k, v in plans.items()}
        if actual != constants['plan_sha256'] or order_count != constants['order_count']:
            raise ValueError(f'Cell plans differ from the PLC build constants: {actual} vs {constants["plan_sha256"]}')
        self.build = Path(build).resolve()
        receipt = json.loads((self.build / 'build_receipt.json').read_text())
        for record in receipt['files']:
            if hashlib.sha256((ROOT / record['path']).read_bytes()).hexdigest() != record['sha256']:
                raise ValueError('PLC build receipt mismatch: ' + record['path'])
        self.receipt = receipt
        self.output = Path(output)
        self.proof_plan = proof_plan
        self.twin = cell_plc.CellTwin(transfer_plan, unload_plan, proof_plan, order_count)
        self.lane_view = SimpleNamespace(lane=None)
        self.owner = None
        self.client = None
        self.log = None
        self.stats = {'scans': 0, 'mismatched_scans': 0, 'rebuilt_command_mismatches': 0, 'tick_echo_errors': 0,
                      'safe_latches': 0, 'inbound_messages': 0, 'outbound_messages': 0, 'exchange_wall_s': 0.,
                      'max_exchange_ms': 0., 'status_polls': 0}
        self.divergence = None

    def start(self):
        native = os.name != 'nt'
        run_dir = self.output / 'cell_plc_runtime'
        cmd = ([WSL_PYTHON] if native else ['wsl.exe', '-d', DEFAULT_DISTRO, '--cd', _wsl_path(ROOT), '--', WSL_PYTHON])
        cmd += ['-u', 'setup/own_cell_plc.py', '--build', _wsl_path(self.build), '--run-dir', _wsl_path(run_dir)]
        # wsl.exe writes its own notices in UTF-16 (stray NUL bytes); keep them out of the READY channel.
        self.owner_err = (self.output / 'cell_plc_owner_stderr.txt').open('wb')
        self.owner = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=self.owner_err, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        line = b''
        while True:
            raw = self.owner.stdout.readline()
            if not raw:
                break
            line = raw.replace(b'\x00', b'').strip()
            if line.startswith(b'READY '):
                break
        if not line.startswith(b'READY '):
            raise RuntimeError(f'Cell PLC owner did not report READY: {line!r}')
        self.ready = json.loads(line[6:])
        relay = None if native else WslRelaySocket(cell_plc.PORT, _wsl_path(ROOT))
        self.client = cell_plc.CellPLCClient(cell_plc.PORT, relay=relay)
        self.log = gzip.open(self.output / 'cell_plc_trace.jsonl.gz', 'wt', encoding='utf-8')
        return self.ready

    def scan(self, frame, tick, hi, proof_image, entries, claimed_items, outbound_replies, inbound_replies):
        if self.divergence:
            raise CellPLCDivergence(self.divergence)
        try:
            v = cell_plc.build_inputs(tick, hi, proof_image, entries, claimed_items, outbound_replies, inbound_replies)
        except cell_plc.ImageRefused as exc:
            self.divergence = f'image refused at tick {tick}: {exc}'
            raise CellPLCDivergence(self.divergence) from exc
        t0 = time.perf_counter()
        o, qw, ql, regs = self.client.exchange(v)
        ms = (time.perf_counter() - t0) * 1e3
        s = self.stats
        s['scans'] += 1
        s['exchange_wall_s'] += ms / 1e3
        s['max_exchange_ms'] = max(s['max_exchange_ms'], ms)
        s['status_polls'] = self.client.polls
        command, proof_command, inbound, outbound = self.twin.scan(tick, *cell_plc.twin_view(v))
        expect = cell_plc.encode_twin(self.twin, command, proof_command, inbound, outbound, tick)
        diff = cell_plc.mismatches(o, expect)
        cmd, proof, in_rebuilt, out_rebuilt = cell_plc.commands(o, tick, self.proof_plan)
        quantized = {**proof_command,
                     'gantry_y_target_m': cell_plc.dequantize(cell_plc.out_fixed(proof_command['gantry_y_target_m'])),
                     'pull_target_N': cell_plc.dequantize(cell_plc.out_fixed(proof_command['pull_target_N']))}
        rebuilt_ok = cmd == command and proof == quantized and in_rebuilt == inbound and out_rebuilt == outbound
        echo_ok = o['tick_echo'] == tick and o['ack'] == self.client.sequence
        s['mismatched_scans'] += bool(diff)
        s['rebuilt_command_mismatches'] += not rebuilt_ok
        s['tick_echo_errors'] += not echo_ok
        s['safe_latches'] += bool(o['safe_latched'])
        s['inbound_messages'] += len(in_rebuilt)
        s['outbound_messages'] += len(out_rebuilt)
        self.log.write(json.dumps({'frame': frame, 'tick': tick, 'seq': self.client.sequence, 'written': regs, 'qw': qw,
                                   'ql': ql, 'exchange_ms': round(ms, 3), 'mismatch': sorted(diff),
                                   'rebuilt_ok': rebuilt_ok, 'command': cmd, 'proof_command': proof,
                                   'inbound': in_rebuilt, 'outbound': out_rebuilt}, separators=(',', ':')) + '\n')
        if diff or not rebuilt_ok or not echo_ok or o['safe_latched']:
            self.divergence = {'frame': frame, 'tick': tick, 'diff': {k: list(x) for k, x in diff.items()},
                               'rebuilt_ok': rebuilt_ok, 'echo_ok': echo_ok, 'safe_latched': o['safe_latched'],
                               'clock_fault': o['clock_fault'], 'plc_command': cmd, 'twin_command': command}
            raise CellPLCDivergence(json.dumps(self.divergence, default=str))
        self.lane_view.lane = cell_plc.name(cell_plc.LANES, o['load_lane'])
        self.last_qw = list(qw)
        return cmd, proof, in_rebuilt, out_rebuilt

    def close(self):
        summary = {'build': str(self.build), 'build_receipt': self.receipt, 'ready': getattr(self, 'ready', None),
                   **self.stats, 'divergence': self.divergence,
                   'mean_exchange_ms': round(self.stats['exchange_wall_s'] / max(self.stats['scans'], 1) * 1e3, 3),
                   'twin_records_certified_scans': self.stats['scans'] if not self.divergence else self.stats['scans'] - 1}
        if self.log:
            self.log.close()
        if self.client:
            try:
                self.client.close()
            except OSError:
                pass
        if self.owner:
            try:
                self.owner.stdin.close()
                rest = self.owner.stdout.read().decode(errors='replace')
                self.owner.wait(timeout=60)
                summary['owner_exit'] = self.owner.returncode
                summary['owner_tail'] = rest.replace('\x00', '')[-2000:]
                self.owner_err.close()
            except Exception as exc:  # the run's own result must still be written
                summary['owner_close_error'] = repr(exc)
        (self.output / 'cell_plc_summary.json').write_text(json.dumps(summary, indent=2, default=str))
        return summary

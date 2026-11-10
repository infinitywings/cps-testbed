"""R2c (gate R2-P1): open-loop differential replay of the robot-cell PLC; run inside the CPS WSL distro.

The admitted R2b twin trace is served to the official OpenPLC runtime scan by scan (one Modbus transaction per scan).
The same quantized image is given to the twin witness (unchanged Python controllers + driver glue). Criteria:
- zero mismatches between the PLC's output image and the twin's encoded outputs, on every compared field;
- the rebuilt handling command, Q502 command and messages equal the twin's (floats compared at 2^-40);
- every scan acknowledged with its own tick echo.
`--fault` runs the clock check instead: after `--fault-after` scans the tick is skipped (gap) or repeated (repeat);
the PLC must latch the safe state (SafeLatched, clock fault 1, robot command fault 7, Q502 hold_all) and keep it.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import cell_plc  # noqa: E402
sys.path.insert(0, str(ROOT / "setup"))
from gen_cell_plc import plan_hash  # noqa: E402


def rows(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            yield json.loads(line)


def quantized_proof(command):
    return {**command, 'gantry_y_target_m': cell_plc.dequantize(cell_plc.out_fixed(command['gantry_y_target_m'])),
            'pull_target_N': cell_plc.dequantize(cell_plc.out_fixed(command['pull_target_N']))}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--trace', type=Path, required=True, help='R2b trace folder (trace.jsonl.gz, summary.json)')
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fault', choices=('gap', 'repeat'))
    p.add_argument('--fault-after', type=int, default=200)
    p.add_argument('--fault-scans', type=int, default=20)
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    trace_summary = json.loads((a.trace / 'summary.json').read_text())
    if not trace_summary.get('admitted'):
        raise SystemExit('trace not admitted')
    m = json.loads(a.manifest.read_text())
    constants = json.loads((ROOT / 'plc/robot_cell/plan_constants.json').read_text())
    plans = {'robot_transfer_plan': m['robot_transfer_plan'], 'unload_plan': m['unload_plan'], 'q502_proof_plan': m['q502_proof_plan']}
    if {k: plan_hash(v) for k, v in plans.items()} != constants['plan_sha256'] or m['order_count'] != constants['order_count']:
        raise SystemExit('run plans differ from the PLC build constants')
    runtime = cell_plc.CellPLCRuntime(a.build, out / 'runtime')
    receipt = runtime.start()
    client = None
    result = {'trace': str(a.trace), 'trace_sha256_of_rows': trace_summary['trace_sha256_of_rows'],
              'build_receipt': receipt, 'mode': a.fault or 'replay'}
    try:
        client = cell_plc.CellPLCClient(cell_plc.PORT)
        twin = cell_plc.CellTwin(m['robot_transfer_plan'], m['unload_plan'], m['q502_proof_plan'], m['order_count'])
        scans = mismatched = rebuilt_bad = echo_bad = 0
        first = []
        messages = {'inbound': 0, 'outbound': 0}
        digest = hashlib.sha256()
        t0 = time.perf_counter()
        latch = None
        with gzip.open(out / 'plc_trace.jsonl.gz', 'wt', encoding='utf-8') as log:
            for k, row in enumerate(rows(a.trace / 'trace.jsonl.gz')):
                v = dict(row['image'])
                tick = v['tick']
                if a.fault and k >= a.fault_after:
                    if k >= a.fault_after + a.fault_scans:
                        break
                    if a.fault == 'gap':
                        v['tick'] = tick + 30  # one scan missing from here on
                    elif k == a.fault_after:
                        v['tick'] = tick - 30  # the previous tick again
                o, qw, ql, regs = client.exchange(v)
                scans += 1
                echo_bad += o['tick_echo'] != v['tick']
                entry = {'k': k, 'tick': v['tick'], 'written': regs, 'qw': qw, 'ql': ql}
                if a.fault and k >= a.fault_after:
                    cmd, proof, inbound, outbound = cell_plc.commands(o, v['tick'], m['q502_proof_plan'])
                    ok = (o['safe_latched'] == 1 and o['clock_fault'] == 1 and cmd['fault'] == 'plc_safe_latch'
                          and cmd['motion'] is None and cmd['motion_token'] == 'CELL_HOLD' and proof['hold_all']
                          and proof['fine_mode'] == 'HOLD' and not inbound and not outbound)
                    latch = ok if latch is None else latch and ok
                    entry['latched_ok'] = ok
                else:
                    command, proof_command, inbound, outbound = twin.scan(tick, *cell_plc.twin_view(v))
                    expect = cell_plc.encode_twin(twin, command, proof_command, inbound, outbound, tick)
                    diff = cell_plc.mismatches(o, expect)
                    cmd, proof, in_rebuilt, out_rebuilt = cell_plc.commands(o, tick, m['q502_proof_plan'])
                    rebuilt_ok = (cmd == command and proof == quantized_proof(proof_command) and in_rebuilt == inbound
                                  and out_rebuilt == outbound)
                    messages['inbound'] += len(inbound)
                    messages['outbound'] += len(outbound)
                    if diff or not rebuilt_ok or o['safe_latched']:
                        mismatched += bool(diff) or bool(o['safe_latched'])
                        rebuilt_bad += not rebuilt_ok
                        if len(first) < 10:
                            first.append({'k': k, 'tick': tick, 'diff': {f: list(x) for f, x in diff.items()},
                                          'rebuilt_ok': rebuilt_ok, 'command': command, 'plc_command': cmd,
                                          'safe_latched': o['safe_latched'], 'clock_fault': o['clock_fault']})
                    entry['mismatch'] = sorted(diff)
                line = json.dumps(entry, separators=(',', ':'))
                digest.update(line.encode())
                log.write(line + '\n')
        wall = time.perf_counter() - t0
        result.update(scans=scans, mismatched_scans=mismatched, rebuilt_command_mismatches=rebuilt_bad,
                      tick_echo_errors=echo_bad, messages=messages, first_mismatches=first,
                      plc_trace_sha256_of_rows=digest.hexdigest(), wall_s=round(wall, 3),
                      wall_ms_per_scan=round(wall / max(scans, 1) * 1e3, 3), status_polls=client.polls,
                      compared_fields={'qw': list(cell_plc.COMPARED_QW), 'ql': list(cell_plc.COMPARED_QL)},
                      final_twin_state=twin.cell.summary()['state'], twin_completed=twin.cell.completed)
        if a.fault:
            result['safe_latch_held'] = bool(latch)
            result['passed'] = bool(latch) and mismatched == 0 and rebuilt_bad == 0 and echo_bad == 0
        else:
            result['passed'] = (mismatched == 0 and rebuilt_bad == 0 and echo_bad == 0
                                and scans == trace_summary['scans']
                                and messages == {'inbound': trace_summary['inbound_messages'],
                                                 'outbound': trace_summary['outbound_messages']})
    finally:
        if client:
            client.close()
        result['runtime_exit'] = runtime.stop()
        (out / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k not in ('build_receipt', 'first_mismatches', 'compared_fields')}, indent=2))
    if result.get('first_mismatches'):
        print(json.dumps(result['first_mismatches'][:2], indent=1, default=str)[:4000])
    raise SystemExit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()

"""C1-P1 (wet channel): open-loop replay of the plant PLC's wet line (external dosing) against RecipePLC.

Run inside the CPS WSL distro with the OPC UA client interpreter (it imports the line specification). The recorded rows
of a coupled cycle's native line (native_line/line_res.csv: tick 0 .. end, production before the join and the coupled
window after it) are served tick by tick to the wet channel of the plant PLC (port 15206, plan-P client unchanged).
The twin is the coupled cycle's own wet controller, RecipePLC with downstream_hold False, fed the same quantized
public row. Criteria: every transaction acknowledged with its tick; the PLC configured, never latched or faulted;
0 differences on every staged command except the two dosing-head commands, which the cycle takes from the dry line.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import wet_plc  # noqa: E402
from sim.materialflow.dry_plc import PlantPLCRuntime  # noqa: E402
from sim.materialflow.line_channels import thermal_line_spec  # noqa: E402
from sim.materialflow.recipe_plc import RecipePLC  # noqa: E402

HEADS = ('line1_fill_a', 'line1_fill_b')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path, help='coupled cycle attempt folder (manifest.json, native_line/line_res.csv)')
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    m = json.loads((a.case / 'manifest.json').read_text())
    nl = m['plan']['native_line']
    spec, hw = thermal_line_spec(1, cip=True, filling=True, steady_local=nl.get('steady_local', False))
    public = list(dict.fromkeys(hw['public_controller_channels'] + ['hot.reservoirTemperature', 'cold.reservoirTemperature']))
    plan = {'n_lines': 1, 'lines': [{'program': nl['program'], 'start_s': nl['start_s']}], 'purge': False}
    cfg = wet_plc.config(plan)
    twin = RecipePLC([(nl['program'], nl['start_s'])])
    payload = {k: 0. for k in spec['payload']}
    runtime = PlantPLCRuntime(a.build, out / 'runtime')
    receipt = runtime.start()
    result = {'case': str(a.case), 'build_receipt': receipt, 'program': nl['program'], 'start_s': nl['start_s']}
    client = None
    try:
        client = wet_plc.WetPLCClient(port=15206)
        rows = csv.DictReader((a.case / 'native_line/line_res.csv').open())
        next(rows)  # tick 0: the initial snapshot; the worker does not scan it
        diffs, first, protocol = 0, [], 0
        chain = hashlib.sha256()
        t0 = time.perf_counter()
        n = 0
        with (out / 'wet_plc_trace.jsonl').open('x', buffering=1 << 20) as trace:
            for tick, row in enumerate(rows, 1):
                seen = {k: float(row[k]) for k in public}
                qw, ql, regs = client.exchange(tick, cfg, seen)
                cmd, status, numbers = wet_plc.decode(qw, ql, 1)
                n += 1
                bad_protocol = (status['configured'] != 1 or status['safe_latched'] or status['fault'] or ql[0] != tick
                                or status['config_echo'] != [cfg['lines'], cfg['purge']] + cfg['steps'])
                protocol += bool(bad_protocol)
                plc_payload = {k: cmd[k] / 1000 for k in payload}
                quantized = {k: wet_plc.dequantize(wet_plc.quantize(v)) for k, v in seen.items()}
                scanned = twin.scan(tick * .1, quantized, payload)
                payload = dict(payload if scanned is None else scanned)
                diff = {k: (plc_payload[k], payload[k]) for k in payload if k not in HEADS and plc_payload[k] != payload[k]}
                if diff:
                    diffs += 1
                    if len(first) < 10:
                        first.append({'tick': tick, 'diff': diff, 'phase': wet_plc.PHASES[status['lines'][1]['phase']],
                                      'twin_phase': twin.lines[0].phase})
                line = json.dumps({'tick': tick, 'seq': client.sequence, 'qw': qw, 'ql': ql, 'diff': sorted(diff)}, separators=(',', ':'))
                chain.update(line.encode())
                trace.write(line + '\n')
                # the coupled cycle stages the dry heads; mirror the staged payload so later scans see the same "current"
                for k in HEADS:
                    payload[k] = plc_payload[k]
        result.update(transactions=n, command_differences=diffs, protocol_errors=protocol, first_differences=first,
                      wet_trace_sha256_chain=chain.hexdigest(), wall_s=round(time.perf_counter() - t0, 1),
                      final_twin_phase=twin.lines[0].phase, twin_log_entries=len(twin.lines[0].log),
                      passed=diffs == 0 and protocol == 0 and n > 0)
    finally:
        if client:
            client.close()
        result['runtime_exit'] = runtime.stop()
        (out / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k not in ('build_receipt', 'first_differences')}, indent=2))
    if result.get('first_differences'):
        print(json.dumps(result['first_differences'][:3], default=str))
    raise SystemExit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()

"""R4 open-loop differential replay of the dry-line PLC (gate R4-P1); run inside the CPS WSL distro.

Serves an admitted R4-0 trace run to the official OpenPLC runtime, transaction by transaction in the driver's order
within each frame: capper scans (block K), the handling scan (block C: outbound + cell), the macro scan (block S:
weighers, fillers, inbound transport). Inputs come from the run's dry call trace (capper raw images and exit beam,
outbound images and entry readings, inbound zone images, filler and weigher readings, PICK workspace) and from its R2
cell trace (the cell image; its ready codes give the PICK candidates). The twin witness gets the same quantized image.
Criteria: every transaction acknowledged with its own tick; 0 mismatches on every compared output field.
`--fault gap|repeat` checks the latch on block S instead.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))
from sim.materialflow import cell_plc, dry_io, dry_plc  # noqa: E402
from check_dry_trace import decode, lines  # noqa: E402


def r2_named(regs):
    words = regs[:cell_plc.N_IW]
    lints = [struct.unpack('>q', struct.pack('>4H', *regs[cell_plc.N_IW + 4 * i:cell_plc.N_IW + 4 * i + 4]))[0] for i in range(cell_plc.N_IL)]
    named = dict(zip(cell_plc.IW_FIELDS, words))
    named.update(zip(cell_plc.IL_FIELDS, lints))
    return named


def transactions(case, partial=False):
    """Yield (frame, block, payload) in the driver's order."""
    cell = {}
    with gzip.open(case / 'cell_plc_trace.jsonl.gz', 'rt', encoding='utf-8') as f:
        for line in lines(f, partial):
            r = json.loads(line)
            cell[r['frame']] = r['written']
    frame, k, c, s = None, {}, None, {}

    def flush():
        out = []
        if k.get('raw'):
            out.append((frame, 'K', dict(k)))
        if c is not None:
            out.append((frame, 'C', c))
        if s.get('images') is not None:
            out.append((frame, 'S', dict(s)))
        return out

    with gzip.open(case / 'dry_call_trace.jsonl.gz', 'rt', encoding='utf-8') as f:
        for line in lines(f, partial):
            row = json.loads(line)
            if row['frame'] != frame:
                if frame is not None:
                    yield from flush()
                frame, k, c, s = row['frame'], {'raw': {}, 'exit': {}}, None, {'images': None, 'fill': {}, 'weigh': {}, 'clear': {}}
            if row['kind'] == 'note' and row['note'] == 'cap_glue':
                k['raw'][row['lane']] = decode(row['raw_image'])
                k['exit'][row['lane']] = row['exit_blocked']
                k['tick'] = row['tick']
            elif row['kind'] == 'note' and row['note'] == 'macro_glue':
                s['clear'][row['lane']] = row['pick_clear']
            elif row['kind'] == 'call' and row['owner'] == 'outbound' and row['method'] == 'step':
                args = decode(row['args'])
                c = {'tick': args[0], 'images': args[1], 'entries': args[2], 'regs': cell[row['frame']]}
            elif row['kind'] == 'call' and row['owner'].startswith('fill_'):
                s['fill'][row['owner'][-1]] = decode(row['args'])[1]
            elif row['kind'] == 'call' and row['owner'].startswith('weigh_'):
                s['weigh'][row['owner'][-1]] = decode(row['args'])[1]
            elif row['kind'] == 'call' and row['owner'] == 'inbound' and row['method'] == 'step':
                args = decode(row['args'])
                s['images'] = args[1]
                s['tick'] = args[0]
    if frame is not None:
        yield from flush()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path, help='admitted R4-0 trace attempt folder')
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fault', choices=('gap', 'repeat'))
    p.add_argument('--fault-after', type=int, default=200, help='S transactions before the fault')
    p.add_argument('--fault-scans', type=int, default=20)
    p.add_argument('--limit', type=int, default=0, help='development: stop after this many transactions')
    p.add_argument('--partial', action='store_true', help='development: read a trace still being written')
    p.add_argument('--plant', action='store_true', help='phase C1: the build is the plant program (dry + wet channels)')
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    m = json.loads((a.case / 'manifest.json').read_text())
    constants = json.loads((ROOT / 'plc/dry_line/plan_constants.json').read_text())
    layout = dry_plc.Layout(constants)
    runtime = (dry_plc.PlantPLCRuntime if a.plant else dry_plc.DryPLCRuntime)(a.build, out / 'runtime')
    receipt = runtime.start()
    result = {'case': str(a.case), 'mode': a.fault or 'replay', 'plant': a.plant, 'build_receipt': receipt}
    client = None
    try:
        client = dry_plc.DryPLCClient()
        twin = dry_plc.DryTwin(m, layout)
        counts = {'K': 0, 'C': 0, 'S': 0}
        mismatched = echo_bad = 0
        first = []
        latch_ok = None
        digest = hashlib.sha256()
        # S0-6P: the reconciliation words are appended to the word areas. The legacy projection drops them from each
        # row, so a build with them reproduces the row hash of an older build exactly when nothing else changed.
        legacy, appended_nonzero = hashlib.sha256(), 0
        w_cut, q_cut = dry_io.IN['ORecSeq'][2], dry_io.OUT['ORecReq'][2]
        # S1 W5: the W1 projection drops every word appended after W1 (W4 identity slots, W5 planned stop) from each
        # row; it reproduces the W1 full-row hash exactly when nothing else changed (the dropped words must be zero).
        w1, w1_nonzero = hashlib.sha256(), 0
        t0 = time.perf_counter()
        n = 0
        with gzip.open(out / 'plc_trace.jsonl.gz', 'wt', encoding='utf-8') as log:
            for frame, block, d in transactions(a.case, a.partial):
                if block == 'K':
                    values = dry_plc.block_k(d['tick'], d['raw'], d['exit'])
                elif block == 'C':
                    named = r2_named(d['regs'])
                    hi, proof, entries, _, _, _ = cell_plc.twin_view(named)
                    cands = {}
                    for i in range(1, 5):
                        code = named[f'ready{i}']
                        if code:
                            cands[cell_plc.item_name(code)[0]] = cell_plc.item_name(code)
                    values = dry_plc.block_c(d['tick'], hi, proof, entries, d['images'], cands, layout)
                else:
                    values = dry_plc.block_s(d['tick'], d['images'], d['fill'], d['weigh'], d['clear'], layout)
                tick = values['Tick'][0]
                faulting = a.fault and block == 'S' and counts['S'] >= a.fault_after
                if faulting:
                    if counts['S'] >= a.fault_after + a.fault_scans:
                        break
                    if a.fault == 'gap':
                        values['Tick'] = [tick + 60]
                    elif counts['S'] == a.fault_after:
                        values['Tick'] = [tick - 60]
                o, qw, ql, regs = client.exchange(values)
                counts[block] += 1
                n += 1
                echo_bad += o['TickEcho'][0] != values['Tick'][0] or o['BlockEcho'][0] != values['Block'][0]
                entry = {'frame': frame, 'block': block, 'tick': values['Tick'][0], 'written': regs, 'qw': qw, 'ql': ql}
                if a.fault and (faulting or o['SafeLatched'][0]):
                    ok = o['SafeLatched'][0] == 1 and o['ClockFault'][0] == 1
                    if faulting:
                        latch_ok = ok if latch_ok is None else latch_ok and ok
                    entry['latched'] = ok
                else:
                    if block == 'K':
                        twin.scan_k(tick, *dry_plc.view_k(values))
                    elif block == 'C':
                        twin.scan_c(tick, *dry_plc.view_c(values, layout))
                    else:
                        twin.scan_s(tick, *dry_plc.view_s(values, layout))
                    diff = dry_plc.compare(o, dry_plc.encode(twin))
                    if diff or o['SafeLatched'][0]:
                        mismatched += 1
                        if len(first) < 10:
                            first.append({'frame': frame, 'block': block, 'tick': tick, 'safe_latched': o['SafeLatched'][0],
                                          'clock_fault': o['ClockFault'][0],
                                          'diff': {k: [[x for x in v[0]][:40], [x for x in v[1]][:40]] for k, v in diff.items()}})
                    entry['mismatch'] = sorted(diff)
                line = json.dumps(entry, separators=(',', ':'))
                digest.update(line.encode())
                appended_nonzero += sum(1 for x in regs[w_cut:dry_io.N_IW] if x) + sum(1 for x in qw[q_cut:] if x)
                legacy.update(json.dumps({**entry, 'written': regs[:w_cut] + regs[dry_io.N_IW:], 'qw': qw[:q_cut]},
                                         separators=(',', ':')).encode())
                w1_nonzero += sum(1 for x in regs[dry_io.W1_N_IW:dry_io.N_IW] if x) + sum(1 for x in qw[dry_io.W1_N_QW:] if x)
                w1.update(json.dumps({**entry, 'written': regs[:dry_io.W1_N_IW] + regs[dry_io.N_IW:], 'qw': qw[:dry_io.W1_N_QW]},
                                     separators=(',', ':')).encode())
                log.write(line + '\n')
                if a.limit and n >= a.limit:
                    break
        wall = time.perf_counter() - t0
        result.update(transactions=counts, mismatched_transactions=mismatched, echo_errors=echo_bad, first_mismatches=first,
                      plc_trace_sha256_of_rows=digest.hexdigest(),
                      legacy_projection_sha256_of_rows=legacy.hexdigest(), appended_register_nonzero_values=appended_nonzero,
                      w1_projection_sha256_of_rows=w1.hexdigest(), w1_projection_dropped_nonzero_values=w1_nonzero, wall_s=round(wall, 1),
                      wall_ms_per_transaction=round(wall / max(n, 1) * 1e3, 2),
                      twin_cell_state=twin.cell.cell.summary()['state'], twin_completed=twin.cell.cell.completed)
        if a.fault:
            result['safe_latch_held'] = bool(latch_ok)
            result['passed'] = bool(latch_ok) and mismatched == 0 and echo_bad == 0
        else:
            result['passed'] = mismatched == 0 and echo_bad == 0 and n > 0
    finally:
        if client:
            client.close()
        result['runtime_exit'] = runtime.stop()
        (out / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k not in ('build_receipt', 'first_mismatches')}, indent=2, default=str))
    if result.get('first_mismatches'):
        print(json.dumps(result['first_mismatches'][:2], default=str)[:5000])
    raise SystemExit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()

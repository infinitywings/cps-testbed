"""R2b: extract the per-scan robot-cell twin trace from a recorded native cycle (Python controllers in command).

The cycle driver records, at every physics frame, the handling instrument image and command
(handling_physics_witnesses), the Q502 image and controller summary (q502_physics_witnesses) and the outbound entry
images and controller summary (outbound_physics_witnesses); the cell's sequenced messages are in
outbound_message_events.json and handling_transport_messages.json. At every handling scan this script rebuilds the
inputs of the cell controllers:
- the handling image, the Q502 image and the two entry readings, as recorded;
- the outbound receiver claims (pending rows with a reported receipt after this scan's outbound step);
- the outbound replies of the previous scan, and the inbound replies (all inbound messages of the previous scan,
  answered as accepted unless the transport recorded otherwise).

Admission: the unchanged Python controllers with the driver glue (cell_plc.CellTwin), fed the recorded images
unquantized, must reproduce every recorded handling command, every Q502 controller summary and every message exactly.
Report only: the same twin fed the 2^-40 quantized images (what the PLC sees), compared with the recording.

Output: trace.jsonl.gz (one row per scan: tick, the quantized named image, the recorded outputs) and summary.json.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import cell_plc  # noqa: E402
from sim.materialflow.handling import HandlingImage, ReadyBody  # noqa: E402
from sim.materialflow.q502 import ProofImage  # noqa: E402
from sim.materialflow.receiving import EntryReading  # noqa: E402


def lines(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        yield from f


def typed(h, q, e):
    hi = HandlingImage(**{**h, 'ready_bodies': tuple(ReadyBody(**b) for b in h['ready_bodies'])})
    q = dict(q)
    for k in ('body_position_m', 'clamp_contact_N', 'clamp_strokes_m', 'hook_strokes_m', 'lid_position_m'):
        if q.get(k) is not None:
            q[k] = tuple(q[k])
    return hi, ProofImage(**q), {route: EntryReading(**row) for route, row in e.items()}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    case, out = a.case, a.output
    out.mkdir(parents=True, exist_ok=False)
    m = json.loads((case / 'manifest.json').read_text())
    plan = m['robot_transfer_plan']
    scan = round(plan['control_period_s'] / m['plan']['physics_dt_s'])
    twins = {'raw': cell_plc.CellTwin(plan, m['unload_plan'], m['q502_proof_plan'], m['order_count']),
             'quantized': cell_plc.CellTwin(plan, m['unload_plan'], m['q502_proof_plan'], m['order_count'])}
    outbound_events = json.loads((case / 'outbound_message_events.json').read_text())
    inbound_events = json.loads((case / 'handling_transport_messages.json').read_text())
    out_by_tick, in_by_tick = {}, {}
    for ev in outbound_events:
        out_by_tick.setdefault(ev['tick'], []).append(ev)
    for ev in inbound_events:
        in_by_tick.setdefault(ev['tick'], []).append(ev)
    streams = [lines(case / f) for f in ('handling_physics_witnesses.jsonl.gz', 'q502_physics_witnesses.jsonl.gz',
                                         'outbound_physics_witnesses.jsonl.gz')]
    failures = {'raw': [], 'quantized': []}
    kinds = {'raw': {}, 'quantized': {}}
    seen_out = {'raw': [], 'quantized': []}
    seen_in = {'raw': [], 'quantized': []}
    prev_out_replies, prev_in_replies = [], []
    in_sequence = 0
    scans = 0
    digest = hashlib.sha256()
    with gzip.open(out / 'trace.jsonl.gz', 'wt', encoding='utf-8') as trace:
        for frame, rows in enumerate(zip(*streams), 1):
            if frame % scan:
                continue
            h, q, o = (json.loads(r) for r in rows)
            if not (h['frame'] == q['frame'] == o['frame'] == frame):
                raise ValueError(f'stream misalignment at frame {frame}')
            tick = q['tick']
            hi, proof_image, entries = typed(h['instrument_image'], q['image'], o['entry_images'])
            claimed = {row['item_id'] for row in o['control']['pending'].values() if row['reported_received_tick'] is not None}
            v = cell_plc.build_inputs(tick, hi, proof_image, entries, claimed, prev_out_replies, prev_in_replies)
            recorded = {'command': h['command'], 'proof_control': q['control'],
                        'outbound': [ev['request'] for ev in out_by_tick.get(tick, [])],
                        'inbound': [{k: ev[k] for k in ('operation', 'transfer_id', 'item_id', 'source', 'tick')}
                                    for ev in in_by_tick.get(tick, [])]}
            for key, twin in twins.items():
                if key == 'raw':
                    args = (hi, proof_image, entries, claimed, prev_out_replies, prev_in_replies)
                else:
                    args = cell_plc.twin_view(v)
                command, proof_command, inbound, outbound = twin.scan(tick, *args)
                problems = []
                if command != h['command']:
                    problems.append(('command', command, h['command']))
                if twin.proof.summary() != q['control']:
                    problems.append(('proof_summary', twin.proof.summary(), q['control']))
                if outbound != recorded['outbound']:
                    problems.append(('outbound', outbound, recorded['outbound']))
                got_in = [{'operation': mm['operation'], **{k: mm['payload'][k] for k in ('transfer_id', 'item_id', 'source', 'tick')}}
                          for mm in inbound]
                if got_in != recorded['inbound']:
                    problems.append(('inbound', got_in, recorded['inbound']))
                for problem in problems:
                    kinds[key][problem[0]] = kinds[key].get(problem[0], 0) + 1
                if problems and len(failures[key]) < 20:
                    failures[key].append({'frame': frame, 'tick': tick, 'problems': problems})
                elif problems:
                    failures[key].append({'frame': frame, 'tick': tick})
                seen_out[key] += outbound
                seen_in[key] += inbound
            row = {'frame': frame, 'tick': tick, 'image': v, 'recorded': recorded}
            line = json.dumps(row, sort_keys=True, allow_nan=False)
            digest.update(line.encode())
            trace.write(line + '\n')
            scans += 1
            prev_out_replies = [ev['reply'] for ev in out_by_tick.get(tick, [])]
            prev_in_replies = []
            for ev in in_by_tick.get(tick, []):
                in_sequence += 1
                prev_in_replies.append({'accepted': True, 'sequence': in_sequence})
    summary = {'source_case': str(case), 'scans': scans, 'scan_frames': scan,
               'trace_sha256_of_rows': digest.hexdigest(),
               'mismatch_kinds': kinds, 'raw_twin_mismatched_scans': len(failures['raw']), 'quantized_twin_mismatched_scans': len(failures['quantized']),
               'outbound_messages': len(seen_out['raw']), 'inbound_messages': len(seen_in['raw']),
               'recorded_outbound_messages': len(outbound_events), 'recorded_inbound_messages': len(inbound_events),
               'raw_failures': failures['raw'][:20], 'quantized_failures': failures['quantized'][:20],
               'twin_inspection_histories': {k: v['reset_tick'] for k, v in twins['raw'].inspection_histories.items()},
               'final_cell_state': twins['raw'].cell.summary()['state'],
               'completed': twins['raw'].cell.completed}
    summary['admitted'] = (summary['raw_twin_mismatched_scans'] == 0 and summary['outbound_messages'] == len(outbound_events)
                           and summary['inbound_messages'] == len(inbound_events))
    (out / 'summary.json').write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps({k: v for k, v in summary.items() if not k.endswith('failures')}, indent=2, default=str))
    raise SystemExit(0 if summary['admitted'] else 1)


if __name__ == '__main__':
    main()

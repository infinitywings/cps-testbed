"""Goal 2 M1a (review R13): relate each recorded fill's duration to the wet source's buffer mass and nozzle flow.

Read-only re-read of a stored native packaging run (filler_events.json + wet_transactions.jsonl); no physics is run.
    .venv/Scripts/python.exe setup/diag_filler_head.py outputs/s01n_20261201/acceptance_v5 [--output <json>]
"""
import argparse
import bisect
import json
from pathlib import Path

TICK_HZ = 600


def fills(events):
    out, start = [], None
    for e in events:
        if e.get('event') != 'state':
            continue
        if e['to'] == 'FILL':
            start = e
        elif e['to'] == 'TAIL' and start:
            out.append((start['item_id'], start['tick'] / TICK_HZ, e['tick'] / TICK_HZ))
            start = None
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('run', type=Path)
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    rows = []
    with open(a.run / 'wet_transactions.jsonl', encoding='utf-8') as fh:
        for line in fh:
            snap = json.loads(line)['response'].get('snapshot')
            if snap:
                rows.append(snap)
    ts = [r['time'] for r in rows]
    result = {'run': a.run.as_posix(), 'lanes': {}}
    for lane, events in json.loads((a.run / 'filler_events.json').read_text()).items():
        lane_rows = []
        for item, t0, t1 in fills(events):
            i, k = bisect.bisect_left(ts, t0 + 2), bisect.bisect_left(ts, t1 - .2)
            if k >= len(rows):
                continue
            flows = [r[lane]['nozzleFlow'] for r in rows[i:k]]
            lane_rows.append({'item': item, 'fill_start_s': round(t0, 2), 'fill_s': round(t1 - t0, 2),
                              'buffer_kg_start': round(rows[i][lane]['bufferMass'], 3),
                              'buffer_kg_end': round(rows[k][lane]['bufferMass'], 3),
                              'inlet_mass_kg_end': round(rows[k][lane]['inletMass'], 6),
                              'mean_nozzle_flow_kg_s': round(sum(flows) / len(flows), 5)})
        result['lanes'][lane] = lane_rows
    for lane, lr in result['lanes'].items():
        for r in lr:
            print(lane, r)
    if a.output:
        a.output.write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

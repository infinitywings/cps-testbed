"""C2-P2 dose reader: the dry fillers request, the plant PLC grants and meters, the body receives (phase C2).

Reads the attempt folder only. Criteria:
  D1 the run declares dose coupling and the worker's dose twin stayed clean (0 dose differences, 0 command differences);
  D2 every staged head command is the PLC's: the native owner's staged payloads, replayed tick by tick, equal the
     decoded PLC head commands of the same tick (and nothing else ever staged a head);
  D3 every request is granted at once and a head is never open without a request (head = request at every tick);
  D4 4 doses per lane, read from the PLC's head image (Dones, LastOpenTick, LastReportedKg);
  D5 each dose matches, in order, the filler completion of the body at FILL on that lane: the grant precedes the
     completion and follows the previous completion;
  D6 |wet metered - physical contents of that body| <= 1e-6 kg (revised: post-report tail drip, about 6e-8 kg);
  D7 |wet metered - dry filler reported load| <= 1e-4 kg.
Gate C: with the plan's lane_heads (lane A from line 1 head A, lane B from line 2 head B) each lane is read on its own
head of its own line, and D4 becomes: each lane's doses equal its filler completions, at least two per lane (two orders
per line). Without lane_heads the reader is the C2 reader, unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import wet_plc  # noqa: E402



def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    c = a.case
    nl = c / 'native_line'
    m = json.loads((c / 'manifest.json').read_text())
    r = json.loads((c / ('result.json' if (c / 'result.json').exists() else 'failure.json')).read_text())
    res = json.loads((nl / 'result.json').read_text())
    wp = res.get('wet_plc') or {}
    jt = json.loads((nl / 'join.json').read_text())['join_tick']
    cfg = m['plan']['native_line']
    lane_heads = {L: (int(v[0]), v[1]) for L, v in cfg['lane_heads'].items()} if cfg.get('lane_heads') else {'A': (1, 'A'), 'B': (1, 'B')}
    heads = {L: f'line{n}_fill_{H.lower()}' for L, (n, H) in lane_heads.items()}
    n_lines = len(cfg.get('lines') or [0])
    dual = bool(cfg.get('lane_heads'))
    staged_at = {}
    for tid, tx in res['transactions'].items():
        staged_at[int(tid.rsplit('-', 1)[1])] = tx['payload']
    staged = {L: 0. for L in heads}
    head_mismatch = request_mismatch = n = 0
    doses = {L: [] for L in heads}
    last = {L: (0, 0, 0.) for L in heads}
    first = []
    for raw in (nl / 'wet_plc_trace.jsonl').open():
        t = json.loads(raw)
        n += 1
        tick = t['tick']
        cmd, status, numbers = wet_plc.decode(t['qw'], t['ql'], n_lines)
        if tick in staged_at:  # staged at this tick's scan, applied from this tick on
            staged = {L: staged_at[tick][heads[L]] for L in heads}
        req = dict(zip(heads, t.get('req', [None] * len(heads))))
        for L in heads:
            plc = cmd[heads[L]] / 1000
            if plc != staged[L]:
                head_mismatch += 1
                if len(first) < 5:
                    first.append({'tick': tick, 'lane': L, 'plc': plc, 'staged': staged[L]})
            if req[L] is None or (plc == 1.) != bool(req[L]):
                request_mismatch += 1
            ln, H = lane_heads[L]
            h, num = status['heads'][f'{ln}{H}'], numbers[f'{ln}{H}']
            if h['dones'] != last[L][0]:
                doses[L].append({'dones': h['dones'], 'open_tick': num['last_open_tick'], 'kg': num['last_reported_kg'], 'reported_tick': tick})
            last[L] = (h['dones'], num['last_open_tick'], num['last_reported_kg'])
    completed = r.get('fillers', {})
    contents = r.get('contents', {}).get('items', {})
    matches = {}
    ok5 = ok6 = ok7 = True
    for L in heads:
        items = sorted(completed.get(L, {}).get('completed', {}).items(), key=lambda kv: kv[1]['tick'])
        rows = []
        prev_s = 0.
        for d, (item, comp) in zip(doses[L], items):
            open_s = (d['open_tick'] - jt + 1) * 0.1
            done_s = comp['tick'] / 600
            body = contents.get(item, [None])[0]
            row = {'item': item, 'open_tick': d['open_tick'], 'open_s': round(open_s, 1), 'completion_s': done_s, 'wet_kg': d['kg'],
                   'contents_kg': body, 'dry_reported_kg': comp['reported_load_kg'],
                   'wet_minus_contents': None if body is None else d['kg'] - body, 'wet_minus_dry': d['kg'] - comp['reported_load_kg']}
            ok5 &= prev_s < open_s < done_s
            ok6 &= body is not None and abs(d["kg"] - body) <= 1e-6
            ok7 &= abs(d['kg'] - comp['reported_load_kg']) <= 1e-4
            prev_s = done_s
            rows.append(row)
        ok5 &= len(doses[L]) == len(items)
        matches[L] = rows
    checks = {
        'D1_dose_coupling_twin_clean': m.get('actual_PLC_dose_coupling') is True and wp.get('dose_differences') == 0 and wp.get('command_differences') == 0,
        'D2_staged_heads_are_plc': n > 0 and head_mismatch == 0,
        'D3_head_equals_request': request_mismatch == 0,
        **({'D4_doses_equal_fills_at_least_two': all(len(doses[L]) == len(completed.get(L, {}).get('completed', {})) >= 2 for L in heads)}
           if dual else {'D4_four_doses_per_lane': all(len(doses[L]) == 4 for L in heads)}),
        'D5_doses_match_filler_completions': ok5,
        'D6_wet_equals_contents_1e-6': ok6,
        'D7_wet_vs_dry_1e-4': ok7,
    }
    out = {'case': str(c), 'checks': checks, 'passed': all(checks.values()), 'wet_transactions': n, 'join_tick': jt,
           'head_mismatches': head_mismatch, 'request_mismatches': request_mismatch, 'doses': matches, 'first_bad': first,
           'reader_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    a.output.write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps({k: out[k] for k in ('checks', 'passed', 'wet_transactions')}, indent=2))
    raise SystemExit(0 if out['passed'] else 1)


if __name__ == '__main__':
    main()

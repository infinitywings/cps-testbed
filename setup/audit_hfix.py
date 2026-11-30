"""Independent reader for plan H-fix gates HF1 and HF2 (docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md).

Reads only the recorded rows (line_res.csv), the run plan and the driver log of a run_native_trip_driver.py case.
- HF1 ('hfix-drain'): in the drain stage the mix -> reactor cut acts once, on the combined mix level (< 0.015 m), never
  reopens while the combined level stays below 0.040 m, and |toReactor flow| <= 1e-4 kg/s from 2 s after the cut to the
  stage end.
- HF2 ('hfix-recirc'): with recirculation stopped while mix -> reactor draws mix2, |recirculation flow| <= 1e-4 kg/s from
  2 s after the stop to the stage end; after the inlet-high cut, the effective recirculation command is 0 while
  inletHigh holds, |recirculation flow| <= 1e-4 kg/s from 2 s after the cut, and mix2 rises at most 0.0009 m.
Both also require a completed producer, native exit 0 and every row to the end of the driver's program.

    python setup/audit_hfix.py --case <pilot dir> --output <new dir>
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

FLOW_LIMIT = 1e-4
SETTLE_S = 2.
LOW_TRIP_M, LOW_RELEASE_M = .015, .040
RISE_LIMIT_M = .0009
Q = 'line[1].'


def num(v):
    """Recorded Booleans are written as True/False; everything else is a number."""
    return 1. if v == 'True' else 0. if v == 'False' else float(v)


def load(case):
    with (case / 'line_res.csv').open() as f:
        rows = [{k: num(v) for k, v in r.items()} for r in csv.DictReader(f)]
    return rows, json.loads((case / 'plan.json').read_text()), json.loads((case / 'result.json').read_text())


def window(result, name):
    st = next((s for s in result['driver_log'] if s['name'] == name), None)
    return (st['time_s'], st.get('end_s')) if st else (None, None)


def within(rows, a, b):
    return [r for r in rows if a - 1e-9 <= r['time'] <= (b if b is not None else float('inf')) + 1e-9]


def combined(r):
    return (r[Q + 'mix1.level'] + r[Q + 'mix2.level']) / 2


def hf1(rows, result):
    a, b = window(result, 'mix -> reactor to the mix-low switch')
    if a is None:
        return {'passed': False, 'reason': 'drain stage missing'}
    w = within(rows, a, b)
    cut = next((r for r in w if r[Q + 'effective[4]'] <= 0 and r['time'] > a + .5), None)
    if cut is None:
        return {'passed': False, 'reason': 'mix -> reactor cut never acted'}
    after = [r for r in w if r['time'] >= cut['time']]
    reopen = [r['time'] for r in after if r[Q + 'effective[4]'] > 0 and combined(r) < LOW_RELEASE_M]
    settled = [r for r in after if r['time'] >= cut['time'] + SETTLE_S]
    max_flow = max((abs(r[Q + 'toReactor.massFlow']) for r in settled), default=None)
    checks = {'cut_on_combined_low': combined(cut) < LOW_TRIP_M + 1e-4, 'no_reopening': not reopen,
              'flow_after_cut': max_flow is not None and max_flow <= FLOW_LIMIT}
    return {'passed': all(checks.values()), 'checks': checks, 'cut_time_s': cut['time'], 'combined_level_at_cut_m': combined(cut),
            'mix2_level_at_cut_m': cut[Q + 'mix2.level'], 'reopen_times_s': reopen[:20], 'max_flow_after_cut_kg_s': max_flow,
            'stage_s': [a, b]}


def hf2(rows, result):
    a, b = window(result, 'recirculation stopped, mix -> reactor')
    c, d = window(result, 'feed mix to inlet-high, recirculation commanded')
    if a is None or c is None:
        return {'passed': False, 'reason': 'HF2 stages missing'}
    stopped = within(rows, a + SETTLE_S, b)
    stop_flow = max((abs(r[Q + 'recirculation.dischargeCheck.m_flow']) for r in stopped), default=None)
    feed = within(rows, c, d)
    # Reader v4 (declared 30 Nov 2026, before HF2 v4): each inlet-high cut is judged on its own hold, from the cut to its
    # release (or the stage end); a hold shorter than the 2 s settling time counts as chatter.
    holds, start = [], None
    for r in feed:
        on = r[Q + 'inletHigh'] > .5
        if on and start is None:
            start = r
        elif not on and start is not None:
            holds.append((start, r['time']))
            start = None
    if start is not None:
        holds.append((start, None))
    if not holds:
        return {'passed': False, 'reason': 'inlet-high never acted', 'stopped_max_flow_kg_s': stop_flow}
    per_cut = []
    for cut, end in holds:
        held = [r for r in feed if r['time'] >= cut['time'] and (end is None or r['time'] < end)]
        settled = [r for r in held if r['time'] >= cut['time'] + SETTLE_S]
        per_cut.append({'cut_s': cut['time'], 'release_s': end,
                        'held_s': (end if end is not None else held[-1]['time']) - cut['time'],
                        'effective_open_s': [r['time'] for r in held if r[Q + 'effective[3]'] > 0][:10],
                        'max_flow_kg_s': max((abs(r[Q + 'recirculation.dischargeCheck.m_flow']) for r in settled), default=0.),
                        'mix2_rise_m': max(r[Q + 'mix2.level'] for r in held) - cut[Q + 'mix2.level']})
    released = [h for h in per_cut if h['release_s'] is not None]
    checks = {'stopped_recirculation_isolated': stop_flow is not None and stop_flow <= FLOW_LIMIT,
              'inlet_high_stops_recirculation': all(not h['effective_open_s'] for h in per_cut),
              'flow_after_inlet_high': all(h['max_flow_kg_s'] <= FLOW_LIMIT for h in per_cut),
              'mix2_rise_after_inlet_high': all(h['mix2_rise_m'] <= RISE_LIMIT_M for h in per_cut),
              'no_chatter': all(h['held_s'] >= SETTLE_S for h in released)}
    return {'passed': all(checks.values()), 'checks': checks, 'stopped_max_flow_kg_s': stop_flow, 'inlet_high_cuts': per_cut,
            'stages_s': {'stopped': [a, b], 'feed': [c, d]}}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--case', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    rows, plan, result = load(a.case)
    completion = {'producer_completed': bool(result.get('producer_completed')), 'native_exit_0': result.get('native_process_exit_code') == 0,
                  'driver_finished': result.get('driver_done_s') is not None and not result.get('driver_stuck'),
                  'rows_to_end': bool(rows) and result.get('driver_done_s') is not None and rows[-1]['time'] >= result['driver_done_s'] - 1e-6}
    program = plan['program']
    gate = hf1(rows, result) if program == 'hfix-drain' else hf2(rows, result) if program == 'hfix-recirc' else {'passed': False, 'reason': 'not an H-fix program'}
    readback = {'program': program, 'completion': completion, 'gate': gate,
                'passed': all(completion.values()) and gate.get('passed', False),
                'inputs_sha256': {n: hashlib.sha256((a.case / n).read_bytes()).hexdigest() for n in ('line_res.csv', 'plan.json', 'result.json')},
                'reader_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'whole_testbed_qualified': False}
    (out / 'readback.json').write_text(json.dumps(readback, indent=2) + '\n')
    print(json.dumps({k: readback[k] for k in ('program', 'passed', 'completion', 'gate')}, indent=2))
    raise SystemExit(0 if readback['passed'] else 1)


if __name__ == '__main__':
    main()

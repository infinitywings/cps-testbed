"""S0-4 (docs/PLAN_NEXT_STEPS_20261109_EN.md, "S0 resolutions", item 4): event-level cycle chart of Gate C run gc_v3.

Reads only recorded events of outputs/plant_gc_20261118/gc_v3/attempt_1 (600 Hz ticks; seconds = tick / 600):
- physical_transfers.json: per body, zone occupancy = [received_tick into the zone, departed_tick out of it] from the
  native pose/contact witnesses;
- filler_events.json, capper_controller_events.json, loading_controller_events.json: station state transitions;
- gc_v3_evidence/causal_trace.jsonl.gz: wet-line phase per line on the common clock (t_s).
No configured duration is used. Writes docs/evidence/s0-20261124/cycle_chart_gc_v3.json and prints the stage table.

Capacity per station = servers * 3600 / mean measured service time (filler and capper: one per lane; the robot cell,
which includes the Q502 test it waits on, is one server for both lanes). Demand candidate = 0.8 * bottleneck capacity.
"""
import collections
import gzip
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'outputs/plant_gc_20261118/gc_v3/attempt_1'
TRACE = ROOT / 'outputs/plant_gc_20261118/gc_v3_evidence/causal_trace.jsonl.gz'
OUT = ROOT / 'docs/evidence/s0-20261124/cycle_chart_gc_v3.json'
HZ = 600.
DEMAND_FRACTION = .8


def load(name):
    return json.loads((RUN / name).read_text())


def zone_occupancy(transfers):
    """Per item and zone: entry and exit seconds from transfer witnesses (exit None if the body is still there)."""
    by_item = collections.defaultdict(dict)
    for r in sorted(transfers.values(), key=lambda r: r['departed_tick']):
        item = r['item_id']
        by_item[item].setdefault(r['receiver'], {})['in_s'] = r['received_tick'] / HZ if r.get('received_tick') is not None else None
        by_item[item].setdefault(r['sender'], {})['out_s'] = r['departed_tick'] / HZ
    return by_item


def cycles(events, start_to, end_to, key='item_id'):
    """Intervals from a transition into start_to to the next transition into end_to, per body."""
    rows, open_ = [], None
    for e in events:
        if e['to'] == start_to:
            open_ = (e[key], e['tick'])
        elif e['to'] == end_to and open_:
            rows.append({'item': open_[0], 'start_s': open_[1] / HZ, 'end_s': e['tick'] / HZ, 'duration_s': (e['tick'] - open_[1]) / HZ})
            open_ = None
    return rows


def robot_cycles(events, censored):
    """A load-controller cycle runs from leaving IDLE for a body to its return to IDLE after the proof and unload; a cycle
    still open when the record ends is right-censored and appended to `censored` (not counted in the service time)."""
    rows, open_ = [], None
    for e in events:
        if e['from'] == 'IDLE' and e['item_id']:
            open_ = (e['item_id'], e['tick'])
        elif e['to'] in ('IDLE', 'DONE') and open_ and e['tick'] > open_[1]:
            rows.append({'item': open_[0], 'start_s': open_[1] / HZ, 'end_s': e['tick'] / HZ, 'duration_s': (e['tick'] - open_[1]) / HZ})
            open_ = None
    if open_:
        censored.append({'item': open_[0], 'start_s': open_[1] / HZ, 'last_event_s': events[-1]['tick'] / HZ, 'last_state': events[-1]['to']})
    return rows


def wet_phases():
    """Per line, intervals of each wet PLC phase on the common clock (negative t_s = native time before the join)."""
    current, rows = [None, None], [[], []]
    with gzip.open(TRACE, 'rt') as f:
        for line in f:
            r = json.loads(line)
            if r['kind'] != 'wet':
                continue
            phases = r['data'].get('phase')
            if not phases:
                continue
            for i, ph in enumerate(phases[:2]):
                if current[i] is None or current[i][0] != ph:
                    if current[i] is not None:
                        rows[i].append({'phase': current[i][0], 'start_s': current[i][1], 'end_s': r['t_s']})
                    current[i] = (ph, r['t_s'])
    for i in range(2):
        if current[i] is not None:
            rows[i].append({'phase': current[i][0], 'start_s': current[i][1], 'end_s': None})
    return rows


def stats(values):
    return {'n': len(values), 'mean_s': statistics.mean(values) if values else None, 'min_s': min(values) if values else None,
            'max_s': max(values) if values else None}


def main():
    transfers = load('physical_transfers.json')
    occ = zone_occupancy(transfers)
    filler, capper, robot = load('filler_events.json'), load('capper_controller_events.json'), load('loading_controller_events.json')
    fill = {lane: cycles(ev, 'CLAMP', 'DONE') for lane, ev in filler.items()}
    cap = {lane: cycles(ev, 'CENTER', 'DONE', key='body_id') for lane, ev in capper.items()}
    censored = []
    rob = robot_cycles(robot, censored)
    zones = {}
    for item, z in occ.items():
        for name, w in z.items():
            if w.get('in_s') is not None and w.get('out_s') is not None and w['out_s'] >= w['in_s']:
                zones.setdefault(name.rstrip('0123456789').rstrip('_') if name.startswith(('GOOD', 'REJECT', 'STAGE')) else name, []).append(
                    {'item': item, 'zone': name, 'in_s': w['in_s'], 'out_s': w['out_s'], 'dwell_s': w['out_s'] - w['in_s']})
    # PICK wait: did a body wait at PICK for the robot (robot-limited) or the robot wait for a body (starved)?
    pick_wait = [{'item': r['item'], 'pick_arrival_s': occ[r['item']].get('PICK_' + r['item'][0], {}).get('in_s'), 'robot_start_s': r['start_s']}
                 for r in rob]
    for p in pick_wait:
        p['body_waited_s'] = (p['robot_start_s'] - p['pick_arrival_s']) if p['pick_arrival_s'] is not None else None
    robot_gaps = [b['start_s'] - a['end_s'] for a, b in zip(rob, rob[1:])]
    service = {'filler_A': stats([r['duration_s'] for r in fill.get('A', [])]), 'filler_B': stats([r['duration_s'] for r in fill.get('B', [])]),
               'capper_A': stats([r['duration_s'] for r in cap.get('A', [])]), 'capper_B': stats([r['duration_s'] for r in cap.get('B', [])]),
               'robot_cell': stats([r['duration_s'] for r in rob])}
    capacity = {'filler_pair_per_h': sum(3600 / service[k]['mean_s'] for k in ('filler_A', 'filler_B') if service[k]['mean_s']),
                'capper_pair_per_h': sum(3600 / service[k]['mean_s'] for k in ('capper_A', 'capper_B') if service[k]['mean_s']),
                'robot_cell_per_h': 3600 / service['robot_cell']['mean_s'] if service['robot_cell']['mean_s'] else None}
    bottleneck = min((v, k) for k, v in capacity.items() if v)
    wet = wet_phases()
    batch_starts = [[r['start_s'] for r in line if r['phase'] == 'water'] for line in wet]
    out = {'run': 'gc_v3 attempt_1', 'clock': 'seconds = tick / 600 (dry cell clock); wet phases on the causal trace t_s',
           'station_cycles': {'filler': fill, 'capper': cap, 'robot_cell': rob}, 'zone_dwell': zones, 'pick_wait': pick_wait,
           'robot_idle_gaps_s': robot_gaps, 'censored_robot_cycles': censored, 'service_time': service, 'capacity_packages_per_h': capacity,
           'bottleneck': {'stage': bottleneck[1], 'packages_per_h': bottleneck[0]},
           'demand_candidate_packages_per_h': DEMAND_FRACTION * bottleneck[0], 'demand_fraction': DEMAND_FRACTION,
           'wet_phases': {'line1': wet[0], 'line2': wet[1]}, 'wet_batch_starts_s': {'line1': batch_starts[0], 'line2': batch_starts[1]},
           'scope': 'one gc_v3 run: 4 robot-handled bodies, 8 filler and 6 capper cycles; service means are over these samples only'}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + '\n')
    for k, v in service.items():
        print(f"{k:12s} n={v['n']} mean={v['mean_s'] and round(v['mean_s'], 1)} min={v['min_s'] and round(v['min_s'], 1)} max={v['max_s'] and round(v['max_s'], 1)}")
    print('robot cycles', [(r['item'], round(r['start_s'], 1), round(r['duration_s'], 1)) for r in rob])
    print('censored robot cycles', censored)
    print('robot idle gaps', [round(g, 1) for g in robot_gaps], 'pick waits', [(p['item'], p['body_waited_s'] and round(p['body_waited_s'], 1)) for p in pick_wait])
    print('capacity', {k: v and round(v, 1) for k, v in capacity.items()}, 'bottleneck', bottleneck[1], round(bottleneck[0], 1),
          'demand', round(DEMAND_FRACTION * bottleneck[0], 1))
    for k, v in zones.items():
        if k in ('FILL_A', 'FILL_B', 'CAP_A', 'CAP_B', 'WEIGH_A', 'WEIGH_B', 'PICK_A', 'PICK_B', 'ROBOT', 'Q502'):
            print(f"  zone {k:8s} n={len(v)} dwell mean={round(statistics.mean(x['dwell_s'] for x in v), 1)}")
    for i, line in enumerate(wet):
        durs = collections.defaultdict(list)
        for r in line:
            if r['end_s'] is not None:
                durs[r['phase']].append(r['end_s'] - r['start_s'])
        print(f'wet line {i + 1}: batches started {len(batch_starts[i])};', {k: round(statistics.mean(v), 1) for k, v in durs.items()})


if __name__ == '__main__':
    main()

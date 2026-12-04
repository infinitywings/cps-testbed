"""S0-4 (docs/PLAN_NEXT_STEPS_20261109_EN.md, "S0 resolutions", item 4): event-level cycle chart of Gate C run gc_v3.

Reads only recorded events of outputs/plant_gc_20261118/gc_v3/attempt_1 (600 Hz ticks; seconds = tick / 600):
- physical_transfers.json: per body, zone occupancy = [received_tick into the zone, departed_tick out of it] from the
  native pose/contact witnesses;
- filler_events.json, capper_controller_events.json, loading_controller_events.json: station state transitions;
- gc_v3_evidence/causal_trace.jsonl.gz: wet-line phase per line on the common clock (t_s).
No configured duration is used. Writes docs/evidence/s0-20261124/cycle_chart_gc_v3.json and prints the stage table.

Capacity per station = servers * 3600 / mean measured service time (filler and capper: one per lane; the robot cell,
which includes the Q502 test it waits on, is one server for both lanes). Demand candidate = 0.8 * bottleneck capacity.

--figure (G0 review, issue #9) renders the stored chart docs/evidence/s0-20261124/cycle_chart_gc_v3.json as a Gantt figure,
docs/figures/cycle_chart_gc_v3.svg. It reads only that JSON (no run files, no recomputation) and never rewrites it. It needs
matplotlib, which the project venv does not carry; the repo's other drawing scripts run under C:/cps-envs/gdn:
    C:/cps-envs/gdn/Scripts/python.exe setup/cycle_chart_gc_v3.py --figure
"""
import argparse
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


FIGURE = ROOT / 'docs/figures/cycle_chart_gc_v3.svg'
LANE_COLOR = {'A': '#2f6db5', 'B': '#2e8a57'}
PHASE_COLOR = {'wait': '#d9dde3', 'water': '#9cc3e6', 'stock': '#7fb0dc', 'mix': '#5d97cf', 'transfer': '#b9c4d0', 'heat': '#e39b6b',
               'hold': '#d07a45', 'cool': '#7fc3c0', 'release': '#a7cf8c', 'done': '#eef0f3'}


def figure():
    """Gantt view of the stored S0-4 chart (reads OUT only)."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    matplotlib.rcParams.update({'svg.hashsalt': 'cycle_chart_gc_v3', 'svg.fonttype': 'none', 'font.family': 'DejaVu Sans'})
    d = json.loads(OUT.read_text())
    sc, zd = d['station_cycles'], d['zone_dwell']
    rows = [('Filler A  (CLAMP→DONE)', [(r['item'], r['start_s'], r['end_s']) for r in sc['filler']['A']], 'station'),
            ('Filler B  (CLAMP→DONE)', [(r['item'], r['start_s'], r['end_s']) for r in sc['filler']['B']], 'station'),
            ('Capper A  (CENTER→DONE)', [(r['item'], r['start_s'], r['end_s']) for r in sc['capper']['A']], 'station'),
            ('Capper B  (CENTER→DONE)', [(r['item'], r['start_s'], r['end_s']) for r in sc['capper']['B']], 'station'),
            ('WEIGH A  (zone dwell)', [(r['item'], r['in_s'], r['out_s']) for r in zd['WEIGH_A']], 'zone'),
            ('WEIGH B  (zone dwell)', [(r['item'], r['in_s'], r['out_s']) for r in zd['WEIGH_B']], 'zone'),
            ('PICK A  (dwell: waiting for robot)', [(r['item'], r['in_s'], r['out_s']) for r in zd['PICK_A']], 'wait'),
            ('PICK B  (dwell: waiting for robot)', [(r['item'], r['in_s'], r['out_s']) for r in zd['PICK_B']], 'wait'),
            ('Robot cell  (IDLE→IDLE, one server)', [(r['item'], r['start_s'], r['end_s']) for r in sc['robot_cell']], 'robot'),
            ('Q502  (zone dwell, inside the robot cycle)', [(r['item'], r['in_s'], r['out_s']) for r in zd['Q502']], 'zone'),
            ('ROBOT unload hand-over  (zone dwell)', [(r['item'], r['in_s'], r['out_s']) for r in zd['ROBOT']], 'zone')]
    fig = plt.figure(figsize=(17, 10.2), facecolor='white')
    ax = fig.add_axes([0.205, 0.33, 0.56, 0.55])
    t_end = 800.
    for i, (label, bars, kind) in enumerate(rows):
        y = len(rows) - 1 - i
        if kind == 'robot':
            ax.axhspan(y - .48, y + .48, color='#fff4e0', zorder=0)
        for item, a, b in bars:
            col = LANE_COLOR[item[0]]
            ax.barh(y, b - a, left=a, height=.62, color=col if kind != 'wait' else 'white', edgecolor=col,
                    hatch='///' if kind == 'wait' else None, alpha=.92 if kind != 'wait' else 1., lw=1.0, zorder=2)
            txt = f'{item}  {b - a:.1f} s' if kind == 'robot' else (item if b - a >= 22 else '')
            if txt:
                ax.text((a + b) / 2, y, txt, ha='center', va='center', fontsize=8.5 if kind == 'robot' else 7.5,
                        color='white', weight='bold' if kind == 'robot' else 'normal', zorder=3,
                        bbox=dict(boxstyle='round,pad=.15', fc=col, ec='none') if kind == 'wait' else None)
    y_rob = len(rows) - 1 - [r[2] for r in rows].index('robot')
    for c in d['censored_robot_cycles']:
        col = LANE_COLOR[c['item'][0]]
        ax.barh(y_rob, c['last_event_s'] - c['start_s'], left=c['start_s'], height=.62, color='white', edgecolor=col, hatch='xx', lw=1.0, zorder=2)
        ax.text(c['last_event_s'] + 6, y_rob, f"{c['item']} censored\n({c['last_state']}, {c['last_event_s']:.1f} s)",
                fontsize=7, color='#52606d', va='center')
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows][::-1], fontsize=9.5)
    ax.set_xlim(0, t_end)
    ax.set_ylim(-.7, len(rows) - .3)
    ax.set_xlabel('Dry-cell clock [s]  (tick / 600; recorded events of gc_v3 attempt_1)', fontsize=10)
    ax.grid(axis='x', alpha=.25)
    ax.spines[['top', 'right']].set_visible(False)
    gaps = d['robot_idle_gaps_s']
    # Wet panel (causal-trace clock).
    wx = fig.add_axes([0.205, 0.08, 0.56, 0.14])
    lines = d['wet_phases']
    lo = min(r['start_s'] for v in lines.values() for r in v)
    for j, key in enumerate(('line1', 'line2')):
        y = 1 - j
        for r in lines[key]:
            a, b = r['start_s'], (r['end_s'] if r['end_s'] is not None else t_end)
            wx.barh(y, b - a, left=a, height=.6, color=PHASE_COLOR.get(r['phase'], '#cccccc'), edgecolor='white', lw=.6)
            if b - a > 140:
                wx.text((a + b) / 2, y, r['phase'] + ('' if r['end_s'] is None else f'\n{b - a:.0f} s'), ha='center', va='center', fontsize=7)
    wx.axvspan(0, t_end, color='#fff4e0', zorder=0)
    wx.text(t_end / 2, 1.55, 'dry-cell window above', ha='center', fontsize=7.5, color='#8a4f0c')
    wx.set_yticks([1, 0])
    wx.set_yticklabels(['Wet line 1 (phase)', 'Wet line 2 (phase)'], fontsize=9.5)
    wx.set_xlim(lo - 20, t_end)
    wx.set_ylim(-.5, 1.85)
    wx.set_xlabel('Common clock t_s [s]  (causal trace; negative = native wet time before the dry join). One batch per line: no wet-supply rate is derived.', fontsize=9)
    wx.spines[['top', 'right']].set_visible(False)
    wx.grid(axis='x', alpha=.25)
    # Summary panel.
    sv, cap = d['service_time'], d['capacity_packages_per_h']
    q502 = [r['dwell_s'] for r in zd['Q502']]
    lines_txt = [('Measured service time (mean, n, range)', True),
                 (f"Filler A   {sv['filler_A']['mean_s']:.1f} s  n={sv['filler_A']['n']}  ({sv['filler_A']['min_s']:.1f}–{sv['filler_A']['max_s']:.1f})", False),
                 (f"Filler B   {sv['filler_B']['mean_s']:.1f} s  n={sv['filler_B']['n']}  ({sv['filler_B']['min_s']:.1f}–{sv['filler_B']['max_s']:.1f})", False),
                 (f"Capper A   {sv['capper_A']['mean_s']:.2f} s  n={sv['capper_A']['n']}", False),
                 (f"Capper B   {sv['capper_B']['mean_s']:.2f} s  n={sv['capper_B']['n']}", False),
                 (f"Robot cell {sv['robot_cell']['mean_s']:.1f} s  n={sv['robot_cell']['n']}  ({sv['robot_cell']['min_s']:.1f}–{sv['robot_cell']['max_s']:.1f})", False),
                 ('', False),
                 ('Capacity, packages per hour', True),
                 (f"Filler pair   {cap['filler_pair_per_h']:.1f}", False),
                 (f"Capper pair   {cap['capper_pair_per_h']:.1f}", False),
                 (f"Robot cell    {cap['robot_cell_per_h']:.1f}   ← bottleneck", False),
                 ('', False),
                 (f"Demand frozen for S1: {d['demand_candidate_packages_per_h']:.1f} per hour", True),
                 (f"= {d['demand_fraction']} × {d['bottleneck']['packages_per_h']:.1f} (whole cell, split equally by line)", False),
                 ('', False),
                 ('Zone dwell means', True),
                 (f"WEIGH {statistics.mean(r['dwell_s'] for r in zd['WEIGH_A'] + zd['WEIGH_B']):.1f} s;  Q502 {statistics.mean(q502):.1f} s (n={len(q502)})", False),
                 (f"   Q502 lane A (REJECT + lid scrap) {statistics.mean(r['dwell_s'] for r in zd['Q502'] if r['item'][0] == 'A'):.1f} s", False),
                 (f"   Q502 lane B (PASS) {statistics.mean(r['dwell_s'] for r in zd['Q502'] if r['item'][0] == 'B'):.1f} s", False),
                 (f"ROBOT unload hand-over {statistics.mean(r['dwell_s'] for r in zd['ROBOT']):.1f} s", False),
                 (f"Robot idle between cycles {', '.join(f'{g:.2f}' for g in gaps)} s:", False),
                 ('   bodies queue at PICK (hatched)', False),
                 ('', False),
                 ('Scope', True),
                 ('One run; 3 complete robot cycles (2 A, 1 B),', False),
                 ('8 filler and 6 capper cycles. No configured', False),
                 ('duration is used. Carry-forward to the current', False),
                 ('cell: docs/evidence/g0-20261203/', False),
                 ('CYCLE_CHART_CARRY_FORWARD.md', False)]
    y0 = .875
    for txt, bold in lines_txt:
        fig.text(.785, y0, txt, fontsize=9.3, weight='bold' if bold else 'normal', color='#1f2933' if bold else '#3e4c59', family='DejaVu Sans')
        y0 -= .026
    fig.legend(handles=[Patch(color=LANE_COLOR['A'], label='lane A body (weak closure → Q502 REJECT)'),
                        Patch(color=LANE_COLOR['B'], label='lane B body (→ Q502 PASS → GOOD)'),
                        Patch(facecolor='white', edgecolor='#52606d', hatch='///', label='zone dwell spent waiting'),
                        Patch(facecolor='white', edgecolor='#52606d', hatch='xx', label='right-censored cycle (not counted)')],
               loc='upper left', bbox_to_anchor=(.205, .925), ncol=4, fontsize=8.8, frameon=False)
    fig.text(.02, .965, 'Event-level cycle chart — Gate C run gc_v3 (19 November 2026)', fontsize=17, weight='bold', color='#1b2f49')
    fig.text(.02, .938, 'S0-4 reader setup/cycle_chart_gc_v3.py; every bar is a recorded interval from native transfer witnesses, '
             'station controller transitions or the wet causal trace. Source: docs/evidence/s0-20261124/cycle_chart_gc_v3.json.',
             fontsize=9.5, color='#44546a')
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURE, facecolor='white', metadata={'Date': None})
    plt.close(fig)
    FIGURE.write_text('\n'.join(line.rstrip() for line in FIGURE.read_text(encoding='utf-8').splitlines()) + '\n', encoding='utf-8')
    print('wrote', FIGURE.relative_to(ROOT))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--figure', action='store_true', help='render the stored chart JSON as docs/figures/cycle_chart_gc_v3.svg (no recomputation)')
    if parser.parse_args().figure:
        figure()
    else:
        main()

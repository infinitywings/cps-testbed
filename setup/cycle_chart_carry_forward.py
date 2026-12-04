"""G0 review (issue #9): carry the S0-4 event-level cycle chart of gc_v3 forward to the current dry cell.

Reads only recorded event files of three stored runs; no simulation is started and no configured duration is used:
- gc_v3        outputs/plant_gc_20261118/gc_v3/attempt_1   (Gate C, 19 November; the run behind the S0-4 chart)
- S0-1N v5     outputs/s01n_20261201/acceptance_v5        (Q502 v9, robot_unloading_v3, outbound_receiving_v4 boundary
                                                           sink with a 60 s back-pressure hold; PASS 3 December)
- S0-2N v1     outputs/s02n_20261203/acceptance_v1        (as S0-1N v5 plus grip_hold_lock_v2, drop_recovery_v2 with one
                                                           deliberate forced release of A001, --arm-velocity-feedforward;
                                                           PASS on reader revision v2, 3 December)

Every run uses the same files and the same interval definitions as setup/cycle_chart_gc_v3.py (its functions are
imported unchanged), so gc_v3 is recomputed here and checked against the stored S0-4 chart
docs/evidence/s0-20261124/cycle_chart_gc_v3.json before anything is compared. Clock: seconds = tick / 600.

Robot-cell cycles (loading controller leaving IDLE for a body until its return to IDLE, which is the tick of the cell's
reported_order_receiving_complete for that body) are classified:
- nominal: no dock_full refusal and no drop inside the cycle; these alone give the service time;
- back_pressure: a dock_full reservation refusal falls inside the cycle (S0-1N, where collection was paused on purpose);
- drop: the loading controller entered DROPPED (S0-2N's declared forced release of A001);
- end_from_cell_order: the record ends before the return to IDLE (right-censored in the S0-4 reader); the end is taken
  from the body's reported_order_receiving_complete in cell_order_events.json. In every uncensored cycle of the three runs
  the two ticks are equal (checked below), so this end is measured, but it is listed separately.

Writes docs/evidence/g0-20261203/cycle_chart_carry_forward.json and prints the comparison table.

    .venv/Scripts/python.exe setup/cycle_chart_carry_forward.py
"""
import collections
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'setup'))
import cycle_chart_gc_v3 as s04  # noqa: E402  (the S0-4 reader; its functions are reused unchanged)

RUNS = {'gc_v3': ROOT / 'outputs/plant_gc_20261118/gc_v3/attempt_1',
        's01n_v5': ROOT / 'outputs/s01n_20261201/acceptance_v5',
        's02n_v1': ROOT / 'outputs/s02n_20261203/acceptance_v1'}
STORED = ROOT / 'docs/evidence/s0-20261124/cycle_chart_gc_v3.json'
OUT = ROOT / 'docs/evidence/g0-20261203/cycle_chart_carry_forward.json'
HZ = s04.HZ
FROZEN_DEMAND_PER_H = 18.5  # S0-4, frozen for S1 (docs/PLAN_NEXT_STEPS_20261109_EN.md)
S04_BOTTLENECK_S = 155.7
FILES = ('loading_controller_events.json', 'cell_order_events.json', 'filler_events.json', 'capper_controller_events.json',
         'physical_transfers.json', 'outbound_message_events.json', 'boundary_removals.json', 'manifest.json')
ROBOT_MOTIONS = ('PICK_HOVER', 'PICK_LOW', 'PICK_CONTACT', 'PICK_CLEAR', 'Q_HOVER', 'Q_LOW', 'Q_RETRACT', 'Q_SAFE')
SLOWER_TOLERANCE_S = 0.5  # a stage counts as slower only if its mean grew by more than this


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(run, name):
    p = RUNS[run] / name
    return json.loads(p.read_text()) if p.exists() else None


def st(values):
    out = s04.stats(values)
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in out.items()}


def dock_full_ticks(run):
    msgs = load(run, 'outbound_message_events.json') or []
    return [m['tick'] for m in msgs if m.get('reply', {}).get('accepted') is False and m['reply'].get('reason') == 'dock_full']


def robot_cycles(run):
    events = load(run, 'loading_controller_events.json')
    states = [e for e in events if 'to' in e]  # S0-2N also logs grip_loss_detected / dropped_body_reconciled rows
    other = [e for e in events if 'to' not in e]
    censored = []
    rows = s04.robot_cycles(states, censored)
    orders = load(run, 'cell_order_events.json')
    complete = {e['item_id']: e['tick'] / HZ for e in orders if e['event'] == 'reported_order_receiving_complete'}
    refusals = [t / HZ for t in dock_full_ticks(run)]
    end_equals_order = []
    for r in rows:
        inside = [e for e in states if r['start_s'] * HZ <= e['tick'] <= r['end_s'] * HZ and e['item_id'] == r['item']]
        r['states'] = [(e['to'], round(e['tick'] / HZ, 3)) for e in inside]
        dropped = any(e['to'] == 'DROPPED' for e in inside)
        bp = [t for t in refusals if r['start_s'] <= t <= r['end_s']]
        r['class'] = 'drop' if dropped else ('back_pressure' if bp else 'nominal')
        if bp:
            r['dock_full_refusals_in_cycle'] = len(bp)
        if r['item'] in complete:
            end_equals_order.append(abs(complete[r['item']] - r['end_s']) < 1e-9)
    for c in censored:
        end = complete.get(c['item'])
        if end is not None:
            inside = [e for e in states if e['tick'] >= c['start_s'] * HZ and e['item_id'] == c['item']]
            bp = [t for t in refusals if c['start_s'] <= t <= end]
            rows.append({'item': c['item'], 'start_s': c['start_s'], 'end_s': end, 'duration_s': end - c['start_s'],
                         'states': [(e['to'], round(e['tick'] / HZ, 3)) for e in inside],
                         'class': 'back_pressure' if bp else 'nominal', 'end_from_cell_order': True,
                         'loading_record_last_state': c['last_state'], 'loading_record_last_event_s': c['last_event_s']})
    for r in rows:
        wp = [t for s, t in r['states'] if s == 'WAIT_PROOF']
        r['load_leg_s'] = (wp[0] - r['start_s']) if wp else None  # leave IDLE -> body released on Q502, arm safe
        r['proof_and_unload_leg_s'] = (r['end_s'] - wp[0]) if wp else None  # Q502 proof + same-body unload + receipt
        r['lane'] = r['item'][0]
    per_state = collections.defaultdict(list)
    excluded = {r['item'] for r in rows if r['class'] != 'nominal'}  # per-state means over nominal cycles only
    for a, b in zip(states, states[1:]):
        if a['item_id'] and a['item_id'] not in excluded and a['to'] in ROBOT_MOTIONS:
            per_state[a['to']].append((b['tick'] - a['tick']) / HZ)
    return rows, censored, other, all(end_equals_order) and bool(end_equals_order), per_state


def drop_episode(run, cycles):
    """S0-2N: the declared forced release, from forced_release_events.json and the loading controller record."""
    fr = load(run, 'forced_release_events.json')
    drop = [r for r in cycles if r['class'] == 'drop']
    if not fr or not drop:
        return None
    r = drop[0]
    t = {s: tt for s, tt in r['states']}
    ev = {e['event']: e['tick'] / HZ for e in load(run, 'loading_controller_events.json') if 'event' in e}
    orders = {e['event']: e['tick'] / HZ for e in load(run, 'cell_order_events.json') if e['item_id'] == r['item']}
    start = next(e['tick'] / HZ for e in fr if e['event'] == 'forced_release_start')
    return {'item': r['item'], 'cycle_start_s': round(r['start_s'], 3), 'forced_release_start_s': round(start, 3),
            'grip_loss_detected_s': round(ev.get('grip_loss_detected'), 3), 'DROPPED_s': t.get('DROPPED'),
            'reconciled_into_DROP_TRAY_s': round(ev.get('dropped_body_reconciled'), 3), 'DROP_HOME_s': t.get('DROP_HOME'),
            'DROP_DONE_s': t.get('DROP_DONE'), 'order_closed_dropped_s': round(orders.get('order_closed_dropped'), 3),
            'cycle_duration_s': round(r['duration_s'], 3),
            'detection_latency_s': round(ev.get('grip_loss_detected') - start, 3),
            'detection_to_cell_free_s': round(t.get('DROP_DONE') - ev.get('grip_loss_detected'), 3),
            'note': 'One deliberate actuator-level release of A001 at Q_HOVER; the cell lost the body and freed itself 81.15 s after '
                    'the cycle began, so the next order started earlier than a nominal cycle would allow. Not a service time.'}


def unload_intervals(run):
    """same_body_unload_started -> reported_order_receiving_complete, per body (cell_order_events.json)."""
    starts, rows = {}, []
    for e in load(run, 'cell_order_events.json'):
        if e['event'] == 'same_body_unload_started':
            starts[e['item_id']] = e['tick'] / HZ
        elif e['event'] == 'reported_order_receiving_complete' and e['item_id'] in starts:
            rows.append({'item': e['item_id'], 'duration_s': e['tick'] / HZ - starts[e['item_id']]})
    return rows


def zone_dwell(run):
    occ = s04.zone_occupancy(load(run, 'physical_transfers.json'))
    out = collections.defaultdict(list)
    for item, z in occ.items():
        for name, w in z.items():
            if w.get('in_s') is not None and w.get('out_s') is not None and w['out_s'] >= w['in_s']:
                key = name + '_' + item[0] if name in ('Q502', 'ROBOT') else name
                out[key].append({'item': item, 'dwell_s': w['out_s'] - w['in_s'], 'in_s': w['in_s'], 'out_s': w['out_s']})
    # Loading hand-over PICK -> ROBOT -> Q502 (the S0-4 zone reader keeps only the last ROBOT stay, the unload one).
    load_handover = collections.defaultdict(list)
    tr = sorted(load(run, 'physical_transfers.json').values(), key=lambda r: r['departed_tick'])
    seen = {}
    for r in tr:
        if r['receiver'] == 'ROBOT' and r['sender'].startswith('PICK') and r.get('received_tick') is not None:
            seen[r['item_id']] = r['received_tick'] / HZ
        elif r['sender'] == 'ROBOT' and r['receiver'] == 'Q502' and r['item_id'] in seen:
            load_handover['ROBOT_load_' + r['item_id'][0]].append({'item': r['item_id'], 'dwell_s': r['departed_tick'] / HZ - seen.pop(r['item_id'])})
    return out, load_handover


def analyse(run):
    filler = {lane: s04.cycles(ev, 'CLAMP', 'DONE') for lane, ev in load(run, 'filler_events.json').items()}
    capper = {lane: s04.cycles(ev, 'CENTER', 'DONE', key='body_id') for lane, ev in load(run, 'capper_controller_events.json').items()}
    cyc, censored, other_events, end_check, per_state = robot_cycles(run)
    zones, handover = zone_dwell(run)
    unload = unload_intervals(run)
    # S0-4 definition: uncensored cycles only; cycles completed from cell_order_events are reported beside it.
    nominal = [r for r in cyc if r['class'] == 'nominal' and not r.get('end_from_cell_order')]
    completed = [r for r in cyc if r['class'] == 'nominal' and r.get('end_from_cell_order')]
    nominal_items = {r['item'] for r in cyc if r['class'] == 'nominal'}
    by_lane = {lane: [r['duration_s'] for r in nominal if r['lane'] == lane] for lane in 'AB'}
    lane_means = {lane: statistics.mean(v) for lane, v in by_lane.items() if v}
    balanced = statistics.mean(lane_means.values()) if len(lane_means) == 2 else None
    starts = sorted(r['start_s'] for r in cyc)
    gaps = [b['start_s'] - a['end_s'] for a, b in zip(sorted(cyc, key=lambda r: r['start_s']), sorted(cyc, key=lambda r: r['start_s'])[1:])]
    pick_wait = []
    occ = s04.zone_occupancy(load(run, 'physical_transfers.json'))
    for r in sorted(cyc, key=lambda r: r['start_s']):
        arr = occ[r['item']].get('PICK_' + r['item'][0], {}).get('in_s')
        pick_wait.append({'item': r['item'], 'body_waited_s': None if arr is None else round(r['start_s'] - arr, 3)})
    removals = load(run, 'boundary_removals.json') or {}
    res = {
        'filler': {lane: st([r['duration_s'] for r in v]) | {'samples_s': [round(r['duration_s'], 3) for r in v]} for lane, v in filler.items()},
        'capper': {lane: st([r['duration_s'] for r in v]) for lane, v in capper.items()},
        'zone_dwell': {k: st([x['dwell_s'] for x in zones.get(k, [])]) for k in
                       ('FILL_A', 'FILL_B', 'CAP_A', 'CAP_B', 'WEIGH_A', 'WEIGH_B', 'PICK_A', 'PICK_B', 'Q502_A', 'Q502_B', 'ROBOT_A', 'ROBOT_B')},
        'zone_dwell_nominal_cycle_bodies': {k: st([x['dwell_s'] for x in zones.get(k, []) if x['item'] in nominal_items])
                                            for k in ('Q502_A', 'Q502_B', 'ROBOT_A', 'ROBOT_B')},
        'robot_load_handover': {k: st([x['dwell_s'] for x in v]) for k, v in sorted(handover.items())},
        'robot_cycles': [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k != 'states'} for r in sorted(cyc, key=lambda r: r['start_s'])],
        'robot_cycle_end_equals_order_complete_in_every_uncensored_cycle': end_check,
        'robot_cell_nominal': st([r['duration_s'] for r in nominal]),
        'robot_cell_nominal_by_lane': {lane: st(v) for lane, v in by_lane.items()},
        'robot_cell_completed_from_cell_order': [{'item': r['item'], 'duration_s': round(r['duration_s'], 3)} for r in completed],
        'robot_cell_nominal_including_completed': st([r['duration_s'] for r in nominal + completed]),
        'robot_cell_lane_balanced_mean_s': round(balanced, 3) if balanced else None,
        'robot_load_leg_nominal': st([r['load_leg_s'] for r in nominal if r['load_leg_s'] is not None]),
        'robot_proof_and_unload_leg_nominal_by_lane': {lane: st([r['proof_and_unload_leg_s'] for r in nominal if r['lane'] == lane and r['proof_and_unload_leg_s'] is not None]) for lane in 'AB'},
        'robot_motion_state_mean_s': {k: round(statistics.mean(per_state[k]), 3) for k in ROBOT_MOTIONS if per_state.get(k)},
        'unload_same_body_to_receipt': st([r['duration_s'] for r in unload]),
        'unload_same_body_to_receipt_nominal_cycle_bodies': st([r['duration_s'] for r in unload if r['item'] in nominal_items]),
        'robot_idle_gaps_s': [round(g, 3) for g in gaps],
        'pick_wait': pick_wait,
        'non_state_loading_events': other_events,
        'dock_full_refusals': {'count': len(dock_full_ticks(run)),
                               'first_s': (min(dock_full_ticks(run)) / HZ) if dock_full_ticks(run) else None,
                               'last_s': (max(dock_full_ticks(run)) / HZ) if dock_full_ticks(run) else None},
        'boundary_removals': len(removals),
        'drop_episode': drop_episode(run, cyc),
    }
    res['robot_cell_capacity_per_h'] = {'as_sampled_mean': round(3600 / res['robot_cell_nominal']['mean_s'], 3),
                                        'lane_balanced': round(3600 / balanced, 3) if balanced else None}
    fills = [x for v in res['filler'].values() for x in v['samples_s']]
    res['filler_pair_capacity_per_h'] = {'at_mean': round(sum(3600 / v['mean_s'] for v in res['filler'].values()), 3),
                                         'at_slowest_sample': round(2 * 3600 / max(fills), 3)}
    res['capper_pair_capacity_per_h'] = round(sum(3600 / v['mean_s'] for v in res['capper'].values()), 3)
    if len(starts) > 1:
        res['robot_start_to_start_mean_s'] = round((starts[-1] - starts[0]) / (len(starts) - 1), 3)
    return res


def check_against_stored(gc):
    stored = json.loads(STORED.read_text())
    st_rob = stored['service_time']['robot_cell']
    ok = {
        'robot_cell_mean': abs(gc['robot_cell_nominal']['mean_s'] - st_rob['mean_s']) < 1e-3 and gc['robot_cell_nominal']['n'] == st_rob['n'],
        'filler_A_mean': abs(gc['filler']['A']['mean_s'] - stored['service_time']['filler_A']['mean_s']) < 1e-3,
        'filler_B_mean': abs(gc['filler']['B']['mean_s'] - stored['service_time']['filler_B']['mean_s']) < 1e-3,
        'capper_A_mean': abs(gc['capper']['A']['mean_s'] - stored['service_time']['capper_A']['mean_s']) < 1e-3,
        'capper_B_mean': abs(gc['capper']['B']['mean_s'] - stored['service_time']['capper_B']['mean_s']) < 1e-3,
        'Q502_dwell_mean': abs(statistics.mean([x['dwell_s'] for x in stored['zone_dwell']['Q502']])
                               - statistics.mean([gc['zone_dwell']['Q502_A']['mean_s']] * gc['zone_dwell']['Q502_A']['n']
                                                 + [gc['zone_dwell']['Q502_B']['mean_s']] * gc['zone_dwell']['Q502_B']['n'])) < 1e-2,
    }
    return {'stored_chart': str(STORED.relative_to(ROOT)).replace('\\', '/'), 'stored_sha256': sha(STORED), 'checks': ok, 'passed': all(ok.values())}


def compare(runs):
    """One row per stage. basis 'service': a station or robot interval, compared on its mean. basis 'dwell_incl_waiting':
    a zone dwell that also contains queueing (blocked by the next zone or waiting for the robot); its mean depends on how
    many bodies were queued, so the comparison and the 'slower' flag use the minimum (the least-blocked body)."""
    rows = []

    def row(stage, definition, getter, basis='service'):
        vals = {}
        for name, r in runs.items():
            try:
                v = getter(r)
                vals[name] = v if v and v.get('n') else None
            except (KeyError, TypeError):
                vals[name] = None
        key = 'mean_s' if basis == 'service' else 'min_s'
        base = vals['gc_v3'][key] if vals.get('gc_v3') else None
        entry = {'stage': stage, 'definition': definition, 'basis': basis, 'compared_on': key, **vals}
        for name in ('s01n_v5', 's02n_v1'):
            m = vals.get(name)
            if m and base is not None and m.get(key) is not None:
                entry[f'delta_{name}_s'] = round(m[key] - base, 3)
                entry[f'slower_{name}'] = m[key] - base > SLOWER_TOLERANCE_S
        rows.append(entry)

    row('Filler A', 'filler_events CLAMP -> DONE', lambda r: r['filler']['A'])
    row('Filler B', 'filler_events CLAMP -> DONE', lambda r: r['filler']['B'])
    row('Capper A', 'capper_controller_events CENTER -> DONE', lambda r: r['capper']['A'])
    row('Capper B', 'capper_controller_events CENTER -> DONE', lambda r: r['capper']['B'])
    for z, d in (('FILL_A', 'zone dwell FILL_A'), ('FILL_B', 'zone dwell FILL_B'), ('CAP_A', 'zone dwell CAP_A'), ('CAP_B', 'zone dwell CAP_B'),
                 ('WEIGH_A', 'zone dwell WEIGH_A (pre-robot check; blocked when ACC1 is occupied)'),
                 ('WEIGH_B', 'zone dwell WEIGH_B (pre-robot check; blocked when ACC1 is occupied)'),
                 ('PICK_A', 'zone dwell PICK_A (mostly waiting for the robot)'), ('PICK_B', 'zone dwell PICK_B (mostly waiting for the robot)')):
        row(z, d, lambda r, z=z: r['zone_dwell'][z], basis='dwell_incl_waiting')
    row('Q502 A (REJECT)', 'zone dwell Q502, lane A bodies of nominal cycles (weak closure -> REJECT incl. lid scrap recovery)',
        lambda r: r['zone_dwell_nominal_cycle_bodies']['Q502_A'])
    row('Q502 B (PASS)', 'zone dwell Q502, lane B bodies of nominal cycles (PASS -> GOOD)', lambda r: r['zone_dwell_nominal_cycle_bodies']['Q502_B'])
    row('ROBOT load hand-over A', 'transfer PICK_A -> ROBOT received to ROBOT -> Q502 departed', lambda r: r['robot_load_handover']['ROBOT_load_A'])
    row('ROBOT load hand-over B', 'transfer PICK_B -> ROBOT received to ROBOT -> Q502 departed', lambda r: r['robot_load_handover']['ROBOT_load_B'])
    row('ROBOT unload hand-over A', 'zone dwell ROBOT Q502 -> outbound (S0-4 definition), lane A bodies of nominal cycles',
        lambda r: r['zone_dwell_nominal_cycle_bodies']['ROBOT_A'])
    row('ROBOT unload hand-over B', 'zone dwell ROBOT Q502 -> outbound (S0-4 definition), lane B bodies of nominal cycles',
        lambda r: r['zone_dwell_nominal_cycle_bodies']['ROBOT_B'])
    row('Unload (cell order)', 'cell_order_events same_body_unload_started -> reported_order_receiving_complete, bodies of nominal cycles',
        lambda r: r['unload_same_body_to_receipt_nominal_cycle_bodies'])
    row('Robot load leg', 'loading controller leaves IDLE -> WAIT_PROOF, nominal cycles', lambda r: r['robot_load_leg_nominal'])
    row('Robot proof+unload leg A', 'WAIT_PROOF -> IDLE (Q502 proof, scrap recovery, same-body unload, receipt), lane A, nominal',
        lambda r: r['robot_proof_and_unload_leg_nominal_by_lane']['A'])
    row('Robot proof+unload leg B', 'WAIT_PROOF -> IDLE, lane B, nominal', lambda r: r['robot_proof_and_unload_leg_nominal_by_lane']['B'])
    row('Robot cell A', 'robot cycle IDLE -> IDLE, lane A bodies, nominal (S0-4 definition)', lambda r: r['robot_cell_nominal_by_lane']['A'])
    row('Robot cell B', 'robot cycle IDLE -> IDLE, lane B bodies, nominal (S0-4 definition)', lambda r: r['robot_cell_nominal_by_lane']['B'])
    row('Robot cell (as sampled)', 'robot cycle IDLE -> IDLE, all nominal cycles, lane mix as recorded (S0-4 definition)', lambda r: r['robot_cell_nominal'])
    return rows


def main():
    runs, sources = {}, {}
    for name, folder in RUNS.items():
        runs[name] = analyse(name)
        sources[name] = {'folder': str(folder.relative_to(ROOT)).replace('\\', '/'),
                         'sha256': {f: sha(folder / f) for f in FILES if (folder / f).exists()}}
    stored_check = check_against_stored(runs['gc_v3'])
    rows = compare(runs)
    s1, s2, gc = runs['s01n_v5'], runs['s02n_v1'], runs['gc_v3']
    s1_removals = s1['boundary_removals']
    s1_endpoint = json.loads((RUNS['s01n_v5'] / 'result.json').read_text()).get('final_sim_s') if (RUNS['s01n_v5'] / 'result.json').exists() else None
    worst_filler = min(s1['filler_pair_capacity_per_h']['at_slowest_sample'], s2['filler_pair_capacity_per_h']['at_slowest_sample'])
    verdict = {
        'robot_cell_still_bottleneck': all(r['robot_cell_capacity_per_h']['lane_balanced'] < min(r['filler_pair_capacity_per_h']['at_slowest_sample'], r['capper_pair_capacity_per_h'])
                                           for r in (s1, s2)),
        'S0_4_bottleneck_155_7_s': {
            'gc_v3_as_sampled_mean_s': gc['robot_cell_nominal']['mean_s'], 'gc_v3_lane_mix': '2 A + 1 B',
            'gc_v3_lane_balanced_mean_s': gc['robot_cell_lane_balanced_mean_s'],
            's01n_v5_lane_balanced_mean_s': s1['robot_cell_lane_balanced_mean_s'], 's02n_v1_lane_balanced_mean_s': s2['robot_cell_lane_balanced_mean_s'],
            'holds_as_upper_bound': s1['robot_cell_lane_balanced_mean_s'] <= S04_BOTTLENECK_S and s2['robot_cell_lane_balanced_mean_s'] <= S04_BOTTLENECK_S,
            'reading': (f"The robot cell is still the bottleneck. Its nominal cycle is shorter than in gc_v3 (lane-balanced "
                        f"{s1['robot_cell_lane_balanced_mean_s']:.1f} / {s2['robot_cell_lane_balanced_mean_s']:.1f} s against "
                        f"{gc['robot_cell_lane_balanced_mean_s']:.1f} s; per lane A {s1['robot_cell_nominal_by_lane']['A']['mean_s']:.2f} / B "
                        f"{s1['robot_cell_nominal_by_lane']['B']['mean_s']:.2f} s against {gc['robot_cell_nominal_by_lane']['A']['mean_s']:.2f} / "
                        f"{gc['robot_cell_nominal_by_lane']['B']['mean_s']:.2f} s), so 155.7 s is now a conservative figure, not a current "
                        "measurement. Part of the 155.7 s (about 1.7 s) is lane mix: gc_v3 had 2 A cycles and 1 B cycle.")},
        'frozen_demand_18_5_per_h': {
            'demand_interval_s': round(3600 / FROZEN_DEMAND_PER_H, 3),
            'capacity_lane_balanced_per_h': {'gc_v3': gc['robot_cell_capacity_per_h']['lane_balanced'],
                                             's01n_v5': s1['robot_cell_capacity_per_h']['lane_balanced'],
                                             's02n_v1': s2['robot_cell_capacity_per_h']['lane_balanced']},
            'utilisation_at_demand': {k: round(FROZEN_DEMAND_PER_H / v, 3) for k, v in
                                      (('gc_v3', gc['robot_cell_capacity_per_h']['lane_balanced']), ('s01n_v5', s1['robot_cell_capacity_per_h']['lane_balanced']),
                                       ('s02n_v1', s2['robot_cell_capacity_per_h']['lane_balanced']))},
            'holds': s1['robot_cell_capacity_per_h']['lane_balanced'] > FROZEN_DEMAND_PER_H and s2['robot_cell_capacity_per_h']['lane_balanced'] > FROZEN_DEMAND_PER_H,
            'not_recomputed': 'The frozen demand is kept as declared (0.8 x 23.1); recomputing it from the shorter cycle would give '
                              f"{round(0.8 * s1['robot_cell_capacity_per_h']['lane_balanced'], 2)} per hour and is not proposed here."},
        'slower_stages': [r['stage'] for r in rows if r.get('slower_s01n_v5') or r.get('slower_s02n_v1')],
        'filler_slowdown': {
            'gc_v3_fill_cycle_s': [gc['filler'][l]['samples_s'] for l in 'AB'],
            's01n_v5_fill_cycle_s': [s1['filler'][l]['samples_s'] for l in 'AB'],
            's02n_v1_fill_cycle_s': [s2['filler'][l]['samples_s'] for l in 'AB'],
            'measured': 'Fill cycles grow body by body from 52.2 to 87.7 s in both S0-1N v5 and S0-2N v1 (identical sequences), '
                        'against a nearly flat 39.9-41.9 s in gc_v3. The growth is in the FILL state itself.',
            'inferred_cause': 'gc_v3 fed the fillers from the actual PLC-controlled wet production plant (manifest actual_PLC_wet_control '
                              'true); S0-1N v5 and S0-2N v1 use the held-input FMI wet source (actual_PLC_wet_control false), whose '
                              'delivery slows as it drains. Not verified against the wet transaction stream here.',
            'capacity_effect': f'Even at the slowest recorded fill the filler pair gives {worst_filler} packages per hour, far above the robot cell; '
                               'the trend must not be extrapolated past the 7 recorded fills per lane.'},
        'robot_motion_states': {
            'measured': 'Each of the 8 timed arm motions of the load leg takes 0.25 s less than in gc_v3 '
                        '(e.g. PICK_HOVER 5.55 -> 5.30 s, PICK_LOW 6.55 -> 6.30 s), the same in S0-1N v5 (no feedforward) and S0-2N v1 '
                        '(with --arm-velocity-feedforward). The feedforward therefore did not change measured cycle times.',
            'not_determined': 'Why gc_v3 motions ended 0.25 s later is not determined from the event files.'},
    }
    throughput = {
        's01n_v5': {'reported_bodies_per_h': 19.7, 'recomputed_bodies_per_h': round(3600 * s1_removals / s1_endpoint, 3) if s1_endpoint else None,
                    'boundary_removals': s1_removals,
                    'endpoint_sim_s': s1_endpoint,
                    'note': 'Whole-run figure from the S0-1N note (12 bodies in 2196.2 s, including the cold start of about 175 s before '
                            'the first pick, the deliberately paused collection and the 60 s back-pressure hold). It is not a service rate.'},
        'robot_start_to_start_mean_s': {k: runs[k].get('robot_start_to_start_mean_s') for k in runs},
    }
    out = {
        'generated_by': 'setup/cycle_chart_carry_forward.py', 'clock': 'seconds = tick / 600 (dry cell clock)',
        'sources': sources, 'reader_reused': 'setup/cycle_chart_gc_v3.py (functions zone_occupancy, cycles, robot_cycles, stats)',
        'gc_v3_recomputed_matches_stored_S0_4_chart': stored_check,
        'definitions': {'service time': 'mean over nominal robot cycles only (no dock_full refusal, no drop inside the cycle)',
                        'lane-balanced mean': 'mean of the lane A and lane B nominal means; the cell alternates lanes, so this is the '
                                              'cycle at equal demand on both lines. gc_v3 sampled 2 A + 1 B, which biases its 155.7 s upward.',
                        'slower': f'mean grew by more than {SLOWER_TOLERANCE_S} s against gc_v3'},
        'comparison': rows, 'verdict': verdict, 'throughput': throughput, 'runs': runs,
        'measured_vs_inferred': {
            'measured': ['every interval and dwell in comparison and runs (event ticks / 600)', 'cycle classification (dock_full replies, DROPPED state)',
                         'equality of IDLE return and reported_order_receiving_complete ticks in every uncensored cycle'],
            'inferred': ['capacity = 3600 / mean nominal service time (one server; ignores starvation and blocking)',
                         'lane-balanced mean as the equal-demand cycle', 'the cause of the filler slowdown (wet source mode)'],
            'not_compared': ['wet-line phases (gc_v3 only ran the coupled wet production plant)', 'any sustained-campaign rate (S1)']},
        'scope': 'Three stored runs; S0-1N v5: 11 nominal-or-classified robot cycles, S0-2N v1: 5 (one deliberate drop). '
                 'Service means are over these samples only. Not a sustained-capacity qualification.',
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + '\n')
    print('gc_v3 recomputed == stored S0-4 chart:', stored_check['passed'], stored_check['checks'])
    print(f"{'stage':28s} {'gc_v3':>16s} {'S0-1N v5':>16s} {'S0-2N v1':>16s}  d1     d2")
    for r in rows:
        f = lambda v: '-' if not v else f"{v['mean_s']:.2f} (n={v['n']})"
        print(f"{r['stage']:28s} {f(r['gc_v3']):>16s} {f(r['s01n_v5']):>16s} {f(r['s02n_v1']):>16s}  {r.get('delta_s01n_v5_s', '-')!s:6s} {r.get('delta_s02n_v1_s', '-')!s:6s}")
    for k in runs:
        print(k, 'cycles', [(c['item'], c['class'], round(c['duration_s'], 2)) for c in runs[k]['robot_cycles']])
        print(k, 'capacity', runs[k]['robot_cell_capacity_per_h'], 'balanced', runs[k]['robot_cell_lane_balanced_mean_s'],
              'filler pair', runs[k]['filler_pair_capacity_per_h'], 'pick waits', [(p['item'], p['body_waited_s']) for p in runs[k]['pick_wait']])
    print(json.dumps(verdict, indent=1))


if __name__ == '__main__':
    main()

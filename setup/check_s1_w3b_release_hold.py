"""W3b acceptance item 3: PLC/twin parity of the release hold (docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md).

Open loop, wet channel only, on the gate-C plant program generated with the release hold (the declared variant manifest:
the recorded gate-C manifest with S1 v2's native_line wet keys). Run inside the CPS WSL distro with the OPC UA client
interpreter (as setup/check_plant_c2_replay.py). The recorded RQ-HFIX DC1 v1 rows (the S1 programmes R1,CIP,R2 at 2 s and
R2,CIP,R1 at 60 s) drive the PLC and the twin tick by tick up to --end-s: RecipePLC with the release hold, the gate-C
grant twin (no dry transaction, so no request: every grant block stays idle) and release_hold.update before each recipe
scan, all on the PLC's 2^-40 quantized row.

Compared every tick: every command except the mapped heads (unmapped heads must be 0), the mapped heads against the grant
twin, every line status word (phase, step, released, accepted, rinse, discharge, stalls, downstream hold, transitions,
charges), the planned numbers (share, heel D, batch B, stock target, hold time; one 2^-39 step) and the appended
release-hold words (heel within one 2^-40 step).

Variants:
- hold: each line's receiver reading is replaced by a synthetic trace that stays at 8 kg from before its second batch's
  cool end, then drains linearly to 1.5 kg (line 1: 8 kg from 5,600 s, drain 5,900-6,000 s; line 2: 8 kg from 5,700 s,
  drain 6,000-6,100 s; 1.5 kg after). Required: 0 differences; per line a positive number of held ticks with
  reactor -> buffer closed on every held tick, its cool -> release on a tick whose hold word is 0 and after the drain,
  one held episode, the release heel equal to buffer + receiver on that tick; first charge planned with the measured
  heel, second with 1.75 kg.
- recorded: the rows unchanged. Required: 0 differences (the episodes are reported).
Revision R2 (W3b report, declared after hold v1): v1's check "second release after the drain" compared the release with
the end of the drain ramp, but the declared hold releases as soon as the receiver reading is below 0.74775 + 1.0 + 0.25
kg, which the ramp crosses before its end. --reread SUMMARY re-evaluates a stored hold run without the runtime: the
second release must fall on the first tick whose quantized trace reading is below that threshold (the hold is computed
before the recipe scan on the same row). The other checks are carried over unchanged; summary_r2.json is written beside.
The head-busy clause of the hold (grant state 2 or 4) is not exercised open loop (no requests); it is covered by the unit
tests and the wet-only run. --write-manifest writes the variant manifest (no runtime; Windows or WSL).
"""
from __future__ import annotations

import argparse
import copy
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import release_hold as rh  # noqa: E402

SCALE = 2 ** 40
HOLD_TRACE = {1: (5600., 5900., 6000.), 2: (5700., 6000., 6100.)}  # hold from, drain from, drained at (s)
HIGH_KG, LOW_KG = 8.0, 1.5


def write_manifest(base, plan, out):
    m = json.loads(Path(base).read_text())
    v2 = json.loads(Path(plan).read_text())
    nl = copy.deepcopy(m['plan']['native_line'])
    for k in ('lines', 'lane_heads', 'join_rule', 'release_hold'):
        nl[k] = v2['native_line'][k]
    m['plan']['native_line'] = nl
    m['w3b_variant'] = {'base_manifest': str(base), 'plan': str(plan), 'changed': 'plan.native_line lines, lane_heads, join_rule, release_hold'}
    rh.check_native_line(nl)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(m, indent=1))
    print(json.dumps({'manifest': str(out), 'order_count': m['order_count'], 'native_line_keys': sorted(nl)}))


def receiver_override(i, t):
    a, b, c = HOLD_TRACE[i]
    if t < a:
        return None
    if t < b:
        return HIGH_KG
    if t < c:
        return HIGH_KG - (HIGH_KG - LOW_KG) * (t - b) / (c - b)
    return LOW_KG


def first_drained_tick(i):
    """First tick of the hold trace whose quantized reading is below the declared drained-receiver threshold."""
    from sim.materialflow import wet_plc
    a, b, c = HOLD_TRACE[i]
    for k in range(round(b / .1), round(c / .1) + 1):
        v = receiver_override(i, k * .1)
        if wet_plc.dequantize(wet_plc.quantize(v)) < 0.74775 + 1.0 + 0.25:
            return round(k * .1, 1)
    return None


def reread(path):
    """Revision R2: re-evaluate a stored hold run with the corrected release criterion (no runtime)."""
    s = json.loads(path.read_text())
    if s.get('variant') != 'hold':
        raise SystemExit('R2 re-read applies to the hold variant only')
    checks = {k: v for k, v in s['checks'].items() if not k.endswith('_second_release_after_drain')}
    expected = {}
    for i in (1, 2):
        second = [r for r in s['lines'][str(i)]['releases'] if r['step'] == 2]
        expected[i] = first_drained_tick(i)
        checks[f'line{i}_second_release_on_first_drained_tick'] = len(second) == 1 and second[0]['time_s'] == expected[i]
    out = {'revision': 'R2', 'source_summary': str(path), 'source_chain_sha256': s.get('chain_sha256'),
           'source_passed': s.get('passed'), 'source_checks': s['checks'], 'expected_second_release_s': expected,
           'checks': checks, 'passed': all(checks.values()) and s.get('runtime_exit') == 0}
    (path.parent / 'summary_r2.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=1))
    raise SystemExit(0 if out['passed'] else 1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--write-manifest', type=Path)
    p.add_argument('--base-manifest', type=Path)
    p.add_argument('--plan', type=Path, default=Path('configs/design/robot_packaging_native_line_hfix_s1_v2.json'))
    p.add_argument('--rows', type=Path, default=Path('outputs/rq_hfix_20261130/dc1_v1/line_res.csv'))
    p.add_argument('--build', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--variant', choices=('hold', 'recorded'))
    p.add_argument('--end-s', type=float, default=6300.)
    p.add_argument('--reread', type=Path, help='stored hold-variant summary.json to re-evaluate (revision R2)')
    a = p.parse_args()
    if a.write_manifest:
        return write_manifest(a.base_manifest, a.plan, a.write_manifest)
    if a.reread:
        return reread(a.reread)

    from sim.materialflow import wet_plc
    from sim.materialflow.dose_grant import DoseTwin
    from sim.materialflow.dry_plc import PlantPLCRuntime
    from sim.materialflow.line_channels import thermal_line_spec
    from sim.materialflow.recipe_plc import RecipePLC

    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    plan = json.loads(a.plan.read_text())
    nl = plan['native_line']
    key = rh.check_native_line(nl)
    lines = [(x['program'], x['start_s']) for x in nl['lines']]
    heads = rh.lane_heads(nl)
    head_cmds = {L: f'line{n}_fill_{H.lower()}' for L, (n, H) in heads.items()}
    spec, hw = thermal_line_spec(2, cip=True, filling=True, steady_local=nl['steady_local'])
    public = list(dict.fromkeys(hw['public_controller_channels'] + ['hot.reservoirTemperature', 'cold.reservoirTemperature']))
    cfg = wet_plc.config({'n_lines': 2, 'lines': nl['lines'], 'purge': False})
    recipe = RecipePLC(lines, release_hold=key)
    dose = DoseTwin(heads)
    payload = {k: 0. for k in spec['payload']}
    all_heads = [f'line{n}_fill_{h}' for n in (1, 2) for h in 'ab']
    reader = csv.reader(a.rows.open())
    header = next(reader)
    index = {k: header.index(k) for k in public}
    next(reader)  # tick 0 (t = 0): no transaction, as in the worker
    end_tick = round(a.end_s / .1)
    runtime = PlantPLCRuntime(a.build, out / 'runtime')
    receipt = runtime.start()
    result = {'variant': a.variant, 'rows': str(a.rows), 'end_s': a.end_s, 'plan': str(a.plan), 'release_hold': key,
              'program_sha256': json.loads((ROOT / 'plc/plant_gc/plan_constants.json').read_text())['program_sha256'],
              'plan_constants_source_manifest': json.loads((ROOT / 'plc/plant_gc/plan_constants.json').read_text())['source_manifest'],
              'hold_trace': HOLD_TRACE if a.variant == 'hold' else None, 'build_receipt': receipt}
    st = {'ticks': 0, 'protocol_errors': 0, 'command_diff_ticks': 0, 'status_diff_ticks': 0, 'number_diff_ticks': 0,
          'release_hold_diff_ticks': 0, 'dose_diff_ticks': 0}
    per = {i: {'held_ticks': 0, 'held_to_buffer_open': 0, 'first_held_s': None, 'last_held_s': None, 'releases': [], 'charges': [],
               'episodes': 0, 'hold_word_ticks': 0} for i in (1, 2)}
    first = []
    chain = hashlib.sha256()
    seen_logs = {}
    wet = None
    trace = gzip.open(out / 'trace.jsonl.gz', 'wt')
    try:
        wet = wet_plc.WetPLCClient(port=15206, release_hold=True)
        for tick in range(1, end_tick + 1):
            raw = next(reader)
            t = tick * .1
            seen = {k: float(raw[index[k]]) for k in public}
            if abs(float(raw[0]) - t) > 1e-6:
                raise ValueError(f'row time {raw[0]} does not match tick {tick}')
            if a.variant == 'hold':
                for i in (1, 2):
                    v = receiver_override(i, t)
                    if v is not None:
                        seen[f'line[{i}].measuredReceiverMass'] = v
            qw, ql, _ = wet.exchange(tick, cfg, seen)
            cmd, status, numbers = wet_plc.decode(qw, ql, 2)
            st['ticks'] += 1
            bad = status['configured'] != 1 or status['safe_latched'] or status['fault'] or ql[0] != tick
            st['protocol_errors'] += bool(bad)
            q = {k: wet_plc.dequantize(wet_plc.quantize(v)) for k, v in seen.items()}
            rh.update(recipe, dose, heads, q)
            scanned = recipe.scan(t, q, payload)
            twin = dict(payload if scanned is None else scanned)
            dose.scan(tick, recipe, q, {L: 0. for L in heads})
            plc = {k: cmd[k] / 1000 for k in payload}
            cdiff = {k: (plc[k], twin[k]) for k in twin if k not in all_heads and plc[k] != twin[k]}
            cdiff.update({k: (plc[k], 0.) for k in all_heads if k not in head_cmds.values() and plc[k] != 0.})
            ddiff = dose.compare(cmd, status, numbers)
            _, timg = wet_plc.twin_image(recipe, [], twin, False, seen_logs)
            sdiff = {i: (status['lines'][i], timg['lines'][i]) for i in (1, 2) if status['lines'][i] != timg['lines'][i]}
            ndiff = {}
            for L in recipe.lines:
                i = L.line
                plans = [e for e in L.log if e.get('event') == 'charge_plan']
                last = plans[-1] if plans else {'planned_batch_share': 0., 'downstream_heel_kg': 0., 'delivered_batch_kg': 0.}
                want = {'planned_share': last['planned_batch_share'], 'heel_d': last['downstream_heel_kg'], 'batch_b': last['delivered_batch_kg'],
                        'stock_target': L.stock_target, 'hold_s': L.hold_s}
                for k, w in want.items():
                    if abs(numbers[i][k] - w) > 2. ** -39:
                        ndiff[f'{i}.{k}'] = (numbers[i][k], w)
            rq = rh.decode(qw, ql)
            rdiff = rh.compare(rq, rh.image(recipe))
            st['command_diff_ticks'] += bool(cdiff)
            st['status_diff_ticks'] += bool(sdiff)
            st['number_diff_ticks'] += bool(ndiff)
            st['release_hold_diff_ticks'] += bool(rdiff)
            st['dose_diff_ticks'] += bool(ddiff)
            if (cdiff or sdiff or ndiff or rdiff or ddiff or bad) and len(first) < 20:
                first.append({'tick': tick, 'commands': cdiff, 'status': sdiff, 'numbers': ndiff, 'release_hold': rdiff, 'dose': ddiff,
                              'protocol_error': bool(bad)})
            for i in (1, 2):
                s, P = status['lines'][i], per[i]
                P['hold_word_ticks'] += rq['hold'][i - 1]
                if rq['held'][i - 1]:
                    P['held_ticks'] += 1
                    P['held_to_buffer_open'] += cmd[f'line{i}_to_buffer'] != 0
                    P['first_held_s'] = P['first_held_s'] if P['first_held_s'] is not None else round(t, 1)
                    P['last_held_s'] = round(t, 1)
                for to, step in s['transitions']:
                    if to == 8:
                        P['releases'].append({'time_s': round(t, 1), 'step': step, 'hold_word': rq['hold'][i - 1],
                                              'heel_kg': rq['heel_q'][i - 1] / SCALE,
                                              'buffer_plus_receiver_kg': q[f'line[{i}].measuredBufferMass'] + q[f'line[{i}].measuredReceiverMass'],
                                              'receiver_kg': q[f'line[{i}].measuredReceiverMass']})
                    if to == 1:
                        P['charges'].append({'time_s': round(t, 1), 'step': step, 'heel_d': numbers[i]['heel_d'],
                                             'measured_kg': q[f'line[{i}].measuredBufferMass'] + q[f'line[{i}].measuredReceiverMass'],
                                             'planned_share': numbers[i]['planned_share']})
                P['episodes'] = rq['episodes'][i - 1]
            line = json.dumps({'tick': tick, 'qw': qw, 'ql': ql, 'diff': bool(cdiff or sdiff or ndiff or rdiff or ddiff)}, separators=(',', ':'))
            chain.update(line.encode())
            trace.write(line + '\n')
            payload = dict(plc)
            if bad:
                break
        diffs = sum(st[k] for k in ('protocol_errors', 'command_diff_ticks', 'status_diff_ticks', 'number_diff_ticks',
                                    'release_hold_diff_ticks', 'dose_diff_ticks'))
        checks = {'zero_differences': diffs == 0, 'all_ticks': st['ticks'] == end_tick}
        if a.variant == 'hold':
            for i in (1, 2):
                P = per[i]
                rel = P['releases']
                drained = HOLD_TRACE[i][2]
                second = [r for r in rel if r['step'] == 2]
                checks[f'line{i}_held'] = P['held_ticks'] > 0 and P['held_to_buffer_open'] == 0
                checks[f'line{i}_released_unheld'] = all(r['hold_word'] == 0 for r in rel)
                checks[f'line{i}_second_release_after_drain'] = len(second) == 1 and second[0]['time_s'] >= drained
                checks[f'line{i}_one_episode'] = P['episodes'] == 1
                checks[f'line{i}_heel_recorded'] = all(abs(r['heel_kg'] - r['buffer_plus_receiver_kg']) <= 2. ** -39 for r in rel)
        for i in (1, 2):
            ch = per[i]['charges']
            checks[f'line{i}_charge_heels'] = (len(ch) == 2 and abs(ch[0]['heel_d'] - ch[0]['measured_kg']) <= 2. ** -39
                                               and ch[1]['heel_d'] == rh.PLANNING_HEEL_KG)
        result.update(stats=st, lines=per, checks=checks, first_differences=first, chain_sha256=chain.hexdigest(),
                      passed=all(checks.values()))
    finally:
        trace.close()
        if wet:
            try:
                wet.close()
            except OSError:
                pass
        result['runtime_exit'] = runtime.stop()
        (out / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k != 'build_receipt'}, indent=1, default=str)[:4000])
    raise SystemExit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()

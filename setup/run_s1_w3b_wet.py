"""Goal 2 M1 W3b acceptance item 6 (Tier B, report only): a short wet-only native run of the per-batch join.

docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md, "Acceptance", item 6. The dual H-fix build v2
(outputs/rq_hfix_20261204/dual_build_v2, plan robot_packaging_native_line_hfix_s1_v2) runs under the coupled worker's
sequencer (sim.materialflow.native_line_worker.NativeLine) with join_rule first_batch, the declared release hold and the
Python grant twin (python_grant: no wet PLC, no robot cell, no Isaac). A synthetic draining receiver stands in for the dry
cell on each lane (A on line 1 head A, B on line 2 head B): its first request is a hose purge of PURGE_KG (0.25 kg, the
dry cell's own first-package practice, sim.materialflow.fill_sequencer), every later one a package; it requests a dose
until the purge or 0.99 kg have been transferred since the request, drops the request, waits for the grant to settle,
indexes for 3 s and then waits a pacing gap. The gap is slow (--slow-gap-s) until the lane's line has been held at
cool -> release for --hold-dwell-s, then fast (--fast-gap-s), so each line's second batch is first held and then
released after the drain.

Stops after --packages-after packages per lane from each line's second batch, at --end-s native seconds, or at
--wall-limit-s wall seconds. Reports the join, the hold episodes and release heels, each package's true product share
(transferred tracer / transferred mass / 2e-6) labelled by the line's release count when the grant opened the head, and
the receiver share once the second batch's discharge has closed, against the recipe share and the heel-compensated prediction
(release_hold.changeover_share). The purge is reported and excluded from the share checks (revision R1 of the W3b
report, declared after the development trial in which each lane's first, unpurged package carried the hose's initial
contents). Nothing here qualifies the coupled testbed; it is Tier B evidence for the hold path.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time

from sim.materialflow import release_hold as rh
from sim.materialflow.fill_sequencer import PURGE_KG
from sim.materialflow.recipe_plc import RECIPES

STOCK_FRACTION = 2e-6
SHARE_TOLERANCE = .03
PACKAGE_KG = .99


def plan_cfg(plan, output):
    nl = plan['native_line']
    return {'build': str(Path(nl['build']).resolve()), 'input_bridge': str(Path(nl['input_bridge']).resolve()),
            'lines': nl['lines'], 'lane_heads': nl['lane_heads'], 'join_rule': nl['join_rule'],
            'release_hold': nl['release_hold'], 'join_receiver_kg': nl['join_receiver_kg'],
            'maximum_join_s': nl['maximum_join_s'], 'steady_local': nl['steady_local'],
            'step_wall_timeout_s': nl['step_wall_timeout_s'], 'python_grant': True, 'output': str(output)}


class Consumer:
    """One lane's synthetic draining receiver."""

    def __init__(self, lane, line_no, args):
        self.lane, self.line_no, self.args = lane, line_no, args
        self.state = 'gap'
        self.next_t = 0.
        self.packages = []
        self.request = 0.
        self.start = None
        self.fast = False

    def tick(self, t, snap, worker):
        L = worker.plc.lines[self.line_no - 1]
        grant = worker.dose.lanes[self.lane].state
        held_for = 0. if L.held_since is None else t - L.held_since
        if not self.fast and held_for >= self.args.hold_dwell_s:
            self.fast = True
        lane = snap[self.lane]
        if self.state == 'gap' and t >= self.next_t:
            self.state = 'request'
            self.start = {'t': t, 'mass': lane['outletMass'], 'tracer': lane['outletTracer'], 'released': None}
        if self.state == 'request' and self.start['released'] is None and grant == 2:
            self.start['released'] = L.released  # the batch is labelled when the grant opens the head
        if self.state == 'request' and lane['outletMass'] - self.start['mass'] >= (PACKAGE_KG if self.packages else PURGE_KG):
            self.state = 'tail'
        if self.state == 'tail' and grant == 1:
            dm = lane['outletMass'] - self.start['mass']
            dt = lane['outletTracer'] - self.start['tracer']
            self.packages.append({'lane': self.lane, 'line': self.line_no, 'kind': 'package' if self.packages else 'purge',
                                  'request_s': round(self.start['t'], 1),
                                  'done_s': round(t, 1), 'released_at_grant': self.start['released'],
                                  'true_kg': dm, 'stock_share': dt / dm / STOCK_FRACTION if dm > 0 else None})
            gap = self.args.fast_gap_s if self.fast else self.args.slow_gap_s
            self.state = 'gap'
            self.next_t = t + 3. + gap
        self.request = 1. if self.state == 'request' else 0.
        return self.request


def held_tracker(worker, t):
    for L in worker.plc.lines:
        if L.held_now and L.held_since is None:
            L.held_since = t
        if not L.held_now:
            L.held_since = None


async def run(args):
    from sim.materialflow.native_line_worker import NativeLine
    plan = json.loads(Path(args.plan).read_text(encoding='utf-8'))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    cfg = plan_cfg(plan, out / 'native_line')
    wall0 = time.monotonic()
    line = NativeLine()
    summary = {'stage': 'W3b acceptance item 6 (Tier B): wet-only native run of the per-batch join',
               'plan': plan['id'], 'build': plan['native_line']['build'], 'python_grant': True,
               'consumer': {'package_kg': PACKAGE_KG, 'purge_kg': PURGE_KG, 'index_s': 3., 'slow_gap_s': args.slow_gap_s,
                            'fast_gap_s': args.fast_gap_s, 'hold_dwell_s': args.hold_dwell_s},
               'limits': {'packages_after': args.packages_after, 'end_s': args.end_s, 'wall_limit_s': args.wall_limit_s},
               'whole_testbed_qualified': False}
    stop = None
    receiver_after = {}
    hold_to_buffer_open = {1: 0, 2: 0}
    held_ticks = {1: 0, 2: 0}
    try:
        snap = await asyncio.wait_for(line.open(cfg), timeout=args.wall_limit_s)
        for L in line.plc.lines:
            L.held_since = None
        join = json.loads((out / 'native_line' / 'join.json').read_text())
        summary['join'] = {'native_time_s': join['join_native_time_s'], 'tick': join['join_tick'],
                           'released': join.get('released'), 'lines': join.get('lines'),
                           'wall_s': round(time.monotonic() - wall0, 1)}
        lanes = {L: Consumer(L, n, args) for L, (n, _) in line.lane_heads.items()}
        while True:
            t = line.row['time']
            held_tracker(line, t)
            for i in (1, 2):
                if line.plc.lines[i - 1].held_now:
                    held_ticks[i] += 1
                    hold_to_buffer_open[i] += line.payload.get(f'line{i}_to_buffer', 0.) != 0
            cmds = {L: c.tick(t, snap, line) for L, c in lanes.items()}
            after = {L: sum(p['kind'] == 'package' and p['released_at_grant'] >= 2 for p in c.packages) for L, c in lanes.items()}
            if all(v >= args.packages_after for v in after.values()):
                stop = 'packages'
            elif t >= args.end_s:
                stop = 'end_s'
            elif time.monotonic() - wall0 >= args.wall_limit_s:
                stop = 'wall_limit'
            if stop:
                break
            snap = await line.step(cmds)
            for i in (1, 2):
                L = line.plc.lines[i - 1]
                if i not in receiver_after and L.released >= 2 and not line.plc.discharge[i]['open'] and L.phase != 'release':
                    r = line.row
                    receiver_after[i] = {'time_s': round(r['time'], 1), 'receiver_kg': r[f'line[{i}].receiver.mass'],
                                         'share': r[f'line[{i}].receiver.tracerMass'] / r[f'line[{i}].receiver.mass'] / STOCK_FRACTION}
        summary['packages'] = [p for c in lanes.values() for p in c.packages]
    except Exception as exc:  # preserved as the run's verdict, never retried here
        summary['error'] = f'{type(exc).__name__}: {exc}'
        stop = stop or 'error'
    finally:
        summary['stop'] = stop
        summary['wall_s'] = round(time.monotonic() - wall0, 1)
        summary['final_native_s'] = getattr(line, 'row', {}).get('time')
        try:
            await line.close()
        except Exception as exc:
            summary['close_error'] = f'{type(exc).__name__}: {exc}'
    result_path = out / 'native_line' / 'result.json'
    result = json.loads(result_path.read_text()) if result_path.exists() else {}
    summary['native_process_exit_code'] = result.get('native_process_exit_code')
    rhres = result.get('release_hold') or {}
    lines_out = []
    for i, prog in enumerate((x['program'] for x in cfg['lines']), start=1):
        recs = [r for r in prog.split(',') if r in RECIPES]
        info = next((x for x in rhres.get('lines', []) if x['line'] == i), {})
        ev = info.get('events', [])
        first, second = RECIPES[recs[0]]['stock_share'], RECIPES[recs[1]]['stock_share']
        heel = info.get('last_release_heel_kg')
        predicted = rh.changeover_share(second, first, RECIPES[recs[1]]['batch_kg'], rh.PLANNING_HEEL_KG, heel) if heel else None
        pk = [p for p in summary.get('packages', []) if p['line'] == i and p['kind'] == 'package']
        rec = {'line': i, 'program': prog, 'released': info.get('released'), 'held_episodes': info.get('held_episodes'),
               'held_ticks': held_ticks[i], 'held_ticks_with_to_buffer_open': hold_to_buffer_open[i],
               'release_heel_kg': heel, 'events': ev, 'recipe_share': [first, second],
               'receiver_after_second_release': receiver_after.get(i), 'predicted_receiver_share': predicted,
               'packages_first_batch': sum(p['released_at_grant'] == 1 for p in pk),
               'packages_second_batch': sum(p['released_at_grant'] >= 2 for p in pk)}
        firsts = [p['stock_share'] for p in pk if p['released_at_grant'] == 1 and p['stock_share'] is not None]
        seconds = [p['stock_share'] for p in pk if p['released_at_grant'] >= 2 and p['stock_share'] is not None]
        rec['first_batch_share_range'] = [min(firsts), max(firsts)] if firsts else None
        rec['second_batch_share_range'] = [min(seconds), max(seconds)] if seconds else None
        rec['checks'] = {
            'held_once': info.get('held_episodes') == 1,
            'held_with_to_buffer_closed': held_ticks[i] > 0 and hold_to_buffer_open[i] == 0,
            'second_released': (info.get('released') or 0) >= 2,
            'first_batch_packages_within_tolerance': bool(firsts) and all(abs(s - first) <= SHARE_TOLERANCE for s in firsts),
            'second_batch_packages_within_tolerance': bool(seconds) and all(abs(s - second) <= SHARE_TOLERANCE for s in seconds),
            'receiver_share_matches_prediction': bool(receiver_after.get(i)) and predicted is not None
                and abs(receiver_after[i]['share'] - predicted) <= SHARE_TOLERANCE}
        lines_out.append(rec)
    summary['lines'] = lines_out
    summary['passed'] = (stop == 'packages' and 'error' not in summary and summary['native_process_exit_code'] == 0
                         and all(all(x['checks'].values()) for x in lines_out))
    text = json.dumps(summary, indent=2, allow_nan=False, default=str) + '\n'
    summary['summary_sha256'] = hashlib.sha256(text.encode()).hexdigest()
    (out / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False, default=str) + '\n')
    print(json.dumps({k: summary[k] for k in ('stop', 'passed', 'wall_s', 'final_native_s')}))
    return 0 if summary['passed'] else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--plan', default='configs/design/robot_packaging_native_line_hfix_s1_v2.json')
    ap.add_argument('--output', required=True)
    ap.add_argument('--slow-gap-s', type=float, default=240.)
    ap.add_argument('--fast-gap-s', type=float, default=0.)
    ap.add_argument('--hold-dwell-s', type=float, default=60.)
    ap.add_argument('--packages-after', type=int, default=3)
    ap.add_argument('--end-s', type=float, default=7500.)
    ap.add_argument('--wall-limit-s', type=float, default=1500.)
    raise SystemExit(asyncio.run(run(ap.parse_args())))


if __name__ == '__main__':
    main()

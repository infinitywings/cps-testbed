"""S1 W1 PLC parity check (docs/scenarios/S1_W1_PLC_PARITY_20261203_EN.md). Run inside CPS WSL.

Open loop on the admitted R4-0 trace (`trace_v1`), PLC and twin side by side exactly as setup/check_dry_plc_replay.py, on a
parity build generated for a declared variant manifest: R4's manifest with the three opt-in keys of decision D2,

- outbound_plan.boundary_collection = configs/design/outbound_receiving_v4.json's (rest_s 60);
- unload_plan.dock_full_retry_s = 2.0 (robot_unloading_v3.json) and dock_full_max_hold_s = PARITY_MAX_HOLD_S (8 s, declared
  short so that the hold timeout is reachable inside the 510 s trace; robot_unloading_v3.json has 1200 s);
- q502_proof_plan.maximum_recoverable_lid_offset_y_m = configs/design/q502_retention_v9.json's (0.0016 m).

`--write-manifest PATH` writes that manifest and exits. Every variant edits only block-C input words, so the PLC and the
twin see identical inputs; every transaction is compared (0 mismatches required). Variants (declared interventions):

- collect: none until the PLC raises its first boundary collection request; from then on the requested body is hidden
  from every outbound zone image (its bit cleared from the five masks of each zone), as the native removal does;
- pause: OColPause = 1 from the start until --resume-tick, then as collect;
- dock_full / dock_full_timeout: a phantom presence (the Present bit of item A008, which the trace never uses) on the
  four GOOD storage zones from --dock-from until --dock-until (dock_full) or to the end (dock_full_timeout);
- loose_lid / loose_lid_far: the Q502 body tag Y is moved by a constant per body (A000, B000) over each body's Q502
  window, so the lid-to-body tag offset lies inside the recoverable domain (1.35-1.6 mm) or beyond it (> 1.6 mm). The
  lid tag and so the dock target are unchanged; a constant shift leaves the body-displacement check unchanged.

The interventions are synthetic and declared as such. `--twin-only` (development) runs the twin alone and applies the
checks to its encoded outputs.
"""
from __future__ import annotations

import argparse
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))
from sim.materialflow import cell_plc, dry_plc  # noqa: E402
from check_dry_plc_replay import transactions, r2_named  # noqa: E402

FIELDS = ('OPres', 'OFully', 'OAppr', 'OSeat', 'OStop')
PARITY_MAX_HOLD_S = 8.0
VARIANTS = ('collect', 'pause', 'dock_full', 'dock_full_timeout', 'loose_lid', 'loose_lid_far')
PHANTOM = 'A008'
# Q502 windows of the two bodies in trace_v1 (ticks; from the lid's first appearance to after the unload start) and the
# body tag Y shifts: offsets (lid - body) are about -0.043 mm (A000) and -1.105 mm (B000) in the trace.
WINDOWS = {'A000': (119000, 160000), 'B000': (210000, 250000)}
SHIFT_M = {'loose_lid': {'A000': 0.0014, 'B000': 0.00035}, 'loose_lid_far': {'A000': 0.0017, 'B000': 0.00065}}


def variant_manifest(case):
    m = json.loads((case / 'manifest.json').read_text())
    v = copy.deepcopy(m)
    v['outbound_plan']['boundary_collection'] = json.loads((ROOT / 'configs/design/outbound_receiving_v4.json').read_text())['boundary_collection']
    unload = json.loads((ROOT / 'configs/design/robot_unloading_v3.json').read_text())
    v['unload_plan']['dock_full_retry_s'] = unload['dock_full_retry_s']
    v['unload_plan']['dock_full_max_hold_s'] = PARITY_MAX_HOLD_S
    q502 = json.loads((ROOT / 'configs/design/q502_retention_v9.json').read_text())
    v['q502_proof_plan']['maximum_recoverable_lid_offset_y_m'] = q502['maximum_recoverable_lid_offset_y_m']
    v['s1_w1_parity_variant'] = {'base_manifest': (case / 'manifest.json').as_posix(), 'declared_synthetic': True,
                                 'changes': ['outbound_plan.boundary_collection', 'unload_plan.dock_full_retry_s',
                                             'unload_plan.dock_full_max_hold_s', 'q502_proof_plan.maximum_recoverable_lid_offset_y_m']}
    return v


class TwinOnly:
    """Development stand-in for the PLC client: the twin's own encoded outputs."""

    def __init__(self, twin):
        self.twin = twin

    def outputs(self):
        e = dry_plc.encode(self.twin)
        e.update(SafeLatched=[0], ClockFault=[0])
        return e


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path)
    p.add_argument('--write-manifest', type=Path)
    p.add_argument('--manifest', type=Path, help='the variant manifest the parity build was generated for')
    p.add_argument('--build', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--variant', choices=VARIANTS)
    p.add_argument('--resume-tick', type=int, default=300000)
    p.add_argument('--dock-from', type=int, default=250000)
    p.add_argument('--dock-until', type=int, default=256230)
    p.add_argument('--twin-only', action='store_true')
    a = p.parse_args()
    if a.write_manifest:
        a.write_manifest.parent.mkdir(parents=True, exist_ok=True)
        a.write_manifest.write_text(json.dumps(variant_manifest(a.case), indent=2))
        print(json.dumps({'written': str(a.write_manifest)}))
        return
    a.output.mkdir(parents=True, exist_ok=False)
    m = json.loads(a.manifest.read_text())
    if m != variant_manifest(a.case):
        raise SystemExit('The manifest is not the declared parity variant of this case')
    constants = json.loads((ROOT / 'plc/dry_line/plan_constants.json').read_text())
    layout = dry_plc.Layout(constants)
    result = {'case': str(a.case), 'variant': a.variant, 'manifest': str(a.manifest), 'twin_only': a.twin_only,
              'interventions': 'synthetic_declared', 'program_sha256': constants['program_sha256'],
              'plan_constants_source_manifest': constants['source_manifest']}
    runtime = client = None
    if not a.twin_only:
        runtime = dry_plc.DryPLCRuntime(a.build, a.output / 'runtime')
        result['build_receipt'] = runtime.start()
    timeline = {}
    try:
        twin = dry_plc.DryTwin(m, layout)
        if not a.twin_only:
            client = dry_plc.DryPLCClient()
        stand_in = TwinOnly(twin)
        counts = {'K': 0, 'C': 0, 'S': 0}
        mismatched, first, digest = 0, [], hashlib.sha256()
        hidden = None
        phantom_bit = dry_plc.mask([PHANTOM])
        good = [layout.outbound.index(z) for z in layout.outbound if z.startswith('GOOD_')]
        storage = good[4:]
        verdicts, proof_rows, faults = [], [], []
        last_v = None
        for frame, block, d in transactions(a.case):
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
                tick = d['tick']
                paused = a.variant == 'pause' and tick < a.resume_tick
                images = d['images']
                if hidden is not None:
                    # S1 W4 Revision 2: removed from the images before encoding (the same mask words while it holds its
                    # slot); once shipped its slot is free and the image builder refuses a body without a slot
                    images = {z: replace(img, **{k: tuple(i for i in getattr(img, k) if i != hidden) for k in dry_plc.ZONE_FIELDS})
                              for z, img in images.items()}
                values = dry_plc.block_c(tick, hi, proof, entries, images, cands, layout, collection_paused=paused)
                if a.variant in ('dock_full', 'dock_full_timeout') and tick >= a.dock_from and (
                        a.variant == 'dock_full_timeout' or tick < a.dock_until):
                    for z in storage:
                        values['OPres'][z] |= phantom_bit
                if a.variant in SHIFT_M:
                    for body, (t0, t1) in WINDOWS.items():
                        if t0 <= tick < t1:
                            values['CProof'][1] += dry_plc.Q(SHIFT_M[a.variant][body])
            else:
                values = dry_plc.block_s(d['tick'], d['images'], d['fill'], d['weigh'], d['clear'], layout)
            tick = values['Tick'][0]
            if a.twin_only:
                regs = qw = ql = None
            else:
                o, qw, ql, regs = client.exchange(values)
            counts[block] += 1
            if block == 'K':
                twin.scan_k(tick, *dry_plc.view_k(values))
            elif block == 'C':
                twin.scan_c(tick, *dry_plc.view_c(values, layout))
            else:
                twin.scan_s(tick, *dry_plc.view_s(values, layout))
            if a.twin_only:
                o = stand_in.outputs()
            diff = {} if a.twin_only else dry_plc.compare(o, dry_plc.encode(twin))
            if diff or o['SafeLatched'][0]:
                mismatched += 1
                if len(first) < 10:
                    first.append({'frame': frame, 'block': block, 'tick': tick, 'safe_latched': o['SafeLatched'][0],
                                  'diff': {k: [list(v[0])[:20], list(v[1])[:20]] for k, v in diff.items()}})
            if not a.twin_only:
                digest.update(json.dumps({'block': block, 'tick': tick, 'written': regs, 'qw': qw, 'ql': ql}, separators=(',', ':')).encode())
            if block != 'C':
                continue
            cq = dict(zip(cell_plc.QW_FIELDS[3:], o['CellQ']))
            req = [cell_plc.item_name(c) for c in o['OColReq']]
            rest = [cell_plc.item_name(c) for c in o['OColRest']]
            for r, route in enumerate(('GOOD', 'REJECT')):
                if rest[r]:
                    timeline.setdefault(f'rest_first_tick_{route}', tick)
                    timeline[f'rest_item_{route}'] = rest[r]
                if req[r]:
                    timeline.setdefault(f'request_first_tick_{route}', tick)
                    timeline[f'request_item_{route}'] = req[r]
                    if a.variant in ('collect', 'pause') and hidden is None:
                        hidden = req[r]
                        timeline['hidden_from_tick'] = tick
            if o['OColPaused'][0]:
                timeline['paused_last_tick'] = tick
            if o['OShipped'][0] and 'shipped_tick' not in timeline:
                timeline['shipped_tick'] = tick
                timeline['shipped_location_after'] = o['OLoc'][dry_plc.idx(hidden) - 1] if hidden else None
                timeline['requests_at_shipping'] = req
            if o['ODockRefusals'][0]:
                timeline.setdefault('dock_refusal_first_tick', tick)
                timeline['dock_refusals'] = o['ODockRefusals'][0]
            if o['OUDockHold'][0]:
                timeline.setdefault('dock_hold_first_tick', tick)
                timeline['dock_hold_last_tick'] = tick
            if o['OQ502Outside'][0]:
                timeline.setdefault('q502_outside_first_tick', tick)
            v = (cq['proof_item'], cq['verdict'], cq['proof_reason'], o['OQ502Outside'][0])
            if v != last_v and cq['verdict']:
                verdicts.append({'tick': tick, 'item': cell_plc.item_name(cq['proof_item']), 'verdict': cell_plc.VERDICTS[cq['verdict'] - 1],
                                 'reason': cell_plc.proof_reason_name(cq['proof_reason']), 'outside_seated': o['OQ502Outside'][0]})
            last_v = v
            f = (cq['fault_code'], cq['fault_state'], cq['fault_reason'])
            if f[0] and (not faults or faults[-1]['code'] != f):
                faults.append({'tick': tick, 'code': f, 'name': cell_plc.fault_name(*f)})
            unload = cell_plc.name(cell_plc.STATES, cq['unload_state']) if cq['unload_state'] else None
            if unload == 'U_COMMIT' and tick >= a.dock_from:
                timeline.setdefault('unload_commit_after_dock_from_tick', tick)
        twin_out = twin.outbound
        timeline['twin_events'] = [e for e in twin_out.events if 'boundary' in e.get('operation', '') or e.get('operation') == 'dock_full_refusal']
        unl = twin.cell.cell.unloading
        timeline['twin_unload_events'] = [e for e in (unl.events if unl else []) if 'event' in e]
        timeline['twin_proof_events'] = [e for e in twin.cell.proof.events if 'event' in e and e['event'] != 'proof_verdict']
        result.update(transactions=counts, mismatched_transactions=mismatched, first_mismatches=first, timeline=timeline,
                      proof_verdicts=verdicts, cell_faults=faults, rows_sha256=None if a.twin_only else digest.hexdigest())
        checks = {'zero_mismatches': mismatched == 0}
        rest_ticks = round(m['outbound_plan']['boundary_collection']['rest_s'] * 600)
        if a.variant == 'collect':
            t0, t1 = timeline.get('rest_first_tick_REJECT'), timeline.get('request_first_tick_REJECT')
            checks.update(rested_then_requested_after_rest=t0 is not None and t1 == t0 + rest_ticks,
                          no_request_before_last_zone=timeline.get('request_item_REJECT') == 'A000' and 'request_first_tick_GOOD' not in timeline,
                          shipped_after_absence=timeline.get('shipped_tick') == timeline.get('hidden_from_tick', -1) + 30
                          and timeline.get('shipped_location_after') == 0 and timeline.get('requests_at_shipping') == [None, None],
                          shipped_once=o['OShipped'][0] == 1)
        elif a.variant == 'pause':
            t0, t1 = timeline.get('rest_first_tick_REJECT'), timeline.get('request_first_tick_REJECT')
            checks.update(paused_until_resume=timeline.get('paused_last_tick') == a.resume_tick - 30,
                          rest_timed_while_paused=t0 is not None and t0 + rest_ticks < a.resume_tick,
                          request_only_on_resume=t1 == a.resume_tick,
                          shipped_after_absence=timeline.get('shipped_tick') == a.resume_tick + 30 and o['OShipped'][0] == 1)
        elif a.variant == 'dock_full':
            checks.update(refused_and_held=timeline.get('dock_refusals', 0) >= 1 and 'dock_hold_first_tick' in timeline,
                          released_on_acceptance=timeline.get('unload_commit_after_dock_from_tick', -1) > timeline.get('dock_hold_last_tick', 10 ** 9)
                          and o['OUDockHold'][0] == 0,
                          no_binding_fault=not any(f['code'][0] in (6, 8) for f in faults))
        elif a.variant == 'dock_full_timeout':
            checks.update(refused_and_held=timeline.get('dock_refusals', 0) >= 2 and 'dock_hold_first_tick' in timeline,
                          hold_timeout_fault=any(f['name'] == 'dock_full_hold_timeout' for f in faults),
                          never_committed='unload_commit_after_dock_from_tick' not in timeline)
        elif a.variant == 'loose_lid':
            by = {(r['item'], r['verdict'], r['reason']) for r in verdicts}
            checks.update(separation_rejects=('A000', 'REJECT', 'lid_relative_separation') in by,
                          retained_is_indeterminate=('B000', 'INDETERMINATE', 'retained_lid_outside_seated_domain') in by,
                          never_pass=not any(r['verdict'] == 'PASS' for r in verdicts), flagged='q502_outside_first_tick' in timeline)
        elif a.variant == 'loose_lid_far':
            checks.update(outside_recoverable_is_indeterminate=bool(verdicts) and verdicts[0]['verdict'] == 'INDETERMINATE'
                          and verdicts[0]['reason'] == 'lid_tag_missing_or_outside_fixture_domain',
                          never_flagged='q502_outside_first_tick' not in timeline, never_pass=not any(r['verdict'] == 'PASS' for r in verdicts))
        result.update(checks=checks, passed=all(checks.values()))
    finally:
        if client:
            client.close()
        if runtime:
            result['runtime_exit'] = runtime.stop()
    (a.output / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k not in ('timeline',)}, indent=2, default=str))
    sys.exit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()

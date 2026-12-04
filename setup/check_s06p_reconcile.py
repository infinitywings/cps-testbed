"""S0-6P end-to-end check (docs/scenarios/S0_6_PLC_RECONCILIATION_20261203_EN.md, acceptance item 6). Run inside CPS WSL.

Open loop on the admitted R4-0 trace (`trace_v1`), PLC and twin side by side exactly as setup/check_dry_plc_replay.py, with
one declared intervention: from the departure of the first robot delivery, that body is hidden from its route's entry
(entry tag and load zeroed, its bit cleared from the entry zone's five masks), so the receipt never happens and the
delivery becomes FAULT_HELD in both controllers. The intervention edits the block-C input words, so the PLC and the
twin see identical inputs. One second after both raise the request, the variant is applied:

- received: a location witness on the route's entry. The decision goes to the twin (OutboundControl.reconcile_held) and
  its words to the PLC; from then on the body is shown seated and stopped on the entry;
- diverted: a location witness in another zone; the body stays hidden;
- refused: a stale witness (previous tick). It is refused, nothing is written, the hold and the request must remain.

The witnesses are synthetic, with the native observer's name and fields, and are declared as such. Native witness
production in the closed loop is S2. Every transaction is compared (0 mismatches required); the run stops 20 s after
the decision.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))
from sim.materialflow import cell_plc, dry_io, dry_plc  # noqa: E402
from check_dry_plc_replay import transactions, r2_named  # noqa: E402

FIELDS = ('OPres', 'OFully', 'OAppr', 'OSeat', 'OStop')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path)
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--variant', choices=('received', 'diverted', 'refused'), required=True)
    p.add_argument('--decide-after-scans', type=int, default=20, help='C scans with the request raised before deciding')
    p.add_argument('--after-decision-scans', type=int, default=400)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    m = json.loads((a.case / 'manifest.json').read_text())
    layout = dry_plc.Layout(json.loads((ROOT / 'plc/dry_line/plan_constants.json').read_text()))
    runtime = dry_plc.DryPLCRuntime(a.build, a.output / 'runtime')
    receipt = runtime.start()
    result = {'case': str(a.case), 'variant': a.variant, 'build_receipt': receipt, 'witness_kind': 'synthetic_declared'}
    client = None
    timeline = {}
    try:
        client = dry_plc.DryPLCClient()
        twin = dry_plc.DryTwin(m, layout)
        counts = {'K': 0, 'C': 0, 'S': 0}
        mismatched, first, digest = 0, [], hashlib.sha256()
        w1, w1_nonzero = hashlib.sha256(), 0  # S1 W5: W1-layout projection of each row (see check_dry_plc_replay.py)
        target = None  # (item, route index 0/1, entry zone name)
        raised_scans, decided, after = 0, False, 0
        shown = False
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
                values = dry_plc.block_c(d['tick'], hi, proof, entries, d['images'], cands, layout)
            else:
                values = dry_plc.block_s(d['tick'], d['images'], d['fill'], d['weigh'], d['clear'], layout)
            tick = values['Tick'][0]
            if block == 'C':
                if target is None:
                    for tid, row in twin.outbound.pending.items():
                        if twin.outbound.robot_book.records[tid].state == 'IN_TRANSIT':
                            r = 0 if row['route'] == 'GOOD' else 1
                            target = (row['item_id'], r, row['entry'])
                            timeline['departed_seen_tick'] = tick
                            timeline.update(item=row['item_id'], route=row['route'], entry=row['entry'], transfer_id=tid)
                            break
                if target is not None:
                    item, r, entry = target
                    z = layout.outbound.index(entry)
                    bit = dry_plc.mask([item])
                    if shown:
                        for f in FIELDS:
                            values[f][z] |= bit if f != 'OAppr' else 0
                    elif not (a.variant == 'received' and decided):
                        values['CEntryTag'][r] = 0
                        values['CEntryLoad'][r] = 0
                        for f in FIELDS:
                            values[f][z] &= ~bit & 0xFFFFFFFF
                    requested = twin.outbound.reconciliation_requests()
                    if requested and not decided:
                        timeline.setdefault('request_raised_tick', tick)
                        raised_scans += 1
                        if raised_scans > a.decide_after_scans:
                            decided = True
                            timeline['decision_tick'] = tick
                            witness = {'observer': 'native.outbound_contact', 'item_id': item, 'kind': 'synthetic_s06p',
                                       'tick': tick - 1 if a.variant == 'refused' else tick,
                                       'zone': entry if a.variant == 'received' else 'SCRAP_BIN',
                                       'checks': {'fully_inside': True, 'supported': True}}
                            timeline['witness'] = witness
                            try:
                                values.update(twin.reconcile(tick, item, witness))
                                timeline['decision_words'] = {k: values[k] for k in ('ORecSeq', 'ORecItem', 'ORecOutcome')}
                            except ValueError as e:
                                timeline['refused'] = str(e)
                            if a.variant == 'received':
                                shown = True
                                for f in FIELDS:
                                    values[f][z] |= bit if f != 'OAppr' else 0
            o, qw, ql, regs = client.exchange(values)
            counts[block] += 1
            if block == 'K':
                twin.scan_k(tick, *dry_plc.view_k(values))
            elif block == 'C':
                twin.scan_c(tick, *dry_plc.view_c(values, layout))
            else:
                twin.scan_s(tick, *dry_plc.view_s(values, layout))
            diff = dry_plc.compare(o, dry_plc.encode(twin))
            if diff or o['SafeLatched'][0]:
                mismatched += 1
                if len(first) < 10:
                    first.append({'frame': frame, 'block': block, 'tick': tick, 'safe_latched': o['SafeLatched'][0],
                                  'diff': {k: [list(v[0])[:20], list(v[1])[:20]] for k, v in diff.items()}})
            digest.update(json.dumps({'block': block, 'tick': tick, 'written': regs, 'qw': qw, 'ql': ql}, separators=(',', ':')).encode())
            w1_nonzero += sum(1 for x in regs[dry_io.W1_N_IW:dry_io.N_IW] if x) + sum(1 for x in qw[dry_io.W1_N_QW:] if x)
            w1.update(json.dumps({'block': block, 'tick': tick, 'written': regs[:dry_io.W1_N_IW] + regs[dry_io.N_IW:],
                                  'qw': qw[:dry_io.W1_N_QW], 'ql': ql}, separators=(',', ':')).encode())
            if block == 'C' and target is not None:
                item, r, entry = target
                k = dry_plc.idx(item)
                state = o['ORState'][k - 1]
                if state == 4:
                    timeline.setdefault('plc_fault_held_tick', tick)
                if state in (6, 7):
                    timeline.setdefault('plc_reconciled_tick', tick)
                    timeline['plc_state_after'] = state
                if o['ORecReq'][r]:
                    timeline.setdefault('plc_request_first_tick', tick)
                    timeline['plc_request_last_tick'] = tick
                z = layout.outbound.index(entry)
                if decided and o['OCmd'][z] and 'entry_belt_moving_tick' not in timeline:
                    timeline['entry_belt_moving_tick'] = tick
                if decided and o['OLoc'][k - 1]:
                    timeline['plc_location_zone'] = layout.outbound[o['OLoc'][k - 1] - 1]
                timeline['plc_ack'], timeline['plc_reason'] = o['ORecAck'][0], o['ORecReason'][0]
                if decided:
                    after += 1
                    if after > a.after_decision_scans:
                        break
        twin_rows = {r.transfer_id: r for r in twin.outbound.robot_book.records.values()}
        if target is not None:
            timeline['twin_final_state'] = twin_rows[timeline['transfer_id']].state
            timeline['twin_requests_final'] = twin.outbound.reconciliation_requests()
            timeline['twin_location'] = twin.outbound.transport.locations.get(target[0])
        expected = {'received': 6, 'diverted': 7, 'refused': 4}[a.variant]
        final_state = None
        if target is not None:
            final_state = o['ORState'][dry_plc.idx(target[0]) - 1]
        checks = {'zero_mismatches': mismatched == 0, 'held_then_requested': 'plc_request_first_tick' in timeline and 'plc_fault_held_tick' in timeline,
                  'decided': decided, 'final_state_as_variant': final_state == expected,
                  'request_cleared_iff_decided': (timeline.get('plc_request_last_tick', -1) < timeline.get('decision_tick', 0)) == (a.variant != 'refused'),
                  'ack_and_reason': (timeline.get('plc_ack'), timeline.get('plc_reason')) == ((0, 0) if a.variant == 'refused' else (1, 0))}
        if a.variant == 'received':
            checks['body_on_entry_in_transport_and_belt_released'] = timeline.get('plc_location_zone') is not None and 'entry_belt_moving_tick' in timeline
        result.update(transactions=counts, mismatched_transactions=mismatched, first_mismatches=first, timeline=timeline,
                      final_plc_state=final_state, checks=checks, passed=all(checks.values()),
                      rows_sha256=digest.hexdigest(), w1_projection_rows_sha256=w1.hexdigest(),
                      w1_projection_dropped_nonzero_values=w1_nonzero)
    finally:
        if client:
            client.close()
        result['runtime_exit'] = runtime.stop()
    (a.output / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps(result, indent=2, default=str))
    sys.exit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()

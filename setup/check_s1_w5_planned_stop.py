"""S1 W5 acceptance item 3: open-loop PLC/twin parity of the planned stop (docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md).

Run inside the CPS WSL distro with the OPC UA client interpreter, on the C1 plant program generated for the declared
variant manifest (`--write-manifest`: the recorded R4 manifest plus the parity planned_stop key PARITY_KEY). Both channels,
one runtime:

- wet: the recorded RQ-HFIX DC1 v1 rows (the S1 programmes R1,CIP,R2 at 2 s and R2,CIP,R1 at 60 s). Wet ticks 1..WET_T0
  run before the first dry transaction; from then on the wet tick WET_T0 + i is issued just before the i-th block S
  (one wet tick per 0.1 s of dry time), so both lines are inside their second batch when the stop arrives;
- dry: the recorded R4-P1 transactions (trace_v1), built exactly as setup/check_dry_plc_replay.py builds them, with the
  planned-stop words of planned_stop.Schedule in block C: a resume probe at PROBE_TICK (refused: the state is RUN), the
  stop at stop_at_s, the resume hold_s after the PLC first reports STOPPED.

Twins: DryTwin (the variant manifest) and RecipePLC (the v2 plan's lines, no release hold: the C1 program has none), with
the wet hold flag from the dry twin's state before every recipe scan and the dry twin's wet flags from the wet twin's held
codes after every wet tick. Compared on every transaction: every dry output (dry_plc.compare), every wet command, line
status and planned number, the appended release-hold words (zero in C1) and the appended planned-stop words.

Restart at STOPPED (C3 style, sim/materialflow/plc_restart): every transaction of both channels is journaled; RESTART_AFTER
ticks after the PLC first reports STOPPED the runtime is killed (SIGKILL), started from its initial values and recovered by
re-driving the whole journal (every re-driven output must equal the journal); the run then continues to the end of the
dry trace.

Required: 0 differences; one refusal (the probe); STOPPING, STOPPED and RUN after the resume reported by the PLC; no
transfer released from an external boundary zone while STOPPING and none at all while STOPPED; both wet lines held at a
declared point (1 wait, 8 release point, 10 done) when STOPPED is first reported and no charge, CIP start or release on a
tick whose hold word is set; in-flight mask 0 at STOPPED; the restart recovered with 0 re-drive mismatches.
`--twin-only` (development, Windows or WSL) runs the twins alone and evaluates the same timeline checks on them.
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
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))
from sim.materialflow import cell_plc, dry_io, dry_plc, planned_stop as ps, release_hold as rh, wet_plc  # noqa: E402
from check_dry_plc_replay import transactions, r2_named  # noqa: E402

PARITY_KEY = {'declaration': ps.DECLARATION, 'stop_at_s': 243.4, 'hold_s': 10.0, 'stop_timeout_s': 600.0}
PROBE_TICK = 120000
WET_T0 = 54333  # wet ticks before the first dry transaction (5,433.3 s of the DC1 rows)
RESTART_AFTER = 300  # dry ticks after STOPPED is first reported
S1_V2 = ROOT / 'configs/design/robot_packaging_native_line_hfix_s1_v2.json'
ROWS = ROOT / 'outputs/rq_hfix_20261130/dc1_v1/line_res.csv'
EXT = ('EXT_A', 'EXT_B')


def variant_manifest(case):
    m = json.loads((case / 'manifest.json').read_text())
    v = copy.deepcopy(m)
    v['plan']['planned_stop'] = dict(PARITY_KEY)
    v['s1_w5_parity_variant'] = {'base_manifest': (case / 'manifest.json').as_posix(), 'declared_synthetic': True,
                                 'changes': ['plan.planned_stop (parity key: stop 243.4 s, hold 10 s, timeout 600 s)']}
    ps.from_plan(v['plan'])
    return v


def gate_c_manifest(base, plan):
    """The gate-C manifest with the S1 v3 wet keys (as W3b's variant) and the v3 planned_stop key."""
    m = json.loads(Path(base).read_text())
    v3 = json.loads(Path(plan).read_text())
    nl = copy.deepcopy(m['plan']['native_line'])
    for k in ('lines', 'lane_heads', 'join_rule', 'release_hold'):
        nl[k] = v3['native_line'][k]
    m['plan']['native_line'] = nl
    m['plan']['planned_stop'] = ps.check_config(v3['planned_stop'])
    m['s1_w5_variant'] = {'base_manifest': Path(base).as_posix(), 'plan': Path(plan).as_posix(),
                          'changed': 'plan.native_line lines, lane_heads, join_rule, release_hold; plan.planned_stop'}
    rh.check_native_line(nl)
    return m


def dry_values(block, d, layout, sched):
    if block == 'K':
        return dry_plc.block_k(d['tick'], d['raw'], d['exit'])
    if block == 'C':
        named = r2_named(d['regs'])
        hi, proof, entries, _, _, _ = cell_plc.twin_view(named)
        cands = {}
        for i in range(1, 5):
            code = named[f'ready{i}']
            if code:
                cands[cell_plc.item_name(code)[0]] = cell_plc.item_name(code)
        return dry_plc.block_c(d['tick'], hi, proof, entries, d['images'], cands, layout, planned_stop=sched.words(d['tick']))
    return dry_plc.block_s(d['tick'], d['images'], d['fill'], d['weigh'], d['clear'], layout)


class PLC:
    """Both channels of the plant runtime, every transaction journaled (sim.materialflow.plc_restart)."""

    def __init__(self, build, out):
        from sim.materialflow.plc_restart import PLCJournal, RetainPlantRuntime
        self.runtime = RetainPlantRuntime(build, out / 'runtime')
        self.receipt = self.runtime.start()
        self.journal = PLCJournal(out / 'journal.jsonl')
        self.dry = self.wet = None
        self.connect()

    def connect(self, seqs=None):
        self.wet = wet_plc.WetPLCClient(port=15206, planned_stop=True)
        self.dry = dry_plc.DryPLCClient()
        if seqs:
            self.dry.sequence, self.wet.sequence = seqs

    def disconnect(self):
        seqs = (self.dry.sequence, self.wet.sequence)
        for c in (self.dry, self.wet):
            try:
                c.close()
            except OSError:
                pass
        return seqs

    def dry_tx(self, values):
        from sim.materialflow.plc_restart import dry_drive
        seq = self.dry.sequence % 65535 + 1
        self.dry.sequence = seq
        words, lints = dry_io.pack_inputs({**values, 'Req': [0]})
        regs = [seq] + dry_io.registers(words, lints)[1:]
        qw, ql = dry_drive(self.dry, regs, seq)
        self.journal.record('dry', seq, regs, qw, ql)
        return dry_io.unpack_outputs(qw, ql), qw, ql, regs

    def wet_tx(self, tick, cfg, seen):
        from sim.materialflow.plc_restart import wet_drive
        seq = self.wet.sequence % 65535 + 1
        self.wet.sequence = seq
        regs = wet_plc.input_image(seq, tick, cfg, seen)
        qw, ql = wet_drive(self.wet, regs, seq)
        self.journal.record('wet', seq, regs, qw, ql)
        return qw, ql

    def restart(self):
        seqs = self.disconnect()
        ev = self.runtime.restart('kill')
        self.connect(seqs)
        report, _ = self.journal.recover(self.dry, self.wet)
        ev.update(recovery=report)
        return ev


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path, nargs='?', default=Path('outputs/dry_plc_r4_20261116/trace_v1/attempt_1'))
    p.add_argument('--write-manifest', type=Path)
    p.add_argument('--write-gate-c-manifest', type=Path)
    p.add_argument('--base-manifest', type=Path, help='gate-C manifest (with --write-gate-c-manifest)')
    p.add_argument('--plan', type=Path, default=Path('configs/design/robot_packaging_native_line_hfix_s1_v3.json'))
    p.add_argument('--manifest', type=Path, help='the variant manifest the build was generated for')
    p.add_argument('--build', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--twin-only', action='store_true')
    p.add_argument('--no-restart', action='store_true')
    p.add_argument('--end-tick', type=int, default=0, help='development: stop after this dry tick')
    a = p.parse_args()
    if a.write_manifest:
        a.write_manifest.parent.mkdir(parents=True, exist_ok=True)
        a.write_manifest.write_text(json.dumps(variant_manifest(a.case), indent=2))
        print(json.dumps({'written': str(a.write_manifest), 'planned_stop': PARITY_KEY}))
        return
    if a.write_gate_c_manifest:
        m = gate_c_manifest(a.base_manifest, a.plan)
        a.write_gate_c_manifest.parent.mkdir(parents=True, exist_ok=True)
        a.write_gate_c_manifest.write_text(json.dumps(m, indent=1))
        print(json.dumps({'written': str(a.write_gate_c_manifest), 'order_count': m['order_count'], 'planned_stop': m['plan']['planned_stop']}))
        return

    from sim.materialflow.line_channels import thermal_line_spec
    from sim.materialflow.recipe_plc import RecipePLC

    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    m = json.loads(a.manifest.read_text())
    if m != variant_manifest(a.case):
        raise SystemExit('The manifest is not the declared W5 parity variant of this case')
    constants = json.loads((ROOT / 'plc/plant/plan_constants.json').read_text())
    if not a.twin_only and not (constants.get('w5_planned_stop') or {}).get('mode'):
        raise SystemExit('plc/plant is not the planned-stop variant (generate it from the variant manifest first)')
    layout = dry_plc.Layout(constants)
    plan = json.loads(S1_V2.read_text())
    nl = plan['native_line']
    spec, hw = thermal_line_spec(2, cip=True, filling=True, steady_local=nl['steady_local'])
    public = list(dict.fromkeys(hw['public_controller_channels'] + ['hot.reservoirTemperature', 'cold.reservoirTemperature']))
    cfg = wet_plc.config({'n_lines': 2, 'lines': nl['lines'], 'purge': False})
    recipe = RecipePLC([(x['program'], x['start_s']) for x in nl['lines']])
    payload = {k: 0. for k in spec['payload']}
    reader = csv.reader(ROWS.open())
    header = next(reader)
    index = {k: header.index(k) for k in public}
    next(reader)  # tick 0: no transaction, as in the worker
    twin = dry_plc.DryTwin(m, layout)
    twin.pstop_wet = 2  # plant program: PStopWetHeld starts FALSE, PStopWetFree TRUE
    sched = ps.Schedule(PARITY_KEY, probe_tick=PROBE_TICK)
    result = {'case': str(a.case), 'manifest': str(a.manifest), 'twin_only': a.twin_only, 'parity_key': PARITY_KEY,
              'probe_tick': PROBE_TICK, 'wet_t0_ticks': WET_T0, 'rows': str(ROWS.relative_to(ROOT)), 'plan': str(S1_V2.relative_to(ROOT)),
              'program_sha256': constants['program_sha256'], 'plan_constants_source_manifest': constants['source_manifest'],
              'restart_after_stopped_ticks': None if a.no_restart else RESTART_AFTER}
    plc = None if a.twin_only else PLC(a.build, out)
    if plc:
        result['build_receipt'] = plc.receipt
    st = {'dry': {'K': 0, 'C': 0, 'S': 0}, 'wet': 0, 'dry_mismatch': 0, 'safe_latched': 0, 'wet_protocol_errors': 0,
          'wet_command_diff': 0, 'wet_status_diff': 0, 'wet_number_diff': 0, 'release_hold_nonzero': 0, 'planned_stop_diff': 0,
          'held_orders_max': 0}
    first = []
    chain = hashlib.sha256()
    seen_logs = {}
    timeline = {'states': [], 'transfers_in_stopping_from_ext': [], 'transfers_in_stopped': [], 'wet_held_at_stopped': None,
                'mask_at_stopped': None, 'hold_word_ticks': 0, 'gated_wet_transitions': [], 'wet_transitions': [], 'refused_final': None,
                'withheld_c_scans': 0}
    restarts = []
    trace = gzip.open(out / 'trace.jsonl.gz', 'wt')
    last_state = None
    wet_hold_now = False

    def note(kind, **kw):
        if len(first) < 20:
            first.append({'kind': kind, **kw})

    def wet_tick(tick):
        nonlocal payload, wet_hold_now
        raw = next(reader)
        t = tick * .1
        if abs(float(raw[0]) - t) > 1e-6:
            raise ValueError(f'row time {raw[0]} does not match wet tick {tick}')
        seen = {k: float(raw[index[k]]) for k in public}
        q = {k: wet_plc.dequantize(wet_plc.quantize(v)) for k, v in seen.items()}
        hold = ps.wet_hold(twin.pstop['state'])
        ps.set_wet_hold(recipe, hold)
        scanned = recipe.scan(t, q, payload)
        tw = dict(payload if scanned is None else scanned)
        codes = ps.held_codes(recipe)
        twin.pstop_wet = ps.wet_flags(codes)
        _, timg = wet_plc.twin_image(recipe, [], tw, False, seen_logs)
        st['wet'] += 1
        wet_hold_now = hold
        if plc:
            qw, ql = plc.wet_tx(tick, cfg, seen)
            cmd, status, numbers = wet_plc.decode(qw, ql, 2)
            bad = status['configured'] != 1 or status['safe_latched'] or status['fault'] or ql[0] != tick
            st['wet_protocol_errors'] += bool(bad)
            pv = {k: cmd[k] / 1000 for k in payload}
            cdiff = {k: (pv[k], tw[k]) for k in tw if pv[k] != tw[k]}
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
            rnz = not rh.zero(rh.decode(qw, ql))
            pdiff = ps.compare(ps.decode(qw), ps.image(codes, hold))
            st['wet_command_diff'] += bool(cdiff)
            st['wet_status_diff'] += bool(sdiff)
            st['wet_number_diff'] += bool(ndiff)
            st['release_hold_nonzero'] += rnz
            st['planned_stop_diff'] += bool(pdiff)
            if cdiff or sdiff or ndiff or rnz or pdiff or bad:
                note('wet', tick=tick, commands=cdiff, status=sdiff, numbers=ndiff, release_hold_nonzero=rnz, planned_stop=pdiff,
                     protocol_error=bool(bad))
            lines = status['lines']
            payload = dict(pv)
            line = json.dumps({'wet': tick, 'qw': qw, 'ql': ql}, separators=(',', ':'))
            chain.update(line.encode())
            trace.write(line + '\n')
        else:
            lines = timg['lines']
            payload = tw
        timeline['hold_word_ticks'] += hold
        for i in (1, 2):
            for to, step in lines[i]['transitions']:
                if tick > WET_T0:
                    timeline['wet_transitions'].append({'wet_tick': tick, 'line': i, 'to': to, 'step': step, 'hold': hold})
                if hold and to in (1, 8, 10):
                    timeline['gated_wet_transitions'].append({'wet_tick': tick, 'line': i, 'to': to, 'step': step})
        return codes

    codes = [0, 0]
    try:
        for tick in range(1, WET_T0 + 1):
            codes = wet_tick(tick)
        step = 0
        tick = 0
        stopped_seen = restarted = False
        for frame, block, d in transactions(a.case):
            if a.end_tick and d['tick'] > a.end_tick:
                break
            if block == 'S':
                step += 1
                codes = wet_tick(WET_T0 + step)
            values = dry_values(block, d, layout, sched)
            tick = values['Tick'][0]
            if plc and stopped_seen and not restarted and not a.no_restart and tick >= sched.stopped_at + RESTART_AFTER:
                ev = plc.restart()
                ev.update(at_dry_tick=tick, state_before=twin.pstop['state'])
                restarts.append(ev)
                restarted = True
            n_events = len(twin.inbound.events)
            if plc:
                o, qw, ql, regs = plc.dry_tx(values)
            st['dry'][block] += 1
            if block == 'K':
                twin.scan_k(tick, *dry_plc.view_k(values))
            elif block == 'C':
                twin.scan_c(tick, *dry_plc.view_c(values, layout), pstop=dry_plc.view_pstop(values))
            else:
                twin.scan_s(tick, *dry_plc.view_s(values, layout))
            enc = dry_plc.encode(twin)
            if plc:
                diff = dry_plc.compare(o, enc)
                st['dry_mismatch'] += bool(diff)
                st['safe_latched'] += bool(o['SafeLatched'][0])
                if diff or o['SafeLatched'][0]:
                    note('dry', frame=frame, block=block, tick=tick, safe_latched=o['SafeLatched'][0],
                         diff={k: [list(v[0])[:20], list(v[1])[:20]] for k, v in diff.items()})
                line = json.dumps({'block': block, 'tick': tick, 'written': regs, 'qw': qw, 'ql': ql}, separators=(',', ':'))
                chain.update(line.encode())
                trace.write(line + '\n')
            else:
                o = enc
            state = o['PStopState'][0]
            if block == 'S':
                for e in twin.inbound.events[n_events:]:
                    if e['event'] != 'transfer_released':
                        continue
                    if state == ps.STOPPING and e['sender'] in EXT:
                        timeline['transfers_in_stopping_from_ext'].append(e)
                    if state == ps.STOPPED:
                        timeline['transfers_in_stopped'].append(e)
            if block == 'C':
                st['held_orders_max'] = max(st['held_orders_max'], o['PStopHeldOrders'][0])
                timeline['withheld_c_scans'] += state in (ps.STOPPING, ps.STOPPED)
                if state != last_state:
                    timeline['states'].append({'tick': tick, 'state': ps.STATE_NAMES[state], 'mask': o['PStopInFlight'][0],
                                               'wet': o['PStopWet'][0], 'ack': o['PStopAck'][0], 'refused': o['PStopRefused'][0],
                                               'wet_codes': list(codes)})
                    if state == ps.STOPPED and timeline['wet_held_at_stopped'] is None:
                        timeline['wet_held_at_stopped'] = list(codes)
                        timeline['mask_at_stopped'] = o['PStopInFlight'][0]
                    last_state = state
                sched.observe(tick, state)
                if sched.stopped_at is not None:
                    stopped_seen = True
                timeline['refused_final'] = o['PStopRefused'][0]
        timeline['end_dry_tick'] = tick
        timeline['schedule'] = sched.record()
        timeline['twin_cell_faults'] = [e for e in (twin.cell.cell.events if hasattr(twin.cell.cell, 'events') else []) if 'fault' in str(e)][:10]
        diffs = (st['dry_mismatch'] + st['safe_latched'] + st['wet_protocol_errors'] + st['wet_command_diff'] + st['wet_status_diff']
                 + st['wet_number_diff'] + st['release_hold_nonzero'] + st['planned_stop_diff'])
        held = timeline['wet_held_at_stopped']
        names = [s['state'] for s in timeline['states']]
        checks = {'zero_differences': diffs == 0,
                  'one_refusal_the_probe': timeline['refused_final'] == 1 and sched.probe_at is not None,
                  'stopping_stopped_resumed': sched.stop_issued is not None and sched.stopped_at is not None and sched.resumed_at is not None
                  and names[:5] == ['RUN', 'STOPPING', 'STOPPED', 'RESUMING', 'RUN'],
                  'no_ext_departure_in_stopping': not timeline['transfers_in_stopping_from_ext'],
                  'no_inbound_departure_in_stopped': not timeline['transfers_in_stopped'],
                  'wet_held_at_declared_points': held is not None and all(c in (ps.HELD_WAIT, ps.HELD_RELEASE, ps.HELD_DONE) for c in held),
                  'no_charge_cip_or_release_while_held': not timeline['gated_wet_transitions'] and timeline['hold_word_ticks'] > 0,
                  'mask_zero_at_stopped': timeline['mask_at_stopped'] == 0,
                  'orders_withheld': timeline['withheld_c_scans'] > 0}
        if plc and not a.no_restart:
            checks['restart_at_stopped_recovered'] = (len(restarts) == 1 and restarts[0]['state_before'] == ps.STOPPED
                                                     and restarts[0]['recovery']['re_driven_mismatches'] == 0)
        if plc and not a.end_tick:
            checks['all_transactions'] = st['wet'] == WET_T0 + st['dry']['S']
        result.update(stats=st, timeline=timeline, restarts=restarts, first_differences=first, checks=checks,
                      chain_sha256=chain.hexdigest() if plc else None, passed=all(checks.values()))
    finally:
        trace.close()
        if plc:
            plc.disconnect()
            result['runtime_exit'] = plc.runtime.stop()
        (out / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k not in ('build_receipt', 'timeline')}, indent=1, default=str)[:6000])
    print(json.dumps({'states': timeline['states'], 'wet_held_at_stopped': timeline['wet_held_at_stopped'],
                      'schedule_events': timeline.get('schedule', {}).get('events')}, default=str)[:4000])
    raise SystemExit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()

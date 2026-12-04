"""Goal 2 M1 W5: planned stop (docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md).

Unit level only: the plan key, the dry state machine, withholding, gating and in-flight mask in the PLC's statement order,
the wet hold of the recipe twin and the held codes, the driver schedule, the appended registers, the generated programs
(committed ones inactive, opt-in variants active, C2 refuses the key), the S1 v3 plan and its admission. The PLC/twin
parity of stop -> STOPPED -> resume runs in setup/check_s1_w5_planned_stop.py.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))

from sim.materialflow import dry_io, dry_plc, planned_stop as ps  # noqa: E402
from sim.materialflow import s1_campaign as s1  # noqa: E402
from sim.materialflow.recipe_plc import RecipePLC  # noqa: E402

V2 = 'configs/design/robot_packaging_native_line_hfix_s1_v2.json'
V3 = 'configs/design/robot_packaging_native_line_hfix_s1_v3.json'
KEY = {'declaration': ps.DECLARATION, 'stop_at_s': 240.0, 'hold_s': 30.0, 'stop_timeout_s': 600.0}
LINES = [('R1,CIP,R2', 2.0), ('R2,CIP,R1', 60.0)]


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def source(path):
    return (ROOT / path).read_text(encoding='utf-8')


def row(**over):
    r = {}
    for i in (1, 2):
        r.update({f'line[{i}].measuredMixMass': 2.0, f'line[{i}].measuredReactorMass': 15.0, f'line[{i}].measuredBufferMass': 0.3,
                  f'line[{i}].measuredFraction1': 0., f'line[{i}].measuredFraction2': 0., f'line[{i}].measuredReceiverMass': 1.5,
                  f'measuredReactorTemperature[{i}]': 300.0})
    r.update({'hot.reservoirTemperature': 348.0, 'cold.reservoirTemperature': 293.0})
    r.update(over)
    return r


def payload():
    p = {k: 0. for k in ('water_pump', 'stock_pump', 'hot_pump', 'cold_pump', 'hot_source', 'cold_source')}
    for i in (1, 2):
        for n in ('water_inlet', 'stock_inlet', 'recirculate', 'to_reactor', 'hot_jacket', 'cold_jacket', 'to_buffer', 'to_waste',
                  'to_receiver', 'fill_a', 'fill_b'):
            p[f'line{i}_{n}'] = 0.
    return p


class Key(unittest.TestCase):
    def test_exact_key(self):
        self.assertEqual(ps.check_config(dict(KEY)), KEY)
        self.assertIsNone(ps.from_plan({}))
        self.assertIsNone(ps.from_plan(None))
        self.assertEqual(ps.from_plan({'planned_stop': KEY}), KEY)
        bad = [{**KEY, 'extra': 1}, {k: v for k, v in KEY.items() if k != 'hold_s'}, {**KEY, 'declaration': 'x'},
               {**KEY, 'stop_at_s': 240.05}, {**KEY, 'hold_s': 0.0}, {**KEY, 'stop_timeout_s': 59.0},
               {**KEY, 'stop_at_s': True}, {**KEY, 'hold_s': float('inf')}, {**KEY, 'stop_at_s': '240'}]
        for b in bad:
            with self.assertRaises(ValueError, msg=str(b)):
                ps.check_config(b)

    def test_v3_changes_only_the_w5_keys(self):
        v2, v3 = load(V2), load(V3)
        self.assertEqual({k for k in set(v2) | set(v3) if v2.get(k) != v3.get(k)}, {'id', 'lineage', 'planned_stop'})
        self.assertEqual(v3['planned_stop'], {'declaration': ps.DECLARATION, 'stop_at_s': 5400.0, 'hold_s': 300.0,
                                              'stop_timeout_s': 3600.0})
        self.assertEqual(s1.check_s1_plan(v3)['declaration'], s1.S1_DECLARATION)
        self.assertEqual(s1.check_batch_coupling(v3), 'first_batch')
        late = copy.deepcopy(v3)
        late['planned_stop']['stop_at_s'] = 7300.0
        with self.assertRaisesRegex(ValueError, 'inside the simulation cap'):
            s1.check_s1_plan(late)
        broken = copy.deepcopy(v3)
        broken['planned_stop']['hold_s'] = -1.0
        with self.assertRaises(ValueError):
            s1.check_s1_plan(broken)
        self.assertTrue(source('docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md').count('## Design') == 1)


class DryStates(unittest.TestCase):
    def test_commands_and_refusals(self):
        st = ps.new_state()
        self.assertFalse(ps.apply_command(st, 0, ps.CMD_STOP))
        self.assertTrue(ps.apply_command(st, 1, ps.CMD_RESUME))  # resume while RUN: refused
        self.assertEqual((st['state'], st['ack'], st['refused']), (ps.RUN, 1, 1))
        self.assertFalse(ps.apply_command(st, 1, ps.CMD_STOP))  # same sequence: not applied again
        self.assertTrue(ps.apply_command(st, 2, ps.CMD_STOP))
        self.assertEqual(st['state'], ps.STOPPING)
        self.assertTrue(ps.apply_command(st, 3, ps.CMD_STOP))  # stop while STOPPING: refused
        self.assertTrue(ps.apply_command(st, 4, ps.CMD_RESUME))  # resume while STOPPING: refused
        self.assertEqual((st['state'], st['refused']), (ps.STOPPING, 3))
        self.assertTrue(ps.apply_command(st, 5, 7))  # unknown command
        self.assertEqual(st['refused'], 4)

    def test_transitions(self):
        st = ps.new_state()
        ps.apply_command(st, 1, ps.CMD_STOP)
        for mask, wet, want in ((1, 1, ps.STOPPING), (0, 0, ps.STOPPING), (0, 2, ps.STOPPING), (0, 1, ps.STOPPED)):
            st['mask'] = mask
            ps.transition(st, wet)
            self.assertEqual(st['state'], want, (mask, wet))
        ps.transition(st, 3)
        self.assertEqual(st['state'], ps.STOPPED)  # stays until resumed
        ps.apply_command(st, 2, ps.CMD_RESUME)
        self.assertEqual(st['state'], ps.RESUMING)
        ps.transition(st, 1)
        self.assertEqual(st['state'], ps.RESUMING)
        st['mask'] = 99
        ps.transition(st, 2)
        self.assertEqual(st['state'], ps.RUN)  # the mask does not gate the resume

    def test_withholding_and_gating(self):
        zones = ['Z%d' % i for i in range(32)] + ['EXT_A', 'EXT_B']
        for state, withheld, closed in ((ps.RUN, False, set()), (ps.STOPPING, True, {'EXT_A', 'EXT_B'}),
                                        (ps.STOPPED, True, set(zones)), (ps.RESUMING, False, set())):
            st = {**ps.new_state(), 'state': state}
            self.assertEqual(ps.withholding(st), withheld)
            permits = {'Z3': True, 'EXT_A': True}
            ps.gate_permits(st, permits, ['EXT_A', 'EXT_B'], zones)
            self.assertEqual({z for z, v in permits.items() if v is False}, closed, state)

    def test_in_flight_mask(self):
        quiet = ps.in_flight(False, False, ['IDLE', 'DONE'], ['IDLE', 'DONE'], [(None, False), ('A001', True)], False)
        self.assertEqual(quiet, 0)
        self.assertEqual(ps.in_flight(True, True, ['PUSH', 'IDLE'], ['FILL', 'TAIL'], [('A001', False), (None, False)], True),
                         1 + 2 + 4 + 32 + 64 + 256)
        self.assertEqual(ps.in_flight(False, False, ['IDLE', 'CENTER'], ['CLAMP', 'IDLE'], [(None, False), ('B001', False)], False),
                         8 + 16 + 128)
        self.assertNotIn('FILL', ps.FILL_IN_FLIGHT)  # FILL waits on its dose: a wet-side term (gate C head quiet)

    def test_outputs(self):
        st = {'state': 2, 'ack': 5, 'refused': 1, 'mask': 0, 'held_orders': 3}
        self.assertEqual(ps.outputs(st, 1), {'PStopState': [2], 'PStopAck': [5], 'PStopRefused': [1], 'PStopInFlight': [0],
                                             'PStopHeldOrders': [3], 'PStopWet': [1]})
        self.assertTrue(all(v == [0] for v in ps.ZERO_OUTPUTS.values()))


class WetTwin(unittest.TestCase):
    def scan(self, plc, r, current=None):
        cmd = plc.scan(100.0, r, current or payload())
        return cmd if cmd is not None else (current or payload())

    def test_default_unchanged(self):
        plc = RecipePLC(LINES)
        self.assertIsNone(plc.pstop_hold)
        L = plc.lines[0]
        L.phase, L.step = 'wait', 0
        self.scan(plc, row())
        self.assertEqual(L.phase, 'water')

    def test_no_charge_while_held(self):
        plc = RecipePLC(LINES)
        L = plc.lines[0]
        ps.set_wet_hold(plc, True)
        self.scan(plc, row())
        self.assertEqual(L.phase, 'wait')
        self.assertEqual(ps.held_codes(plc), [ps.HELD_WAIT, ps.HELD_WAIT])  # line 2 waits for its start time: phase 0 too
        ps.set_wet_hold(plc, False)
        self.scan(plc, row())
        self.assertEqual(L.phase, 'water')
        self.assertEqual(ps.held_codes(plc), [0, 0])

    def test_no_cip_start_while_held(self):
        plc = RecipePLC(LINES)
        L = plc.lines[0]
        L.phase, L.step, L.released = 'wait', 1, 1
        ps.set_wet_hold(plc, True)
        self.scan(plc, row())
        self.assertEqual((L.phase, L.rinse), ('wait', 0))
        ps.set_wet_hold(plc, False)
        self.scan(plc, row())
        self.assertEqual((L.phase, L.rinse), ('cip_fill', 1))

    def test_held_at_release_point(self):
        plc = RecipePLC(LINES)
        L = plc.lines[0]
        L.phase, L.step = 'cool', 0
        ps.set_wet_hold(plc, True)
        cmd = self.scan(plc, row(**{'measuredReactorTemperature[1]': 320.0}))  # not yet cooled: no release point
        self.assertFalse(L.pheld_now)
        cmd = self.scan(plc, row(), cmd)
        self.assertEqual(L.phase, 'cool')
        self.assertTrue(L.pheld_now)
        self.assertEqual((cmd['line1_cold_jacket'], cmd['line1_to_buffer']), (1., 0.))
        self.assertEqual(ps.held_codes(plc)[0], ps.HELD_RELEASE)
        plc.discharge[1]['open'] = True  # an open buffer discharge is never held
        self.assertEqual(ps.held_codes(plc)[0], 0)
        plc.discharge[1]['open'] = False
        self.assertEqual(ps.held_codes(plc, quiet={1: False, 2: True})[0], 0)  # gate C: head not quiet
        ps.set_wet_hold(plc, False)
        self.scan(plc, row(), cmd)
        self.assertEqual(L.phase, 'release')
        self.assertFalse(L.pheld_now)
        self.assertEqual(L.held_episodes, 0)

    def test_running_phases_not_held(self):
        plc = RecipePLC(LINES)
        L = plc.lines[0]
        L.phase, L.step = 'heat', 0
        ps.set_wet_hold(plc, True)
        self.scan(plc, row())
        self.assertEqual(ps.held_codes(plc)[0], 0)
        L.step, L.phase = 3, 'done'
        self.assertEqual(ps.held_codes(plc)[0], ps.HELD_DONE)

    def test_flags_and_words(self):
        self.assertEqual([ps.wet_flags(c) for c in ([0, 0], [1, 0], [8, 10], [0, 8])], [2, 0, 1, 0])
        self.assertEqual(ps.head_quiet(1, 5.0), True)
        self.assertEqual([ps.head_quiet(s, 0.0) for s in (2, 4)], [False, False])
        self.assertTrue(ps.head_quiet(3, 1.9977499))  # a request it cannot grant: the receiver is not drained
        self.assertFalse(ps.head_quiet(3, ps.DRAINED_RECEIVER_KG))
        self.assertFalse(ps.head_quiet(3, ps.DRAINED_RECEIVER_KG + 0.1))
        qw = [0] * ps.N_QW
        self.assertTrue(ps.zero(ps.decode(qw)))
        qw[118], qw[119], qw[120], qw[121] = 1, 8, 1, 1
        self.assertEqual(ps.compare(ps.decode(qw), ps.image([8, 1], True)), {})
        self.assertEqual(set(ps.compare(ps.decode(qw), ps.image([8, 10], True))), {'planned_stop.held[1]'})


class Schedule(unittest.TestCase):
    def test_probe_stop_resume(self):
        s = ps.Schedule(KEY, probe_tick=1000)
        self.assertEqual(s.words(990), (0, 0))
        self.assertEqual(s.words(1020), (1, ps.CMD_RESUME))
        self.assertEqual(s.words(1050), (1, ps.CMD_RESUME))
        self.assertEqual(s.words(144000), (2, ps.CMD_STOP))
        s.observe(144000, ps.STOPPING)
        s.observe(150000, ps.STOPPED)
        self.assertEqual(s.stopped_at, 150000)
        self.assertEqual(s.words(150000 + 30 * 600 - 30), (2, ps.CMD_STOP))
        self.assertEqual(s.words(150000 + 30 * 600), (3, ps.CMD_RESUME))
        s.observe(168030, ps.RESUMING)
        s.observe(168060, ps.RUN)
        self.assertTrue(s.done)
        self.assertEqual([e['event'] for e in s.record()['events']],
                         ['probe_issued', 'stop_issued', 'stopped', 'resume_issued', 'resumed'])

    def test_timeouts(self):
        s = ps.Schedule(KEY)
        s.words(144000)
        s.observe(144000 + 600 * 600, ps.STOPPING)
        with self.assertRaises(ps.PlannedStopTimeout):
            s.observe(144000 + 600 * 600 + 30, ps.STOPPING)
        s = ps.Schedule(KEY)
        s.words(144000)
        s.observe(145000, ps.STOPPED)
        s.words(145000 + 18000)
        with self.assertRaises(ps.PlannedStopTimeout):
            s.observe(145000 + 18000 + 600 * 600 + 30, ps.RESUMING)


class Registers(unittest.TestCase):
    def test_dry_words(self):
        self.assertEqual((dry_io.IN['PStopSeq'], dry_io.IN['PStopCmd']), (('w', 1, 574), ('w', 1, 575)))
        names = ('PStopState', 'PStopAck', 'PStopRefused', 'PStopInFlight', 'PStopHeldOrders', 'PStopWet')
        self.assertEqual([dry_io.OUT[n] for n in names], [('w', 1, 366 + k) for k in range(6)])
        self.assertEqual((dry_io.N_IW, dry_io.N_QW, dry_io.W4_N_IW, dry_io.W4_N_QW), (576, 372, 574, 366))
        self.assertEqual(dry_io.WRITTEN_WORD_LAYOUTS[-2:], (574, 576))
        w4 = list(range(1, 575)) + [9] * (4 * dry_io.N_IL)
        out = dry_io.from_legacy_written(w4)
        self.assertEqual(out[:574], w4[:574])
        self.assertEqual(out[574:576], [0, 0])
        self.assertIn('#define N_IW 576', source('plc/dry_line/modbus_io.c'))
        self.assertIn('#define N_QW 372', source('plc/dry_line/modbus_io.c'))

    def test_block_c_words(self):
        v = {'PStopSeq': [3], 'PStopCmd': [2]}
        self.assertEqual(dry_plc.view_pstop(v), (3, 2))
        self.assertEqual(dry_plc.view_pstop({}), (0, 0))

    def test_wet_words_and_client_sizes(self):
        self.assertEqual((ps.QW_ON, ps.QW_HELD, ps.QW_HOLD, ps.N_QW), (118, 119, 121, 122))
        b = source('setup/build_plant_plc.py')
        self.assertIn('"N_QW": 122, "N_QL": 21, "IW_OFF": 600', b)
        self.assertIn('"N_IW": 576, "N_IL": 132, "N_QW": 372, "N_QL": 162', b)
        from sim.materialflow import plc_restart, wet_plc
        with mock.patch('socket.create_connection'):
            self.assertEqual((wet_plc.WetPLCClient().n_qw, wet_plc.WetPLCClient().n_ql), (112, 19))
            self.assertEqual((wet_plc.WetPLCClient(release_hold=True).n_qw, wet_plc.WetPLCClient(release_hold=True).n_ql), (118, 21))
            self.assertEqual((wet_plc.WetPLCClient(planned_stop=True).n_qw, wet_plc.WetPLCClient(planned_stop=True).n_ql), (122, 21))

        class Fake:
            def __init__(self, n_qw=None):
                if n_qw:
                    self.n_qw, self.n_ql = n_qw, 21
                self.reads = []

            def read(self, address, count):
                self.reads.append((address, count))
                return [7] + [0] * (count - 1)
        for fake, want in ((Fake(), [(256, 112), (512, 76)]), (Fake(122), [(256, 122), (512, 84)])):
            plc_restart.wet_collect(fake, 7)
            self.assertEqual(fake.reads, want)


class Programs(unittest.TestCase):
    def test_committed_programs_inactive(self):
        dry = source('plc/dry_line/DryLineControl.st')
        self.assertIn('IF NOT Latched AND FALSE AND VPStopSeq[1] <> 0', dry)
        self.assertIn('PStopWetHeld : BOOL := TRUE;', dry)
        # revision R1: no NOT over an expression (STruC++ emits NOT(int), which g++ rejects)
        self.assertIn('IF CellFault <> 0 OR ((Mode <> 1 OR L.State <> 2 OR ResetNeeded) AND Mode <> 3) THEN', dry)
        for d in ('dry_line/DryLineControl.st', 'plant/PlantControl.st', 'plant_c2/PlantControl.st', 'plant_gc/PlantControl.st'):
            self.assertNotIn('OR NOT ((Mode', source(f'plc/{d}'), d)
        self.assertNotIn('AND TRUE AND VPStopSeq', dry)
        self.assertIsNone(json.loads(source('plc/dry_line/plan_constants.json'))['constants'].get('pstop_mode') == 'TRUE' or None)
        for d in ('plant', 'plant_c2', 'plant_gc'):
            text = source(f'plc/{d}/PlantControl.st')
            self.assertIn('    W_PHold := FALSE AND (PsState = 1 OR PsState = 2);', text, d)
            self.assertEqual(text.count('PStopHold := W_PHold, ReleaseHold := '), 2, d)
            self.assertIn('PStopWetHeld : BOOL := FALSE;', text, d)
            self.assertIn('W_PQOn AT %QW518 : UINT;', text)
            self.assertIn('W_PQHold AT %QW521 : UINT;', text)
            self.assertIn('IF Phase = 0 AND Tn >= StartS AND NOT Hold AND NOT PHold THEN', text)
            self.assertIn('IF Phase = 0 AND NOT PHold THEN', text)
            record = json.loads(source(f'plc/{d}/plan_constants.json')).get('w5_planned_stop')
            self.assertTrue(record is None or record.get('mode') is False, d)
        self.assertNotIn('PStopHold', source('plc/wet_line/WetLineControl.st'))

    def test_scan_named_arguments_in_declaration_order(self):
        # Revision R2: STruC++ passes a method's named arguments by position, so every Scan call must name its arguments in
        # the order of LineRecipe.Scan's VAR_INPUT declaration.
        import re
        import gen_plant_plc as c1
        import gen_plant_gc_plc as gc
        texts = {d: source(f'plc/{d}/PlantControl.st') for d in ('plant', 'plant_c2', 'plant_gc')}
        fbs, _, body, _ = c1.wet_parts(release_hold=True, planned_stop=True, head_quiet=gc.HEAD_QUIET)
        texts['variant'] = fbs + body
        for d, text in texts.items():
            block = re.search(r'METHOD PUBLIC Scan : BOOL\n    VAR_INPUT\n(.*?)    END_VAR', text, re.S).group(1)
            declared = [n.strip() for line in block.splitlines() for n in line.split(':')[0].split(',')]
            self.assertEqual(declared.index('PStopHold') + 1, declared.index('ReleaseHold'), d)
            calls = re.findall(r'W_L\d\.Scan\((.*?)\);', text, re.S)
            self.assertEqual(len(calls), 2, d)
            for call in calls:
                named = re.findall(r'(\w+) :=', call)
                # (the first argument is written W_Now := in these calls; it is matched by position like every other)
                self.assertEqual([x for x in named if x in declared], [x for x in declared if x in named], d)
                self.assertEqual(len(named), len(declared), d)

    def test_generator_opt_in(self):
        import gen_dry_plc as dry
        import gen_plant_plc as c1
        import gen_plant_gc_plc as gc
        m = json.loads((ROOT / 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1/manifest.json').read_text()) \
            if (ROOT / 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1/manifest.json').exists() else None
        off, on = c1.wet_parts(planned_stop=False), c1.wet_parts(planned_stop=True)
        self.assertEqual(off[0], on[0])  # the function blocks do not depend on the mode
        self.assertIn('    W_PHold := TRUE AND (PsState = 1 OR PsState = 2);', on[2])
        self.assertIn('      IF W_PHold AND NOT W_L1.DOpen AND TRUE THEN', on[2])
        q = c1.wet_parts(release_hold=True, planned_stop=True, head_quiet=gc.HEAD_QUIET)
        self.assertIn(f'      IF W_PHold AND NOT W_L1.DOpen AND {gc.HEAD_QUIET[0]} THEN', q[2])
        self.assertIn(f'      IF W_PHold AND NOT W_L2.DOpen AND {gc.HEAD_QUIET[1]} THEN', q[2])
        self.assertIn('W_GA1.State <> 2 AND W_GA1.State <> 4 AND (W_GA1.State <> 3 OR W_X[6] < 0.74775 + 1.0 + 0.25)', gc.HEAD_QUIET[0])
        self.assertIn('W_GB2.State <> 2 AND W_GB2.State <> 4 AND (W_GB2.State <> 3 OR W_X[14] < 0.74775 + 1.0 + 0.25)', gc.HEAD_QUIET[1])
        self.assertEqual({f'%{k}{a + c1.OFFSETS[k]}' for _, k, a in c1.PSTOP_WORDS}, {'%QW518', '%QW519', '%QW520', '%QW521'})
        with self.assertRaisesRegex(ValueError, 'anchor'):
            c1.planned_stop_body('nothing here', '', True)
        if m is None:
            self.skipTest('the R4 manifest (outputs/) is not linked here')
        text, c, _, _ = dry.assemble(m)
        self.assertEqual(c['pstop_mode'], 'FALSE')
        m2 = copy.deepcopy(m)
        m2['plan']['planned_stop'] = KEY
        text2, c2, _, _ = dry.assemble(m2)
        self.assertEqual((c2['pstop_mode'], c2['zone_ext_a'], c2['zone_ext_b']), ('TRUE', 9, 25))
        self.assertIn('IF NOT Latched AND TRUE AND VPStopSeq[1] <> 0', text2)
        self.assertIn('SPermit[9] := FALSE; SPermit[25] := FALSE;', text2)
        self.assertIn('IF TRUE THEN\n    PStopState_1 := INT_TO_UINT(PsState);', text2)

    def test_c2_refuses_the_key(self):
        import gen_plant_c2_plc as c2
        src = ROOT / 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1/manifest.json'
        if not src.exists():
            self.skipTest('the R4 manifest (outputs/) is not linked here')
        m = json.loads(src.read_text())
        m['plan']['planned_stop'] = KEY
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'm.json'
            p.write_text(json.dumps(m))
            before = source('plc/plant_c2/PlantControl.st')
            with mock.patch.object(sys, 'argv', ['gen_plant_c2_plc.py', '--manifest', str(p)]):
                with self.assertRaisesRegex(ValueError, 'does not take the planned stop'):
                    c2.main()
            self.assertEqual(source('plc/plant_c2/PlantControl.st'), before)

    def test_parity_variant_manifests(self):
        import check_s1_w5_planned_stop as chk
        self.assertEqual(chk.PARITY_KEY['declaration'], ps.DECLARATION)
        ps.check_config(chk.PARITY_KEY)
        src = ROOT / 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1'
        if not src.exists():
            self.skipTest('the R4 case (outputs/) is not linked here')
        v = chk.variant_manifest(src)
        base = json.loads((src / 'manifest.json').read_text())
        self.assertEqual({k for k in set(v) | set(base) if v.get(k) != base.get(k)}, {'plan', 's1_w5_parity_variant'})
        self.assertEqual({k for k in set(v['plan']) | set(base['plan']) if v['plan'].get(k) != base['plan'].get(k)}, {'planned_stop'})


if __name__ == '__main__':
    unittest.main()

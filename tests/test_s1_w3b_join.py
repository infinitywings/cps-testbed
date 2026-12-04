"""Goal 2 M1 W3b: per-batch join and release hold (docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md).

Unit level only: declared constants and plan key, S1 admission, the twin's cool -> release gate and planning heel, the
hold condition, the generated plant programs (default constant FALSE, gate-C opt-in), the appended register layout and
the worker's join rule and path checks. The PLC/twin parity of the hold runs in setup/check_s1_w3b_release_hold.py.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))

from sim.materialflow import release_hold as rh  # noqa: E402
from sim.materialflow import s1_campaign as s1  # noqa: E402
from sim.materialflow.dose_grant import DoseTwin  # noqa: E402
from sim.materialflow.recipe_plc import RecipePLC  # noqa: E402

V1 = 'configs/design/robot_packaging_native_line_hfix_s1_v1.json'
V2 = 'configs/design/robot_packaging_native_line_hfix_s1_v2.json'
EARLIER = ('robot_packaging_native_line_v1', 'robot_packaging_native_line_v2', 'robot_packaging_native_line_v3',
           'robot_packaging_native_line_dual_v1', 'robot_packaging_native_line_hfix_v1')


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def source(path):
    return (ROOT / path).read_text(encoding='utf-8')


def row(**over):
    r = {}
    for i in (1, 2):
        r.update({f'line[{i}].measuredMixMass': 2.0, f'line[{i}].measuredReactorMass': 15.0, f'line[{i}].measuredBufferMass': 0.3,
                  f'line[{i}].measuredFraction1': 0., f'line[{i}].measuredFraction2': 0., f'line[{i}].measuredReceiverMass': 1.5,
                  f'line[{i}].fillA.transferredMass': 0., f'line[{i}].fillB.transferredMass': 0.,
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


def cooled(plc, line=1, released=1):
    L = plc.lines[line - 1]
    L.step = 2 if released else 0
    L.phase, L.released, L.downstream_share, L.heel_share = 'cool', released, .3, .3
    return L


LINES = [('R1,CIP,R2', 2.0), ('R2,CIP,R1', 60.0)]


class Declaration(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(repr(rh.DRAINED_RECEIVER_KG), '1.99775')
        self.assertEqual(rh.DRAINED_RECEIVER_KG, 0.74775 + 1.0 + 0.25)
        self.assertEqual(rh.RECEIVER_LOW_KG, __import__('sim.materialflow.dose_grant', fromlist=['x']).RECEIVER_LOW_KG)
        self.assertEqual(rh.PLANNING_HEEL_KG, 1.75)
        self.assertEqual((rh.QW_ON, rh.QW_HOLD, rh.QW_HELD, rh.QW_EPISODES, rh.QL_HEEL, rh.N_QW, rh.N_QL), (111, 112, 114, 116, 19, 118, 21))
        self.assertTrue(source('docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md').count('## Design') == 1)

    def test_plan_key_is_exact(self):
        self.assertEqual(rh.check_config(dict(rh.KEY)), rh.KEY)
        for k in rh.KEY:
            bad = dict(rh.KEY)
            bad[k] = 'x' if isinstance(bad[k], str) else bad[k] + 0.25
            with self.assertRaises(ValueError):
                rh.check_config(bad)
        with self.assertRaises(ValueError):
            rh.check_config({**rh.KEY, 'extra': 1})

    def test_native_line_check(self):
        nl = load(V2)['native_line']
        self.assertEqual(rh.check_native_line(nl), rh.KEY)
        self.assertIsNone(rh.check_native_line({k: v for k, v in nl.items() if k not in ('join_rule', 'release_hold')}))
        with self.assertRaisesRegex(ValueError, 'both'):
            rh.check_native_line({k: v for k, v in nl.items() if k != 'release_hold'})
        with self.assertRaisesRegex(ValueError, 'both'):
            rh.check_native_line({k: v for k, v in nl.items() if k != 'join_rule'})
        with self.assertRaisesRegex(ValueError, 'gate-C'):
            rh.check_native_line({**nl, 'lane_heads': {'A': [1, 'A'], 'B': [1, 'B']}})


class Admission(unittest.TestCase):
    def test_v2_admitted_v1_refused(self):
        self.assertEqual(s1.SUPPORTED_JOIN_RULES, ('first_batch',))
        self.assertEqual(s1.check_batch_coupling(load(V2)), 'first_batch')
        with self.assertRaisesRegex(ValueError, 'per-batch join'):
            s1.check_batch_coupling(load(V1))
        for name in EARLIER:
            self.assertIsNone(s1.check_batch_coupling(load(f'configs/design/{name}.json')), name)

    def test_other_multi_batch_plans_refused(self):
        base = load(V2)
        cases = []
        p = copy.deepcopy(base); del p['native_line']['release_hold']; cases.append(p)
        p = copy.deepcopy(base); p['native_line']['join_rule'] = 'whole_programme'; cases.append(p)
        p = copy.deepcopy(base); p['native_line']['release_hold']['planning_heel_kg'] = 2.0; cases.append(p)
        p = copy.deepcopy(base); p['native_line']['lane_heads'] = {'A': [1, 'A'], 'B': [1, 'B']}; cases.append(p)
        for p in cases:
            with self.assertRaisesRegex(ValueError, 'per-batch join'):
                s1.check_batch_coupling(p)

    def test_v2_changes_only_the_w3b_keys(self):
        v1, v2 = load(V1), load(V2)
        self.assertEqual({k for k in set(v1) | set(v2) if v1.get(k) != v2.get(k)}, {'id', 'lineage', 'native_line', 's1_campaign'})
        a, b = v1['native_line'], v2['native_line']
        self.assertEqual({k for k in set(a) | set(b) if a.get(k) != b.get(k)}, {'basis', 'release_hold'})
        a, b = v1['s1_campaign'], v2['s1_campaign']
        self.assertEqual({k for k in set(a) | set(b) if a.get(k) != b.get(k)}, {'refusals_pending'})
        self.assertEqual(len(b['refusals_pending']), len(a['refusals_pending']) - 1)
        self.assertFalse(any('per-batch' in x for x in b['refusals_pending']))
        self.assertEqual(v2['native_line']['release_hold'], rh.KEY)
        self.assertEqual(s1.check_s1_plan(v2)['declaration'], s1.S1_DECLARATION)
        self.assertEqual(s1.horizon_caps(v2), (s1.S1_MAXIMUM_SIM_S, s1.S1_MAXIMUM_WALL_S))
        self.assertNotIn('declared, not implemented', v2['native_line']['basis'])


class Twin(unittest.TestCase):
    def scan(self, plc, r, current=None):
        cmd = plc.scan(100.0, r, current or payload())
        return cmd if cmd is not None else (current or payload())

    def test_default_twin_unchanged(self):
        plc = RecipePLC(LINES)
        self.assertFalse(plc.release_mode)
        self.assertIsNone(plc.release_hold)
        cooled(plc)
        self.scan(plc, row(**{'measuredReactorTemperature[1]': 300.0}))
        self.assertEqual(plc.lines[0].phase, 'release')
        self.assertFalse(any(e.get('event', '').startswith('release_hold') for e in plc.lines[0].log))

    def test_held_at_release_point_then_released(self):
        plc = RecipePLC(LINES, release_hold=rh.KEY)
        L = cooled(plc)
        plc.release_hold[1] = True
        cmd = self.scan(plc, row(**{'line[1].measuredReceiverMass': 8.0}))
        self.assertEqual(L.phase, 'cool')
        self.assertTrue(L.held_now)
        self.assertEqual(cmd['line1_cold_jacket'], 1.)
        self.assertEqual(cmd['line1_to_buffer'], 0.)
        self.assertEqual([e['event'] for e in L.log if 'event' in e], ['release_held'])
        cmd = self.scan(plc, row(**{'line[1].measuredReceiverMass': 8.0}), cmd)
        self.assertEqual(L.phase, 'cool')
        self.assertEqual(len([e for e in L.log if e.get('event') == 'release_held']), 1)
        plc.release_hold[1] = False
        self.scan(plc, row(**{'line[1].measuredReceiverMass': 1.5, 'line[1].measuredBufferMass': 0.3}), cmd)
        self.assertEqual(L.phase, 'release')
        self.assertFalse(L.held_now)
        self.assertEqual(L.held_episodes, 1)
        self.assertEqual(L.release_heel_kg, 0.3 + 1.5)
        self.assertEqual(L.log[-1]['to'], 'release')

    def test_unheld_release_records_heel_without_episode(self):
        plc = RecipePLC(LINES, release_hold=rh.KEY)
        L = cooled(plc, released=0)
        self.scan(plc, row())
        self.assertEqual((L.phase, L.held_episodes, L.release_heel_kg), ('release', 0, 0.3 + 1.5))

    def test_hold_waits_only_below_release_temperature(self):
        plc = RecipePLC(LINES, release_hold=rh.KEY)
        L = cooled(plc)
        plc.release_hold[1] = True
        self.scan(plc, row(**{'measuredReactorTemperature[1]': 320.0}))
        self.assertFalse(L.held_now)
        self.assertEqual(L.log, [])

    def test_planning_heel_for_later_batches(self):
        for released, want in ((0, 0.3 + 6.0), (1, rh.PLANNING_HEEL_KG)):
            plc = RecipePLC(LINES, release_hold=rh.KEY)
            L = plc.lines[0]
            L.phase, L.released, L.downstream_share, L.step = 'wait', released, .3, (2 if released else 0)
            self.scan(plc, row(**{'line[1].measuredReceiverMass': 6.0}))
            plan = next(e for e in L.log if e.get('event') == 'charge_plan')
            self.assertEqual(plan['downstream_heel_kg'], want)
            self.assertEqual(plan['measured_downstream_heel_kg'], 0.3 + 6.0)
            self.assertEqual(plan['heel_basis'], 'planning' if released else 'measured')
            r = 18.0 if released else 20.0
            share = .6 if released else .3
            B = r + 15.0 - 1.8 - 1.0
            self.assertEqual(plan['planned_batch_share'], share + (share - .3) * want / B)
        plc = RecipePLC(LINES)
        L = plc.lines[0]
        L.phase, L.released, L.downstream_share, L.step = 'wait', 1, .3, 2
        self.scan(plc, row(**{'line[1].measuredReceiverMass': 6.0}))
        plan = next(e for e in L.log if e.get('event') == 'charge_plan')
        self.assertEqual(plan['downstream_heel_kg'], 0.3 + 6.0)
        self.assertNotIn('heel_basis', plan)


class HoldCondition(unittest.TestCase):
    def setUp(self):
        self.plc = RecipePLC(LINES, release_hold=rh.KEY)
        self.dose = DoseTwin(rh.GATE_C_LANE_HEADS)
        for L in self.plc.lines:
            L.released = 1

    def hold(self, **over):
        rh.update(self.plc, self.dose, rh.GATE_C_LANE_HEADS, row(**over))
        return dict(self.plc.release_hold)

    def test_drained_releases(self):
        self.assertEqual(self.hold(), {1: False, 2: False})

    def test_receiver_at_threshold_holds(self):
        self.assertEqual(self.hold(**{'line[1].measuredReceiverMass': rh.DRAINED_RECEIVER_KG}), {1: True, 2: False})
        self.assertEqual(self.hold(**{'line[2].measuredReceiverMass': 1.9977499}), {1: False, 2: False})

    def test_head_states(self):
        for state, held in ((1, False), (2, True), (3, False), (4, True)):
            self.dose.lanes['B'].state = state
            self.assertEqual(self.hold(), {1: False, 2: held}, state)

    def test_open_discharge_holds(self):
        self.plc.discharge[1]['open'] = True
        self.assertEqual(self.hold(), {1: True, 2: False})

    def test_first_batch_never_held(self):
        self.plc.lines[0].released = 0
        self.assertEqual(self.hold(**{'line[1].measuredReceiverMass': 9.0}), {1: False, 2: False})

    def test_image_and_compare(self):
        L = self.plc.lines[0]
        L.held_now, L.held_episodes, L.release_heel_kg = True, 2, 1.8
        self.plc.release_hold = {1: True, 2: False}
        want = rh.image(self.plc)
        self.assertEqual(want, {'on': 1, 'hold': [1, 0], 'held': [1, 0], 'episodes': [2, 0], 'heel_q': [int(1.8 * 2 ** 40), 0]})
        qw, ql = [0] * 118, [0] * 21
        qw[111], qw[112], qw[114], qw[116], ql[19] = 1, 1, 1, 2, want['heel_q'][0] + 1
        self.assertEqual(rh.compare(rh.decode(qw, ql), want), {})
        qw[115] = 1
        self.assertEqual(set(rh.compare(rh.decode(qw, ql), want)), {'release_hold.held[1]'})
        self.assertTrue(rh.zero(rh.decode([0] * 118, [0] * 21)))

    def test_changeover_share(self):
        self.assertAlmostEqual(rh.changeover_share(.6, .3, 16.0, 1.75, 1.75), .6, places=15)
        dev = rh.changeover_share(.6, .3, 16.0, 1.75, 1.0) - .6
        self.assertAlmostEqual(dev, .3 * .75 / 17.0, places=12)
        self.assertLess(abs(rh.changeover_share(.3, .6, 15.8, 1.75, 2.5) - .3), .03)


class Programs(unittest.TestCase):
    def test_default_programs_compile_the_hold_off(self):
        for d in ('plant', 'plant_c2', 'plant_gc'):
            text = source(f'plc/{d}/PlantControl.st')
            self.assertEqual(text.count('ReleaseHoldMode := FALSE'), 2, d)
            self.assertIn('    W_RHold1 := FALSE;  (* W3b', text)
            self.assertIn('  IF FALSE THEN  (* W3b release hold: appended words', text)
            self.assertNotIn('W_RDrained1', text)
            self.assertIn('W_RQOn AT %QW511 : UINT;', text)
            self.assertIn('W_RQHeel2 AT %QL220 : LINT;', text)
            record = json.loads(source(f'plc/{d}/plan_constants.json'))['w3b_release_hold']
            self.assertTrue(record is None or record['mode'] is False, d)
        self.assertNotIn('ReleaseHold', source('plc/wet_line/WetLineControl.st'))

    def test_generator_opt_in(self):
        import gen_plant_plc as c1
        import gen_plant_gc_plc as gc
        off, on = c1.wet_parts(False), c1.wet_parts(True)
        self.assertEqual(off[0], on[0])
        self.assertEqual(off[2].count('ReleaseHoldMode := FALSE'), 2)
        self.assertEqual(on[2].count('ReleaseHoldMode := TRUE'), 2)
        self.assertEqual(on[2].count(c1.RELEASE_HOLD_OFF), 1)
        self.assertIn('  IF TRUE THEN  (* W3b', on[2])
        self.assertIn('W_GA1.State <> 2 AND W_GA1.State <> 4 AND W_X[6] < 0.74775 + 1.0 + 0.25', gc.RELEASE_HOLD)
        self.assertIn('W_GB2.State <> 2 AND W_GB2.State <> 4 AND W_X[14] < 0.74775 + 1.0 + 0.25', gc.RELEASE_HOLD)
        self.assertEqual([n for n, _, _ in c1.RELEASE_HOLD_WORDS][:1], ['RQOn'])
        self.assertEqual({f'%{k}{a + c1.OFFSETS[k]}' for _, k, a in c1.RELEASE_HOLD_WORDS},
                         {'%QW511', '%QW512', '%QW513', '%QW514', '%QW515', '%QW516', '%QW517', '%QL219', '%QL220'})

    def test_register_sizes(self):
        b = source('setup/build_plant_plc.py')
        # S1 W5 appended the planned-stop words: wet N_QW 118 -> 122 (QW518..521), dry N_QW 366 -> 372 (QW366..371)
        self.assertIn('"N_QW": 122, "N_QL": 21, "IW_OFF": 600', b)
        # W4 (merged in parallel) appended dry words: N_QW 313 -> 366; still below the wet offset 400
        self.assertIn('"N_QW": 372, "N_QL": 162', b)
        from sim.materialflow import wet_plc
        self.assertEqual((wet_plc.N_QW, wet_plc.N_QL), (112, 19))  # the standalone wet PLC and every earlier client
        with mock.patch('socket.create_connection'):
            self.assertEqual((wet_plc.WetPLCClient().n_qw, wet_plc.WetPLCClient().n_ql), (112, 19))
            self.assertEqual((wet_plc.WetPLCClient(release_hold=True).n_qw, wet_plc.WetPLCClient(release_hold=True).n_ql), (118, 21))


class Worker(unittest.TestCase):
    def cfg(self, **over):
        nl = load(V2)['native_line']
        c = {'lines': nl['lines'], 'lane_heads': nl['lane_heads'], 'steady_local': nl['steady_local'],
             'join_receiver_kg': nl['join_receiver_kg'], 'join_rule': nl['join_rule'], 'release_hold': nl['release_hold'],
             'wet_plc_port': 15206, 'dose_grant': True}
        c.update(over)
        return {k: v for k, v in c.items() if v is not None}

    def test_paths(self):
        from sim.materialflow.native_line_worker import NativeLine
        n = NativeLine()
        n.configure(self.cfg())
        self.assertTrue(n.release_mode)
        with self.assertRaisesRegex(ValueError, 'dose_grant are required'):
            NativeLine().configure(self.cfg(dose_grant=None))
        with self.assertRaisesRegex(ValueError, 'wet-only'):
            NativeLine().configure(self.cfg(python_grant=True))
        n = NativeLine()
        n.configure(self.cfg(python_grant=True, wet_plc_port=None, dose_grant=None))
        self.assertTrue(n.python_grant)
        with self.assertRaisesRegex(ValueError, 'both'):
            NativeLine().configure(self.cfg(release_hold=None))
        n = NativeLine()
        n.configure(self.cfg(release_hold=None, join_rule=None))
        self.assertFalse(n.release_mode)

    def test_first_batch_join(self):
        from sim.materialflow.native_line_worker import NativeLine
        n = NativeLine()
        n.cfg = self.cfg()
        n.configure(n.cfg)
        n.plc = RecipePLC(LINES, release_hold=rh.KEY)
        n.row = row(**{'line[1].measuredReceiverMass': 7.0, 'line[2].measuredReceiverMass': 6.5})
        self.assertFalse(n.joinable())
        n.plc.lines[0].released = 1
        self.assertFalse(n.joinable())
        n.plc.lines[1].released = 1
        self.assertTrue(n.joinable())
        n.plc.discharge[2]['open'] = True
        self.assertFalse(n.joinable())
        n.plc.discharge[2]['open'] = False
        n.row['line[2].measuredReceiverMass'] = 5.9
        self.assertFalse(n.joinable())
        n.join_rule = None  # the default rule still waits for the whole programme
        n.row['line[2].measuredReceiverMass'] = 6.5
        self.assertFalse(n.joinable())

    def test_order_and_bridge(self):
        w = source('sim/materialflow/native_line_worker.py')
        i, j = w.index('rh.update(self.plc,self.dose,self.lane_heads,quantized)'), w.index('scanned=self.plc.scan(self.tick*self.dt,quantized,self.payload)')
        self.assertLess(i, j)
        k = w.index('self.dose.scan(self.tick,self.plc,quantized,self.request)')
        self.assertLess(j, k)
        g = w[w.index('def grant_scan'):w.index('def wet_scan')]
        self.assertLess(g.index('rh.update'), g.index('self.plc.scan'))
        self.assertLess(g.index('self.plc.scan'), g.index('self.dose.scan'))
        b = source('sim/materialflow/native_line_bridge.py')
        self.assertIn("for key in ('join_rule','release_hold'):\n            if key in cfg:payload[key]=cfg[key]", b)
        self.assertNotIn('python_grant', b)


if __name__ == '__main__':
    unittest.main()

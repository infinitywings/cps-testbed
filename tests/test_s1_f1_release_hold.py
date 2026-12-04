"""F1-RH: F1 admission of release-hold plans (docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md).

Unit level only: the driver's mode check (s1_campaign.check_f1_mode), M1e-a revision 9 unchanged for plans without the
hold, the controller-log and plan checks of the F1-RH reader, the runner's hold flags and paced filling
(sim/materialflow/f1_release_hold.py), and the reader end to end on a synthetic case. The F1-RH run itself is a native
run (setup/launch_f1rh_20261204.ps1).
"""
from __future__ import annotations

import contextlib
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))

from sim.materialflow import f1_release_hold as frh  # noqa: E402
from sim.materialflow import release_hold as rh  # noqa: E402
from sim.materialflow import s1_campaign as s1  # noqa: E402
from sim.materialflow.fill_sequencer import FillSequencer  # noqa: E402
from sim.materialflow.recipe_plc import RecipePLC  # noqa: E402

V2 = 'configs/design/robot_packaging_native_line_hfix_s1_v2.json'
DEV1 = 'configs/design/robot_packaging_native_line_hfix_s1_dev1.json'
RECIPE = 'sim/materialflow/recipe_plc.py'
DC1_RECIPE_SHA = 'ca11e0acf7f4c1bac9c74fc56e27efbe4a4e990131582e0b4dce866def6d9b2d'  # DC1 v1 plan.json, pre-W3b


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def lf_sha(path):
    return hashlib.sha256((ROOT / path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def dc1_plan():
    """DC1 v1's plan.json fields the admission reads (outputs are not in the repository)."""
    return {'n_lines': 2, 'lines': [{'program': 'R1,CIP,R2', 'start_s': 2.0}, {'program': 'R2,CIP,R1', 'start_s': 60.0}],
            'cip': True, 'filling': True, 'purge': True, 'steady_local': 'SLT-HFIX',
            'build': '/mnt/c/x/outputs/rq_hfix_20261130/dual_build_v1',
            'source_sha256': {RECIPE: DC1_RECIPE_SHA}}


def f1rh_plan():
    """The plan.json setup/run_native_recipe.py writes for F1-RH v1 (sources hashed from this checkout)."""
    p = dc1_plan()
    p.update(release_hold=dict(rh.KEY), f1_declaration=s1.F1_RELEASE_HOLD_DECLARATION,
             filling_pace={'period_s': 450.0, 'hold_dwell_s': 30.0}, horizon_s=7150.0,
             source_sha256={n: lf_sha(n) for n in s1.F1_PINNED_SOURCES})
    return p


def f1rh_gate(**over):
    g = {'declaration': s1.F1_RELEASE_HOLD_DECLARATION, 'release_hold_gate_passed': True, 'filling_gate_passed': True,
         'inputs_unchanged': True, 'release_hold': dict(rh.KEY)}
    g.update(over)
    return g


def good_log():
    """A controller log of the shape RecipePLC writes in release mode, both lines held once at their second batch."""
    log = []
    for i, (t_hold, t_rel) in ((1, (5678.7, 5871.2)), (2, (5758.3, 5944.0))):
        log += [{'time_s': 2.0, 'line': i, 'step': 0, 'event': 'charge_plan', 'planned_batch_share': .32,
                 'downstream_heel_kg': 2.0, 'heel_basis': 'measured', 'measured_downstream_heel_kg': 2.0},
                {'time_s': 2254.0, 'line': i, 'step': 0, 'from': 'cool', 'to': 'release'},
                {'time_s': 3420.3, 'line': i, 'step': 2, 'event': 'charge_plan', 'planned_batch_share': .633,
                 'downstream_heel_kg': 1.75, 'heel_basis': 'planning', 'measured_downstream_heel_kg': 17.9},
                {'time_s': t_hold, 'line': i, 'step': 2, 'event': 'release_held', 'receiver_kg': 5.1, 'buffer_kg': .49},
                {'time_s': t_rel, 'line': i, 'step': 2, 'event': 'release_hold_released', 'receiver_kg': 1.62, 'buffer_kg': .49},
                {'time_s': t_rel, 'line': i, 'step': 2, 'from': 'cool', 'to': 'release'}]
    return log


class ModeCheck(unittest.TestCase):
    def test_plan_without_hold_and_f1_without_hold_is_unchanged(self):
        self.assertIsNone(s1.check_f1_mode(load(DEV1), dc1_plan(), {'filling_gate_passed': True}))

    def test_plan_without_hold_refuses_an_f1rh_run(self):
        with self.assertRaisesRegex(ValueError, 'needs an F1 run without it'):
            s1.check_f1_mode(load(DEV1), f1rh_plan(), f1rh_gate())

    def test_s1_v2_with_dc1_is_refused_naming_f1rh(self):
        with self.assertRaisesRegex(ValueError, 'F1-RH'):
            s1.check_f1_mode(load(V2), dc1_plan(), {'filling_gate_passed': True, 'inputs_unchanged': True})

    def test_s1_v2_with_passed_f1rh_gate_is_admitted(self):
        self.assertEqual(s1.check_f1_mode(load(V2), f1rh_plan(), f1rh_gate()), rh.KEY)

    def test_s1_v2_refusals(self):
        plan = load(V2)
        other_key = f1rh_plan()
        other_key['release_hold']['planning_heel_kg'] = 2.0
        other_lines = f1rh_plan()
        other_lines['lines'][1]['start_s'] = 120.0
        cases = [(other_key, f1rh_gate(), 'other values'),
                 (other_lines, f1rh_gate(), 'other lines'),
                 (f1rh_plan(), f1rh_gate(release_hold_gate_passed=False), 'passed F1-RH gate'),
                 (f1rh_plan(), {k: v for k, v in f1rh_gate().items() if k != 'release_hold_gate_passed'}, 'passed F1-RH gate'),
                 (f1rh_plan(), f1rh_gate(declaration='docs/other.md#x'), 'passed F1-RH gate'),
                 (f1rh_plan(), f1rh_gate(release_hold={**rh.KEY, 'hold_point': 'charge'}), 'another release-hold key')]
        for f1_plan, gate, msg in cases:
            with self.subTest(msg=msg), self.assertRaisesRegex(ValueError, msg):
                s1.check_f1_mode(plan, f1_plan, gate)

    def test_driver_calls_the_mode_check_before_the_source_pins(self):
        text = (ROOT / 'sim/materialflow/native_robot_cycle.py').read_text(encoding='utf-8')
        mode = text.index('s1_campaign.check_f1_mode(plan,f1_plan,line_gate)')
        self.assertLess(text.index("admitted_build(plan,ROOT,f1_plan['build'])"), mode)
        self.assertLess(mode, text.index('s1_campaign.f1_source_matches(plan'))


class Revision9Unchanged(unittest.TestCase):
    def test_declared_successor_is_this_recipe_plc(self):
        # revision 9 (W3b's bytes) and revision 9a (W5's bytes); the current file is the latest successor
        self.assertEqual(s1.F1_SOURCE_SUCCESSORS, {RECIPE: ('13282c43bbc1e8b0bf6b9d5f4c6fc0988a8fa2e25fda4abd11610b2aa07bc15a',
                                                            '0f329a7c590e1558f02e5e5b4bfc1c1fce263c6eb2aa28db6e5e9054a23d0105')})
        self.assertTrue(s1.source_matches(ROOT / RECIPE, s1.F1_SOURCE_SUCCESSORS[RECIPE][-1]))

    def test_successor_admitted_only_without_hold(self):
        self.assertTrue(s1.f1_source_matches(load(DEV1), ROOT / RECIPE, RECIPE, DC1_RECIPE_SHA))
        self.assertFalse(s1.f1_source_matches(load(V2), ROOT / RECIPE, RECIPE, DC1_RECIPE_SHA))
        stop = {**load(DEV1), 'planned_stop': {'stop_at_s': 5400}}  # revision 9a: a planned-stop plan is refused too
        self.assertFalse(s1.f1_source_matches(stop, ROOT / RECIPE, RECIPE, DC1_RECIPE_SHA))

    def test_hold_plan_needs_recorded_bytes(self):
        self.assertTrue(s1.f1_source_matches(load(V2), ROOT / RECIPE, RECIPE, lf_sha(RECIPE)))

    def test_pinned_sources_are_the_drivers(self):
        text = (ROOT / 'sim/materialflow/native_robot_cycle.py').read_text(encoding='utf-8')
        self.assertIn("for name in ('sim/materialflow/line_channels.py','sim/materialflow/recipe_plc.py','sim/processnet/native_io.py'):", text)
        self.assertEqual(s1.F1_PINNED_SOURCES, ('sim/materialflow/line_channels.py', RECIPE, 'sim/processnet/native_io.py'))


class LogEvidence(unittest.TestCase):
    def test_good_log(self):
        evidence, problems = s1.f1_release_hold_log(f1rh_plan(), good_log())
        self.assertEqual(problems, [])
        self.assertEqual(evidence[1][0]['step'], 2)
        self.assertEqual(evidence[1][0]['held_s'], 5678.7)
        self.assertAlmostEqual(evidence[2][0]['held_duration_s'], 185.7)

    def mutate(self, fn):
        log = copy.deepcopy(good_log())
        fn(log)
        return s1.f1_release_hold_log(f1rh_plan(), log)[1]

    def test_problems(self):
        def drop(event, line):
            return lambda log: log.remove(next(e for e in log if e.get('event') == event and e['line'] == line))

        def edit(event, line, **kw):
            return lambda log: next(e for e in log if e.get('event') == event and e['line'] == line).update(kw)

        def first_held(log):
            log.append({'time_s': 2254.0, 'line': 1, 'step': 0, 'event': 'release_held', 'receiver_kg': 3.})

        def late_transition(log):
            next(e for e in log if e.get('to') == 'release' and e['line'] == 2 and e['step'] == 2)['time_s'] = 6000.

        cases = [(drop('release_held', 1), 'line 1 step 2: 0 release_held'),
                 (drop('release_hold_released', 2), 'line 2 step 2: 1 release_held and 0'),
                 (first_held, 'the first batch was held'),
                 (edit('release_hold_released', 1, receiver_kg=2.5), 'not below'),
                 (edit('release_hold_released', 1, time_s=5000.), 'not after held'),
                 (late_transition, 'not at the hold release'),
                 (edit('charge_plan', 1, heel_basis='planning'), 'measured heel'),
                 (lambda log: log.__setitem__(slice(None), [e for e in log if not (e.get('event') == 'charge_plan' and e['step'] == 2 and e['line'] == 2)]),
                  'planning heel')]
        for fn, msg in cases:
            with self.subTest(msg=msg):
                self.assertTrue(any(msg in p for p in self.mutate(fn)), self.mutate(fn))

    def test_single_batch_programme_cannot_show_the_hold(self):
        p = f1rh_plan()
        p['lines'] = [{'program': 'R1', 'start_s': 2.0}, {'program': 'R2', 'start_s': 60.0}]
        self.assertIn('line 1: no batch after the first, so the hold cannot be shown', s1.f1_release_hold_log(p, [])[1])


class PlanCheck(unittest.TestCase):
    def test_f1rh_v1_plan_matches_s1_v2(self):
        self.assertEqual(s1.check_f1_release_hold_plan(load(V2), f1rh_plan()), [])

    def test_mismatches(self):
        cases = [('release_hold', None, 'release_hold'), ('build', '/x/outputs/rq_hfix_20261204/dual_build_v2', 'admitted build'),
                 ('steady_local', 'SLT', 'steady_local'), ('purge', False, 'purge'), ('filling_pace', None, 'filling_pace'),
                 ('lines', [{'program': 'R1,CIP,R2', 'start_s': 2.0}], 'lines')]
        for key, value, msg in cases:
            p = f1rh_plan()
            p[key] = value
            with self.subTest(key=key):
                self.assertTrue(any(msg in x for x in s1.check_f1_release_hold_plan(load(V2), p)))


class FakeDose:
    def __init__(self, states):
        self.lanes = {k: type('Lane', (), {'state': v})() for k, v in states.items()}


class HoldFlags(unittest.TestCase):
    STATE = {'index': 1, 'wait': 1, 'fill': 2, 'tail': 4}

    def test_equals_w3b_condition_with_both_heads_of_each_line(self):
        heads = {'A1': (1, 'A'), 'B1': (1, 'B'), 'A2': (2, 'A'), 'B2': (2, 'B')}
        for released in (0, 1):
            for lane_state in ('index', 'wait', 'fill', 'tail'):
                for discharge in (False, True):
                    for receiver in (1.99, 1.99775, 2.5):
                        mine = RecipePLC([('R1,CIP,R2', 2.), ('R2,CIP,R1', 60.)], release_hold=rh.KEY)
                        ref = RecipePLC([('R1,CIP,R2', 2.), ('R2,CIP,R1', 60.)], release_hold=rh.KEY)
                        fillers = [FillSequencer(1), FillSequencer(2)]
                        fillers[0].lanes['b']['state'] = lane_state
                        for p in (mine, ref):
                            p.lines[0].released = p.lines[1].released = released
                            p.discharge[1]['open'] = discharge
                        row = {'line[1].measuredReceiverMass': receiver, 'line[2].measuredReceiverMass': receiver}
                        frh.hold_flags(mine, fillers, row)
                        dose = FakeDose({'A1': 1, 'B1': self.STATE[lane_state], 'A2': 1, 'B2': 1})
                        rh.update(ref, dose, heads, row)
                        self.assertEqual(mine.release_hold, ref.release_hold, (released, lane_state, discharge, receiver))

    def test_runner_wiring_is_opt_in(self):
        text = (ROOT / 'setup/run_native_recipe.py').read_text(encoding='utf-8')
        self.assertIn('if plc.release_mode:f1_release_hold.hold_flags(plc,fillers,seen)', text)
        self.assertIn('for f in fillers:plc.downstream_hold[f.line]=plc.lines[f.line-1].released>0 and not line_drained(f)', text)
        self.assertIn("and (pacer is None or pacer.allow(tick*.1,f))", text)
        self.assertIn("release_hold=plan.get('release_hold')", text)
        self.assertFalse(RecipePLC([('R1', 2.)], release_hold=None).release_mode)


class Pacer(unittest.TestCase):
    def line(self, n, held=False, episodes=0):
        return type('L', (), {'line': n, 'held_now': held, 'held_episodes': episodes})()

    def filler(self, n, opens):
        f = FillSequencer(n)
        f.log = [{'time_s': t, 'line': n, 'lane': 'A', 'event': 'open'} for t in opens] + [{'time_s': 1., 'event': 'close'}]
        return f

    def test_period_until_held_for_the_dwell(self):
        p = frh.FillPacer(450., 30.)
        f = self.filler(1, [2802.3])
        self.assertTrue(p.allow(100., self.filler(1, [])))
        self.assertFalse(p.allow(3252.2, f))
        self.assertTrue(p.allow(3252.3, f))
        plc = type('P', (), {'lines': [self.line(1, held=True)]})()
        p.update(5678.7, plc)
        self.assertFalse(p.allow(5700., self.filler(1, [5600.])))
        p.update(5708.7, plc)
        self.assertTrue(p.allow(5708.8, self.filler(1, [5700.])))
        plc.lines[0].held_now = False
        p.update(5800., plc)
        self.assertTrue(p.allow(5801., self.filler(1, [5800.])), 'unpaced for the rest of the run')

    def test_episode_releases_the_pacing(self):
        p = frh.FillPacer(450., 30.)
        p.update(6000., type('P', (), {'lines': [self.line(2, episodes=1)]})())
        self.assertTrue(p.allow(6001., self.filler(2, [6000.])))

    def test_declared_values(self):
        self.assertEqual(frh.FillPacer(450, 30).describe(), {'period_s': 450.0, 'hold_dwell_s': 30.0})
        with self.assertRaises(ValueError):
            frh.FillPacer(0, 30)


class Reader(unittest.TestCase):
    """setup/audit_f1_release_hold.py on a synthetic case, then its gate through the driver's mode check."""

    def write_case(self, d, held_transfer=0.):
        case = d / 'case'
        case.mkdir()
        plan = f1rh_plan()
        (case / 'plan.json').write_text(json.dumps(plan))
        log = good_log()
        (case / 'result.json').write_text(json.dumps({'controller_log': log, 'release_hold': {'1': {'held_episodes': 1}}}))
        with (case / 'line_res.csv').open('w', newline='') as s:
            w = csv.writer(s)
            w.writerow(['time', 'line[1].toBuffer.transferredMass', 'x', 'line[2].toBuffer.transferredMass'])
            for t in (5600., 5678.7, 5700., 5871.2, 5900., 5944.0, 6000.):
                w.writerow([t, 20. + (held_transfer if 5700. <= t else 0.) + (.5 if t > 5871.2 else 0.), 0, 18. + (.5 if t > 5944. else 0.)])
        rb = d / 'readback.json'
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        rb.write_text(json.dumps({'filling_gate_passed': True, 'inputs_unchanged': True,
                                  'input_sha256': {(case / 'result.json').as_posix(): sha(case / 'result.json'),
                                                   (case / 'line_res.csv').as_posix(): sha(case / 'line_res.csv')},
                                  'packages': [{'line': 1, 'lane': 'A', 'start_s': 6400., 'stock_share': .58, 'passed': True}]}))
        return case, rb

    def run_reader(self, case, rb, out):
        import audit_f1_release_hold as reader
        argv = ['x', '--case', case.as_posix(), '--readback', rb.as_posix(), '--plan', V2, '--output', str(out)]
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
            reader.main()
        return json.loads((out / 'gate.json').read_text())

    def test_passing_case_admits_s1_v2(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            case, rb = self.write_case(d)
            gate = self.run_reader(case, rb, d / 'audit')
            self.assertTrue(gate['release_hold_gate_passed'], gate['problems'])
            self.assertEqual(gate['lines']['1'][0]['reactor_to_buffer_while_held_kg'], 0.)
            self.assertEqual(gate['report_only']['first_package_after_changeover'][0]['recipe'], 'R2')
            self.assertEqual(next(Path(k).parent for k in gate['input_sha256'] if k.endswith('result.json')), case)
            self.assertEqual(s1.check_f1_mode(load(V2), json.loads((case / 'plan.json').read_text()), gate), rh.KEY)

    def test_transfer_while_held_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            case, rb = self.write_case(d, held_transfer=.01)
            gate = self.run_reader(case, rb, d / 'audit')
            self.assertFalse(gate['checks']['no_reactor_to_buffer_while_held'])
            self.assertFalse(gate['release_hold_gate_passed'])
            with self.assertRaisesRegex(ValueError, 'passed F1-RH gate'):
                s1.check_f1_mode(load(V2), json.loads((case / 'plan.json').read_text()), gate)

    def test_changed_case_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            case, rb = self.write_case(d)
            with (case / 'line_res.csv').open('a', newline='') as s:
                s.write('6100,20.5,0,18.5\n')
            gate = self.run_reader(case, rb, d / 'audit')
            self.assertFalse(gate['inputs_unchanged'])
            self.assertFalse(gate['release_hold_gate_passed'])


if __name__ == '__main__':
    unittest.main()

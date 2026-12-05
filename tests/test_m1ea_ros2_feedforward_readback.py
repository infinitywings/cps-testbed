"""D3 criterion 4' (docs/scenarios/S1_M1EA_D3_FEEDFORWARD_20261205_EN.md section 8): the pre-step velocity-target
readback is diagnostic only, and the reader judges it. Offline: the adapter methods run against a fake articulation."""
import ast
import gzip
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from setup import diag_d3_feedforward as diag

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'sim/materialflow/native_robot_loading.py'


def adapter_methods(*names):
    """The named NativeRobotLoading methods, compiled on their own (the module itself needs Isaac Sim)."""
    tree = ast.parse(ADAPTER.read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NativeRobotLoading')
    funcs = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = {'np': np, 'json': json}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(ADAPTER), 'exec'), ns)
    return [ns[n] for n in names]


class Targets:
    def __init__(self, a):self.a = np.array(a, dtype=np.float32)
    def numpy(self):return self.a


class FakeArticulation:
    """Holds the velocity targets as float32, as the PhysX tensor view does, and logs every call."""
    def __init__(self, n):self.targets = np.zeros((1, n), np.float32);self.calls = []
    def set_dof_velocity_targets(self, v):self.calls.append(('set', np.array(v)));self.targets = np.array(v, np.float32)
    def get_dof_velocity_targets(self):self.calls.append(('get', None));return Targets(self.targets)


class Adapter:
    def __init__(self):
        self.names = ['shoulder_pan_joint', 'shoulder_lift_joint', 'elbow_joint', 'wrist_1_joint', 'wrist_2_joint', 'wrist_3_joint', 'jaw_minus', 'jaw_plus']
        self.idx = [0, 1, 2, 3, 4, 5];self.robot = FakeArticulation(8);self.dt = 1 / 120;self.freeze_target = None
        self.motion = {'token': 'U_DEPART:7', 'path': [[0.] * 6, [.4, -.3, .2, .1, 0., -.5]], 'frames': 240}
        self.ros2_start = 1000;self.ros2_sent = 'U_DEPART:7';self.ff_last = None;self.ff_trace = None


class PreStepReadback(unittest.TestCase):
    feedforward, record = map(staticmethod, adapter_methods('_ros2_feedforward', '_ros2_feedforward_record'))

    def test_reads_back_right_after_setting_and_sets_nothing_else(self):
        a = Adapter();self.feedforward(a, 1121)
        self.assertEqual([c[0] for c in a.robot.calls], ['set', 'get'])
        from sim.materialflow.arm_feedforward import ros2_velocity_feedforward
        _, rate = ros2_velocity_feedforward(a.motion, 1000, 'U_DEPART:7', False, 1121, a.dt, 6)
        sent = a.robot.calls[0][1];np.testing.assert_array_equal(sent[0, :6], rate);np.testing.assert_array_equal(sent[0, 6:], 0)
        self.assertEqual(a.ff_last['command'], [float(x) for x in rate])
        self.assertLessEqual(np.abs(np.array(a.ff_last['velocity_target_pre_step']) - rate).max(), 1e-6)

    def test_command_is_the_revision_14_command_whether_or_not_it_is_read(self):
        # the read changes nothing the drive receives: the set call is the same as without it
        a = Adapter();b = Adapter();self.feedforward(a, 1121)
        b.robot.get_dof_velocity_targets = lambda: (_ for _ in ()).throw(AssertionError('not expected'))
        with self.assertRaises(AssertionError):self.feedforward(b, 1121)
        np.testing.assert_array_equal(a.robot.calls[0][1], b.robot.calls[0][1])

    def test_record_keeps_both_readbacks(self):
        a = Adapter()
        with tempfile.TemporaryDirectory() as d:
            a.output = Path(d);self.feedforward(a, 1121)
            a.robot.targets[:] = 0  # the hardware interface's post-step write replaces the targets (criterion 4)
            self.record(a, 1121, [0.] * 8);a.ff_trace.close()
            r = json.loads(gzip.open(Path(d) / 'ros2_velocity_feedforward.jsonl.gz', 'rt').readline())
        self.assertEqual(r['velocity_target'], [0.] * 6)
        self.assertEqual(r['velocity_target_pre_step'], a.ff_last['velocity_target_pre_step'])
        self.assertGreater(max(map(abs, r['command'])), 0)

    def test_record_without_a_command_this_frame(self):
        a = Adapter()
        with tempfile.TemporaryDirectory() as d:
            a.output = Path(d);self.record(a, 5, [0.] * 8);a.ff_trace.close()
            r = json.loads(gzip.open(Path(d) / 'ros2_velocity_feedforward.jsonl.gz', 'rt').readline())
        self.assertIsNone(r['command']);self.assertIsNone(r['velocity_target_pre_step'])


class Reader(unittest.TestCase):
    def write(self, folder, recs):
        with gzip.open(folder / 'ros2_velocity_feedforward.jsonl.gz', 'wt', encoding='utf-8') as s:
            for r in recs:s.write(json.dumps(r) + '\n')

    def test_pre_step_error_motions_and_post_step_error(self):
        recs = [{'frame': 1, 'token': 'HOME:startup', 'command': [0., 0.], 'velocity_target': [0., 0.], 'velocity_target_pre_step': [0., 0.]},
                {'frame': 2, 'token': 'U_DEPART:7', 'command': [.5, -1.], 'velocity_target': [0., 0.], 'velocity_target_pre_step': [.5, -1. + 3e-7]},
                {'frame': 3, 'token': None, 'command': None, 'velocity_target': [0., 0.], 'velocity_target_pre_step': None}]
        with tempfile.TemporaryDirectory() as d:
            self.write(Path(d), recs);out = diag.feedforward(Path(d))
        self.assertEqual(out['frames'], 3);self.assertEqual(out['frames_without_command'], 1)
        self.assertEqual(out['maximum_readback_minus_command_rad_s'], 1.0)
        self.assertAlmostEqual(out['maximum_pre_step_readback_minus_command_rad_s'], 3e-7, places=12)
        self.assertEqual(out['frames_without_pre_step_readback'], 0)
        self.assertEqual(out['motions'], 2);self.assertEqual(out['motions_with_zero_command'], ['HOME:startup'])

    def test_older_records_have_no_pre_step_verdict(self):
        recs = [{'frame': 1, 'token': 'U_DEPART:7', 'command': [.5], 'velocity_target': [0.]}]
        with tempfile.TemporaryDirectory() as d:
            self.write(Path(d), recs);out = diag.feedforward(Path(d))
        self.assertIsNone(out['maximum_pre_step_readback_minus_command_rad_s']);self.assertEqual(out['frames_without_pre_step_readback'], 1)


if __name__ == '__main__':
    unittest.main()

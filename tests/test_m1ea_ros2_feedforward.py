"""Goal 2 M1e-a revision 14: opt-in ROS 2 arm velocity feedforward (docs/scenarios/S1_M1EA_D3_FEEDFORWARD_20261205_EN.md)."""
import hashlib
from pathlib import Path
import unittest

import numpy as np

from sim.materialflow import arm_feedforward as ff
from sim.materialflow import ros2_arm

ROOT = Path(__file__).resolve().parents[1]
source = lambda name: (ROOT / name).read_text(encoding='utf-8')
JOINTS = ['shoulder_pan_joint', 'shoulder_lift_joint', 'elbow_joint', 'wrist_1_joint', 'wrist_2_joint', 'wrist_3_joint']
# The controller YAML as Ros2Arm.start formats it for the UR10 at 120 Hz (LF line endings).
FROZEN_YAML_SHA256 = hashlib.sha256(ros2_arm.YAML.format(rate=120, joints=', '.join(JOINTS)).encode()).hexdigest()


def quintic_points(path, n):
    """Points 1..n as robot_jobs.RobotJobs.step and NativeRobotLoading._ros2_send sample them."""
    path = np.asarray(path, float);out = []
    for i in range(1, n + 1):
        u = i / n;u = 10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5
        k = u * (len(path) - 1);j = min(int(k), len(path) - 2);a = k - j
        out.append((1 - a) * path[j] + a * path[j + 1])
    return np.array(out)


class ControllerYaml(unittest.TestCase):
    def test_yaml_keeps_the_position_only_claim(self):
        text = ros2_arm.YAML.format(rate=120, joints=', '.join(JOINTS))
        self.assertIn('    command_interfaces: [position]\n', text)
        self.assertNotIn('velocity]', text.split('command_interfaces:')[1].split('\n')[0])
        self.assertIn('    state_interfaces: [position, velocity]\n', text)

    def test_yaml_text_is_unchanged_by_revision_14(self):
        # Revision 14 does not touch the YAML: isaacsim.ros2.control 0.1.6 refuses a second command interface per joint.
        # sha256 of smoke_v7's attempt_1/ros2_controllers.yaml (CRLF normalized to LF), the frozen D1 controller text
        self.assertEqual(FROZEN_YAML_SHA256, '856f5e34aa8cc63838ba894c8cba095090852fac3134abe901bd8d8723d04dca')
        self.assertNotIn('feedforward', source('sim/materialflow/ros2_arm.py'))
        self.assertEqual(ros2_arm.YAML.format(rate=120, joints=', '.join(JOINTS)).count('command_interfaces'), 1)


class Rate(unittest.TestCase):
    path = np.array([[0., 0, 0, 0, 0, 0], [.1, -.2, .05, 0, .3, -.1], [.25, -.3, .2, .1, .3, -.15]])

    def test_rate_matches_the_finite_difference_of_the_sent_points(self):
        n, dt = 600, 1 / 120;pts = quintic_points(self.path, n)
        for i in (30, 150, 299, 301, 450, 570):
            central = (pts[i] - pts[i - 2]) / (2 * dt)  # points[k] is sample k+1
            rate = ff.quintic_path_rate(self.path, n, dt, i / n)
            np.testing.assert_allclose(rate, central, atol=2e-3 * np.abs(central).max() + 1e-9)

    def test_rate_equals_the_native_amendment_3_formula(self):
        # native_robot_loading.NativeRobotLoading.before_physics, velocity_feedforward branch, verbatim
        n, dt, path = 400, 1 / 120, self.path
        for r in (.1, .37, .5, .9):
            u = 10 * r ** 3 - 15 * r ** 4 + 6 * r ** 5;k = u * (len(path) - 1);i = min(int(k), len(path) - 2)
            native = (30 * r ** 2 - 60 * r ** 3 + 30 * r ** 4) / (n * dt) * (len(path) - 1) * (np.asarray(path[i + 1]) - np.asarray(path[i]))
            np.testing.assert_array_equal(ff.quintic_path_rate(path, n, dt, r), native)
        self.assertIn('rate=(30*r**2-60*r**3+30*r**4)/(motion[\'frames\']*self.dt)*(len(motion[\'path\'])-1)*(np.asarray(motion[\'path\'][i+1])-np.asarray(motion[\'path\'][i]))',
                      source('sim/materialflow/native_robot_loading.py'))

    def test_zero_outside_the_motion(self):
        for r in (-.1, 0., 1., 1.5):
            np.testing.assert_array_equal(ff.quintic_path_rate(self.path, 100, .01, r), np.zeros(6))


class Ros2Alignment(unittest.TestCase):
    motion = {'token': 'U_DEPART:7', 'path': [[0.] * 6, [.2] * 6], 'frames': 240}

    def test_sample_in_effect_is_the_point_written_after_the_previous_step(self):
        self.assertEqual(ff.ros2_sample_in_effect(next_frame=1030, start=1000), 29)

    def test_zero_before_the_start_stamp_after_the_end_and_while_frozen(self):
        m = self.motion
        for nf in (990, 1000, 1001, 1241, 1300):
            _, rate = ff.ros2_velocity_feedforward(m, 1000, m['token'], False, nf, 1 / 120, 6)
            np.testing.assert_array_equal(rate, np.zeros(6))
        _, rate = ff.ros2_velocity_feedforward(m, 1000, m['token'], False, 1121, 1 / 120, 6)
        self.assertGreater(rate.min(), 0)
        index, rate = ff.ros2_velocity_feedforward(m, 1000, m['token'], True, 1121, 1 / 120, 6)
        self.assertIsNone(index);np.testing.assert_array_equal(rate, np.zeros(6))

    def test_zero_until_the_current_motion_has_been_sent(self):
        index, rate = ff.ros2_velocity_feedforward(self.motion, 1000, 'Q_HOVER:6', False, 1121, 1 / 120, 6)
        self.assertIsNone(index);np.testing.assert_array_equal(rate, np.zeros(6))
        index, rate = ff.ros2_velocity_feedforward(None, None, None, False, 1121, 1 / 120, 6)
        self.assertIsNone(index);np.testing.assert_array_equal(rate, np.zeros(6))

    def test_rate_is_taken_at_the_index_of_the_position_target_in_effect(self):
        m = self.motion;index, rate = ff.ros2_velocity_feedforward(m, 1000, m['token'], False, 1121, 1 / 120, 6)
        self.assertEqual(index, 120)
        np.testing.assert_array_equal(rate, ff.quintic_path_rate(m['path'], 240, 1 / 120, .5))


class OptInWiring(unittest.TestCase):
    def test_driver_flag_is_opt_in_refused_outside_ros2_and_under_s1(self):
        s = source('sim/materialflow/native_robot_cycle.py')
        self.assertIn("parser.add_argument('--ros2-arm-velocity-feedforward',action='store_true'", s)
        self.assertIn("if args.robot_control!='ros2_control':raise ValueError('The ROS 2 arm velocity feedforward needs --robot-control ros2_control')", s)
        self.assertIn("if args.arm_velocity_feedforward:raise ValueError('Choose one arm velocity feedforward", s)
        # section 9: under an S1 plan only when the plan pins the optional flag true (tests/test_m1ea_ros2_feedforward_admission.py)
        self.assertIn("if s1_plan is not None and s1_plan['flags'].get('ros2_arm_velocity_feedforward') is not True:raise ValueError(", s)
        self.assertIn("manifest['ros2_arm_velocity_feedforward']=True", s)
        self.assertIn("if args.ros2_arm_velocity_feedforward:robot.ros2_velocity_feedforward=True", s)
        # the existing native flag and its wiring are unchanged
        self.assertIn("if args.arm_velocity_feedforward:robot.velocity_feedforward=True", s)

    def test_adapter_default_is_off_and_position_targets_stay_with_the_controller(self):
        s = source('sim/materialflow/native_robot_loading.py')
        self.assertIn('self.ros2_velocity_feedforward=False', s)
        self.assertIn('if self.ros2_velocity_feedforward:self._ros2_feedforward(next_frame)', s)
        body = s.split('def _ros2_feedforward(self,next_frame):')[1].split('def _ros2_feedforward_record')[0]
        self.assertIn('set_dof_velocity_targets', body)
        self.assertNotIn('set_dof_position_targets', body)

    def test_s1_pins_are_unchanged(self):
        from sim.materialflow import s1_campaign
        self.assertEqual(s1_campaign.FLAG_ARGUMENTS, ('surface_rest_off', 'scrap_tray_exchange', 'arm_velocity_feedforward'))


if __name__ == '__main__':
    unittest.main()

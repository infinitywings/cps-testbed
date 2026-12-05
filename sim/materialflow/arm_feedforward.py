"""Arm drive velocity feedforward for the ROS 2 path (Goal 2 M1e-a D3, revision 14). Pure numpy; no Isaac.

docs/scenarios/S1_M1EA_D3_FEEDFORWARD_20261205_EN.md. On the ROS 2 path the JointTrajectoryController claims the
position command interface only (isaacsim.ros2.control accepts one command interface per joint), so the arm drives'
velocity targets stay zero and the joint damping brakes the commanded motion every step. Revision 14 sets each drive's
velocity target to the rate of the reference trajectory the controller follows: the S0-2N Amendment 3 formula
(native_robot_loading.NativeRobotLoading.before_physics) evaluated at the sample whose position target is in effect
during the step. The controller keeps sole ownership of the position targets.
"""
import numpy as np


def quintic_path_rate(path, frames, dt, r):
    """Joint rate of the quintic-timed piecewise-linear path at normalized time r (S0-2N Amendment 3); zero outside (0, 1)."""
    path = np.asarray(path, float)
    if not 0. < r < 1.:
        return np.zeros(path.shape[1])
    u = 10 * r ** 3 - 15 * r ** 4 + 6 * r ** 5
    k = u * (len(path) - 1)
    i = min(int(k), len(path) - 2)
    return (30 * r ** 2 - 60 * r ** 3 + 30 * r ** 4) / (frames * dt) * (len(path) - 1) * (path[i + 1] - path[i])


def ros2_sample_in_effect(next_frame, start):
    """Index of the sent point whose position target drives physics step `next_frame`.

    The controller manager writes in the physics post-step, so the target read after step f is point f - start
    (smoke_v7 ros2_control_trace: largest difference 1.2e-7 rad) and is in effect during step f + 1.
    """
    return next_frame - 1 - start


def ros2_velocity_feedforward(motion, start, sent, frozen, next_frame, dt, joints):
    """(index, rate) for physics step `next_frame` on the ROS 2 path; rate is zero unless the current motion is running.

    motion: the adapter's motion dict (token, path, frames); start: the start frame of the sent goal; sent: the token of
    the sent goal; frozen: a fault hold is active. Point i of a motion goal is the quintic sample at r = i / frames.
    """
    zero = np.zeros(joints)
    if frozen or motion is None or start is None or sent != motion['token']:
        return None, zero
    i = ros2_sample_in_effect(next_frame, start)
    return i, quintic_path_rate(motion['path'], motion['frames'], dt, i / motion['frames'])

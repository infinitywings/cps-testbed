"""Robot motion catalogue for the PLC -> ROS2 bridge (sub-phase R3). Pure numpy/scipy; no Isaac.

The rules are moved verbatim from the Isaac robot adapter (native_robot_loading.NativeRobotLoading, native_q502.InspectRobot,
native_cycle_robot.CycleRobot), so that the robot job server, not the Isaac process, turns each PLC command into a
FollowJointTrajectory goal:
- route latch from the PLC route word (CycleRobot.apply);
- fault: one FAULT_HOLD goal to the joint pose measured at the decision frame (CycleRobot.apply + _ros2_send);
- a new motion token: HOME is a joint motion to the declared home joints; PICK_HOVER is a Cartesian continuation
  (InspectRobot.apply); every other motion is a Cartesian path to the catalogue target with an IK goal
  (NativeRobotLoading.apply with CycleRobot._cartesian_path / _target and InspectRobot._target);
- the R1b request form: point 0 is the controller's current command (the previous job's sample at the decision
  frame, or the activation hold), points 1..n are quintic samples of the path at the physics frames, the start stamp
  lies `lead` frames after the decision frame.
Every input is passed in explicitly and logged by the server, so a reader can recompute each job bitwise.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from sim.materialflow import cell_plc
from sim.materialflow.path_planning import cartesian_joint_path
from sim.materialflow.unloading import target_pose
from sim.robotcell.kinematics import URDFKinematics


def command_from_words(qw):
    """The handling command the PLC sent, decoded from its raw output words."""
    o = cell_plc.decode(list(qw), [0] * cell_plc.N_QL)
    return cell_plc.commands(o, 0, {'scrap_release_coarse_z_m': 0.})[0]


class JobCatalogue:
    def __init__(self, root, manifest, urdf_xml, lead_frames):
        self.plan = manifest['robot_transfer_plan']
        self.unload_plan = manifest['unload_plan']
        self.outbound_plan = manifest['outbound_plan']
        self.package = manifest['package']
        self.arm_plan = json.loads((Path(root) / self.plan['arm_profile']).read_text())
        spec = json.loads((Path(root) / self.arm_plan['robot_spec']).read_text())
        self.fk = URDFKinematics(urdf_xml, spec['joints'], self.arm_plan['flange_link'])
        self.lead = lead_frames
        self.route = 'GOOD'
        self.token = ''
        self.frozen = False
        self.points = None
        self.start = None
        self.hold = None
        self.world_root = None

    def calibrate(self, world_root, tip):
        self.world_root = np.array(world_root, float)
        self.fk.tip = np.array(tip, float)

    def reference(self, frame):
        if self.points is None:
            return np.array(self.hold, float)
        return self.points[max(0, min(len(self.points) - 1, frame - self.start))]

    def _target(self, name, lane):
        p = self.plan
        T = np.eye(4)
        if name in self.unload_plan['motion_durations_s']:  # CycleRobot._target
            pose = target_pose(name, self.plan, self.package, self.outbound_plan, self.route)
            T[:3, 3] = pose['position_m']
            T[:3, :3] = Rotation.from_euler('z', pose['yaw_rad']).as_matrix()
            return T
        if name == 'Q_SAFE':  # InspectRobot._target
            T[:3, 3] = p['robot_safe_tcp_m']
            return T
        if name.startswith('PICK_'):  # NativeRobotLoading._target
            center = np.array(p['pickup_centers_m'][lane], float)
            center[2] += {'PICK_HOVER': p['hover_above_body_m'], 'PICK_LOW': 0., 'PICK_CONTACT': p['contact_lift_m'],
                          'PICK_CLEAR': p['hover_above_body_m']}[name]
            T[:3, 3] = center
        else:
            center = np.array(p['q502_body_center_m'], float)
            center[2] = p['q502_unload_tcp_z_m'] if name == 'Q_LOW' else center[2] + p['hover_above_body_m']
            T[:3, 3] = center
        return T

    def _cartesian(self, start_T, target, q):
        return cartesian_joint_path(self.fk, self.world_root, start_T, target, q, self.plan['cartesian_path_points'])

    def step(self, frame, sim_s, dt, qw, q):
        """One PLC scan -> None or one job (dict with the goal points and the adapter's motion/event fields)."""
        cmd = command_from_words(qw)
        q = np.array(q, float)
        if cmd.get('route') in self.outbound_plan['routes']:
            self.route = cmd['route']
        hold = self.reference(frame)
        start = frame + self.lead
        start_s = round((sim_s + self.lead * dt) / dt) * dt
        if cmd['fault']:
            if self.frozen:
                return None
            self.frozen = True
            points = np.array([hold, q])
            self.points, self.start = points, start
            return {'kind': 'fault_hold', 'token': 'FAULT_HOLD:%d' % frame, 'name': 'FAULT_HOLD', 'decided_frame': frame,
                    'start_frame': start, 'start_s': start_s, 'points': points.tolist(), 'freeze_target': q.tolist()}
        if self.frozen or cmd['motion'] is None or cmd['motion_token'] == self.token:
            return None
        name = cmd['motion']
        if name == 'HOME':
            goal = np.array(self.arm_plan['home_joints_rad'], float)
            path, goal_q, goal_pose = np.array([q, goal]), goal, None
            duration = self.plan['motion_durations_s']['HOME']
            event = {'event': 'motor_motion_started', 'token': cmd['motion_token'], 'name': name, 'duration_s': duration}
        else:
            if self.world_root is None:
                raise ValueError('Arm frame not calibrated')
            target = self._target(name, cmd['lane'])
            start_T = self.world_root @ self.fk.forward(q)
            if name == 'PICK_HOVER':
                path = self._cartesian(start_T, target, q)
                goal_q = path[-1]
                event = {'event': 'motor_motion_started', 'token': cmd['motion_token'], 'name': name,
                         'path_type': 'Cartesian_continuation', 'goal_world': target.tolist(), 'path': path.tolist()}
            else:
                goal_q, _ = self.fk.solve(np.linalg.inv(self.world_root) @ target, q)
                path = self._cartesian(start_T, target, q)
                event = {'event': 'motor_motion_started', 'token': cmd['motion_token'], 'name': name,
                         'goal_world': target.tolist(), 'path': path.tolist()}
            goal_pose = target
            duration = self.plan['motion_durations_s'][name]
            event.update(route=self.route, lane=cmd['lane'])
        n = round(duration / dt)
        points = [hold]
        for i in range(1, n + 1):
            u = i / n
            u = 10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5
            k = u * (len(path) - 1)
            j = min(int(k), len(path) - 2)
            a = k - j
            points.append((1 - a) * path[j] + a * path[j + 1])
        points = np.array(points)
        self.token = cmd['motion_token']
        self.points, self.start = points, start
        return {'kind': 'motion', 'token': cmd['motion_token'], 'name': name, 'decided_frame': frame, 'start_frame': start,
                'start_s': start_s, 'frames': n, 'points': points.tolist(), 'path': np.asarray(path).tolist(),
                'goal_q': np.asarray(goal_q).tolist(), 'goal_pose': None if goal_pose is None else goal_pose.tolist(),
                'event': event}

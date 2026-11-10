"""Robot job server (sub-phase R3): the declared bridge from the PLC's command words to the UR10's ROS2 goals.

A separate ROS2 process in the Pixi runtime (plain rclpy, no Isaac). It extends the R1 motion client (same
FollowJointTrajectory action, same /cps_robot/motion_ack and /cps_robot/motion_result topics, same JSONL trace) with:
- /cps_robot/plc_command (std_msgs/String JSON), one per PLC scan from the cycle process: the frame and simulation time,
  the PLC's raw output words, the measured joint positions, and, when available, the frame calibration and the
  activation hold. No decision is taken in the cycle process.
- the motion catalogue (robot_jobs.JobCatalogue) decodes the words and decides whether this scan starts a job;
- /cps_robot/job_reply, one per scan: no job, or the job's goal points and motion fields, sent after the controller
  has accepted the goal. Every input and output is traced so that each job can be recomputed.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'sim/materialflow'))
from robot_motion_client import MotionClient  # noqa: E402
from std_msgs.msg import String  # noqa: E402
from sim.materialflow.robot_jobs import JobCatalogue  # noqa: E402


class JobServer(MotionClient):
    def __init__(self, trace, action, lead):
        super().__init__(trace, action)
        self.catalogue = None
        self.lead = lead
        self.reply = self.create_publisher(String, '/cps_robot/job_reply', 10)
        self.create_subscription(String, '/cps_robot/plc_command', self.on_plc, 10)

    def on_plc(self, msg):
        d = json.loads(msg.data)
        frame = d['frame']
        if self.catalogue is None:
            manifest = json.loads(Path(d['manifest']).read_text())
            self.catalogue = JobCatalogue(ROOT, manifest, Path(d['urdf']).read_text(encoding='utf-8'), self.lead)
            self.catalogue.hold = d['activation_hold']
            self.log('catalogue', manifest=d['manifest'], urdf=d['urdf'], activation_hold=d['activation_hold'], lead=self.lead)
        if d.get('calibration') and self.catalogue.world_root is None:
            self.catalogue.calibrate(d['calibration']['world_root'], d['calibration']['tip'])
            self.log('calibration', frame=frame, **d['calibration'])
        try:
            job = self.catalogue.step(frame, d['sim_s'], d['dt'], d['qw'], d['q'])
        except Exception as exc:  # reported, never guessed around
            self.log('plc_command', frame=frame, sim_s=d['sim_s'], qw=d['qw'], q=d['q'], error=repr(exc))
            self.publish(self.reply, 'job_reply', frame=frame, job=None, error=repr(exc))
            return
        self.log('plc_command', frame=frame, sim_s=d['sim_s'], qw=d['qw'], q=d['q'],
                 job=None if job is None else {k: job[k] for k in ('kind', 'token', 'name', 'start_frame', 'start_s')})
        if job is None:
            self.publish(self.reply, 'job_reply', frame=frame, job=None)
            return
        self.log('request', token=job['token'], joint_names=d['joint_names'], start_s=job['start_s'], dt_s=d['dt'],
                 points=len(job['points']))
        goal = self.goal(d['joint_names'], job['start_s'], d['dt'], job['points'])
        if not self.action.server_is_ready():
            self.publish(self.ack, 'ack', token=job['token'], accepted=False, reason='action server not ready')
            self.publish(self.reply, 'job_reply', frame=frame, job=job, accepted=False)
            return
        self.action.send_goal_async(goal).add_done_callback(lambda f: self.on_job_accept(frame, job, f))

    def goal(self, joints, start_s, dt, points):
        from builtin_interfaces.msg import Duration, Time
        from control_msgs.action import FollowJointTrajectory
        from trajectory_msgs.msg import JointTrajectoryPoint
        from robot_motion_client import stamp
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = joints
        sec, nsec = stamp(start_s)
        goal.trajectory.header.stamp = Time(sec=sec, nanosec=nsec)
        for i, q in enumerate(points):
            p = JointTrajectoryPoint()
            p.positions = [float(x) for x in q]
            sec, nsec = stamp(i * dt)
            p.time_from_start = Duration(sec=sec, nanosec=nsec)
            goal.trajectory.points.append(p)
        return goal

    def on_job_accept(self, frame, job, future):
        self.on_accept(job['token'], future)
        self.publish(self.reply, 'job_reply', frame=frame, job=job, accepted=bool(future.result().accepted))


def main():
    import rclpy
    p = argparse.ArgumentParser()
    p.add_argument('--trace', type=Path, required=True)
    p.add_argument('--action', default='/arm_controller/follow_joint_trajectory')
    p.add_argument('--lead-frames', type=int, default=30)
    a = p.parse_args()
    rclpy.init()
    node = JobServer(a.trace, a.action, a.lead_frames)
    node.log('started', action=a.action, role='robot_job_server', wall=time.time())
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.log('stopped')
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()

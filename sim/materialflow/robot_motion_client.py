"""External ROS2 motion client for the UR10 (sub-phase R): a separate process between the cell's motion requests and the
in-process ros2_control JointTrajectoryController hosted by Isaac Sim.

Run in the Pixi ROS2 runtime (plain rclpy, no Isaac). It subscribes to JSON motion requests on
/cps_robot/motion_request (std_msgs/String: token, joint names, stamped start in simulation seconds, sample period and
joint-space points), sends each as one FollowJointTrajectory goal, and answers on /cps_robot/motion_ack once the
controller has accepted or rejected it, and on /cps_robot/motion_result when it finishes. Every message in and out is
appended to a JSONL trace with the latest /clock time, so the transport can be audited independently.
"""
import argparse
import json
from pathlib import Path
import time

import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from builtin_interfaces.msg import Duration,Time
from control_msgs.action import FollowJointTrajectory
from rosgraph_msgs.msg import Clock
from std_msgs.msg import String
from trajectory_msgs.msg import JointTrajectoryPoint


def stamp(seconds):
    ns=round(seconds*1e9);return ns//10**9,ns%10**9


class MotionClient(Node):
    def __init__(self,trace,action):
        super().__init__('cps_robot_motion_client')
        self.trace=trace.open('a',buffering=1);self.sim=None
        self.action=ActionClient(self,FollowJointTrajectory,action)
        self.ack=self.create_publisher(String,'/cps_robot/motion_ack',10);self.result=self.create_publisher(String,'/cps_robot/motion_result',10)
        self.create_subscription(String,'/cps_robot/motion_request',self.on_request,10)
        self.create_subscription(Clock,'/clock',lambda m:setattr(self,'sim',m.clock.sec+m.clock.nanosec*1e-9),10)

    def log(self,event,**fields):
        self.trace.write(json.dumps({'event':event,'wall_s':time.time(),'clock_s':self.sim,**fields},separators=(',',':'))+'\n')

    def publish(self,publisher,event,**fields):
        self.log(event,**fields);publisher.publish(String(data=json.dumps(fields)))

    def on_request(self,msg):
        req=json.loads(msg.data);token=req['token'];self.log('request',**{k:v for k,v in req.items() if k!='points'},points=len(req['points']))
        goal=FollowJointTrajectory.Goal();goal.trajectory.joint_names=req['joint_names']
        sec,nsec=stamp(req['start_s']);goal.trajectory.header.stamp=Time(sec=sec,nanosec=nsec)
        for i,q in enumerate(req['points']):
            p=JointTrajectoryPoint();p.positions=[float(x) for x in q];sec,nsec=stamp(i*req['dt_s']);p.time_from_start=Duration(sec=sec,nanosec=nsec)
            goal.trajectory.points.append(p)
        if not self.action.server_is_ready():
            self.publish(self.ack,'ack',token=token,accepted=False,reason='action server not ready');return
        self.action.send_goal_async(goal).add_done_callback(lambda f:self.on_accept(token,f))

    def on_accept(self,token,future):
        handle=future.result();self.publish(self.ack,'ack',token=token,accepted=bool(handle.accepted))
        if handle.accepted:handle.get_result_async().add_done_callback(lambda f:self.on_result(token,f))

    def on_result(self,token,future):
        r=future.result();self.publish(self.result,'result',token=token,status=int(r.status),error_code=int(r.result.error_code),error=r.result.error_string)


def main():
    p=argparse.ArgumentParser();p.add_argument('--trace',type=Path,required=True);p.add_argument('--action',default='/arm_controller/follow_joint_trajectory')
    a=p.parse_args();rclpy.init();node=MotionClient(a.trace,a.action);node.log('started',action=a.action)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        node.log('stopped');node.destroy_node()
        if rclpy.ok():rclpy.shutdown()


if __name__=='__main__':main()

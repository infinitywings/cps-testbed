"""ROS2-only production supervisor: taught IK trajectories, grip and process handshakes."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from sim.robotcell.trajectory import admit_trajectory


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--rmw",default="rmw_zenoh_cpp")
    parser.add_argument("--initial-anchor",action="store_true")
    args=parser.parse_args()
    spec=json.loads((ROOT/"configs/robot/ur10_cell.json").read_text())
    cell_spec=json.loads((ROOT/"configs/robot/tending_cell.json").read_text())
    plan=json.loads(args.plan.read_text())
    os.environ.update(ROS_DOMAIN_ID=str(spec["ros_domain_id"]),RMW_IMPLEMENTATION=args.rmw,ROS_DISTRO="jazzy")
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.qos import qos_profile_sensor_data
    from control_msgs.action import FollowJointTrajectory
    from trajectory_msgs.msg import JointTrajectoryPoint
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String
    from std_srvs.srv import SetBool,Trigger
    args.output.mkdir(parents=True,exist_ok=False)
    rclpy.init()
    node=rclpy.create_node("cps_tending_supervisor")
    latest,state,events={},{},[]
    node.create_subscription(JointState,"/cps_cell/joint_states",lambda m:latest.update(zip(m.name,m.position)),qos_profile_sensor_data)
    node.create_subscription(String,"/cps_cell/cell_state",lambda m:state.update(json.loads(m.data)),10)
    action=ActionClient(node,FollowJointTrajectory,"/cps_cell/arm_controller/follow_joint_trajectory")
    gripper=node.create_client(SetBool,"/cps_cell/gripper/set")
    machine=node.create_client(Trigger,"/cps_cell/machine/start")
    result={"task_success":False,"failure_kind":None,"events":events}
    carrying=False
    def wait(predicate,timeout=60):
        deadline=time.monotonic()+timeout
        while not predicate() and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.03)
        if not predicate():raise TimeoutError("ROS condition timed out")
    def delay(seconds):
        start=state.get("time_s",0)
        wait(lambda:state.get("time_s",0)-start>=seconds,20)
    def service(client,request):
        wait(client.service_is_ready)
        future=client.call_async(request)
        wait(future.done)
        return future.result()
    def move(name):
        goal=plan[name]
        initial=[latest[n] for n in spec["joints"]]
        duration=max(goal["duration_s"],1.875*max(abs(a-b) for a,b in zip(initial,goal["positions"]))/cell_spec["motion"]["peak_joint_velocity_rad_s"])
        anchor_s=.001 if args.initial_anchor else 0.0
        admission=([{"positions":initial,"time_from_start_s":anchor_s}] if anchor_s else [])+[{"positions":goal["positions"],"time_from_start_s":duration+anchor_s}]
        admit_trajectory(spec["joints"],admission,initial,spec)
        msg=FollowJointTrajectory.Goal()
        msg.trajectory.joint_names=spec["joints"]
        point=JointTrajectoryPoint(positions=goal["positions"])
        point.velocities=[0.0]*len(spec["joints"])
        point.accelerations=[0.0]*len(spec["joints"])
        nanos=round((duration+anchor_s)*1e9)
        point.time_from_start.sec=nanos//1000000000
        point.time_from_start.nanosec=nanos%1000000000
        if anchor_s:
            start=JointTrajectoryPoint(positions=initial,velocities=[0.0]*len(initial),accelerations=[0.0]*len(initial))
            start.time_from_start.nanosec=1000000
            msg.trajectory.points=[start,point]
        else:msg.trajectory.points=[point]
        events.append({"event":"motion_started","name":name,"time_s":state.get("time_s"),"initial":initial,"target":goal["positions"],"duration_s":duration,"initial_anchor_s":anchor_s})
        future=action.send_goal_async(msg)
        wait(future.done)
        handle=future.result()
        if not handle.accepted:raise RuntimeError("Motion goal rejected")
        future=handle.get_result_async()
        deadline=time.monotonic()+60
        while not future.done() and time.monotonic()<deadline:
            rclpy.spin_once(node,timeout_sec=.03)
            if carrying and not state.get("holding",False):
                cancel=handle.cancel_goal_async();wait(cancel.done,10)
                raise ValueError("payload_lost")
        if not future.done():raise TimeoutError("Motion timed out")
        response=future.result()
        if response.result.error_code!=0:raise RuntimeError(str(response.result))
        wait(lambda:max(abs(latest[n]-q) for n,q in zip(spec["joints"],goal["positions"]))<.002,10)
        delay(.3)
        if "tcp_target" in goal:
            wait(lambda:sum((a-b)**2 for a,b in zip(state.get("tcp_position",[100]*3),goal["tcp_target"]))**.5<.005,6)
        events.append({"event":"motion_done","name":name,"time_s":state.get("time_s")})
    def grip(close):
        nonlocal carrying
        response=service(gripper,SetBool.Request(data=close))
        if not response.success:raise RuntimeError("Gripper command failed")
        try:
            started=state.get("time_s",0)
            wait(lambda:state.get("holding",False)==close or state.get("time_s",0)-started>=2.0,10)
            if state.get("holding",False)!=close:raise TimeoutError("Grip state did not change within simulation budget")
        except TimeoutError:
            if close:raise ValueError("grasp_not_established")
            raise
        delay(.3)
        if close and not state.get("holding",False):raise ValueError("grasp_not_established")
        carrying=close
        events.append({"event":"holding_confirmed" if close else "release_confirmed","time_s":state.get("time_s")})
    try:
        wait(lambda:action.server_is_ready() and state and all(n in latest for n in spec["joints"]),120)
        rejection=service(machine,Trigger.Request())
        result["empty_fixture_interlock_rejected"]=not rejection.success
        if rejection.success:raise RuntimeError("Empty fixture interlock failed")
        move("home")
        started=state.get("time_s",0)
        wait(lambda:state.get("input_ready",False) or state.get("time_s",0)-started>=15,40)
        if not state.get("input_ready",False):raise ValueError("input_not_ready")
        move("input_hover");move("input_pick");grip(True)
        move("input_hover");move("machine_hover");move("machine_place");grip(False)
        move("machine_hover")
        response=service(machine,Trigger.Request())
        if not response.success:raise RuntimeError("Process interlock denied valid request: "+response.message)
        wait(lambda:state.get("process_complete",False),20)
        events.append({"event":"process_confirmed","time_s":state.get("time_s")})
        move("machine_pick");grip(True);move("machine_hover")
        move("output_hover");move("output_place");grip(False);move("output_hover");move("home")
        delay(1)
        result["task_success"]=True
    except Exception as exc:
        result["error"]=repr(exc)
        result["failure_kind"]=str(exc) if str(exc) in ("grasp_not_established","payload_lost","input_not_ready") else "unexpected_failure"
        if result["failure_kind"] in ("grasp_not_established","payload_lost","input_not_ready"):
            try:
                service(gripper,SetBool.Request(data=False))
                carrying=False
                if result["failure_kind"]!="input_not_ready":move("input_hover")
                move("home")
                result["safe_abort_completed"]=True
            except Exception as recovery:
                result["safe_abort_completed"]=False
                result["recovery_error"]=repr(recovery)
    finally:
        result["last_observation"]=state
        (args.output/"result.json").write_text(json.dumps(result,indent=2))
        node.destroy_node();rclpy.shutdown()
    print(json.dumps(result,indent=2),flush=True)
    return 0 if result["task_success"] else 2 if result["failure_kind"] in ("grasp_not_established","input_not_ready") and result.get("safe_abort_completed") else 1


if __name__=="__main__":sys.exit(main())

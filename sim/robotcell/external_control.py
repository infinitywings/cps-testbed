"""Standard ros2_control in its own process, with PickNik's topic hardware plugin."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from sim.robotcell.process_lifecycle import stop_owned_controller


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--urdf",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--stop-file",type=Path,required=True)
    parser.add_argument("--controllers",type=Path)
    parser.add_argument('--max-wall-seconds',type=float,default=600.)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    args.controllers=args.controllers or root/"configs/robot/ur10_controllers.yaml"
    spec=json.loads((root/"configs/robot/ur10_cell.json").read_text())
    os.environ.update(ROS_DISTRO="jazzy",RMW_IMPLEMENTATION="rmw_zenoh_cpp",ROS_DOMAIN_ID=str(spec["ros_domain_id"]))
    import rclpy
    from rclpy.qos import QoSProfile,DurabilityPolicy,ReliabilityPolicy
    from std_msgs.msg import String
    from controller_manager_msgs.srv import LoadController,ConfigureController,SwitchController,UnloadController
    from ament_index_python.packages import get_package_prefix
    args.output.mkdir(parents=True,exist_ok=False)
    robot=ET.fromstring(args.urdf.read_text())
    for old in robot.findall("ros2_control"):robot.remove(old)
    hardware=ET.SubElement(robot,"ros2_control",name="IsaacTopicHardware",type="system")
    config=ET.SubElement(hardware,"hardware")
    ET.SubElement(config,"plugin").text="topic_based_ros2_control/TopicBasedSystem"
    for key,value in {"joint_commands_topic":"/cps_cell/joint_command","joint_states_topic":"/cps_cell/raw_joint_states","trigger_joint_command_threshold":"-1","sum_wrapped_joint_states":"false"}.items():
        ET.SubElement(config,"param",name=key).text=value
    home=dict(zip(spec["joints"],[-1.5707963268]*4+[1.5707963268,0]))
    for name in spec["joints"]:
        joint=ET.SubElement(hardware,"joint",name=name)
        ET.SubElement(joint,"command_interface",name="position")
        position=ET.SubElement(joint,"state_interface",name="position")
        ET.SubElement(position,"param",name="initial_value").text=str(home[name])
        ET.SubElement(joint,"state_interface",name="velocity")
    xml=ET.tostring(robot,encoding="unicode")
    (args.output/"robot_topic_control.urdf").write_text(xml)
    params={"/cps_cell/controller_manager":{"ros__parameters":{"robot_description":xml,"use_sim_time":True}}}
    (args.output/"hardware_params.yaml").write_text(json.dumps(params))
    prefix=Path(get_package_prefix("controller_manager"))
    executable=prefix/"lib/controller_manager/ros2_control_node.exe"
    if not executable.exists():raise FileNotFoundError(executable)
    logfile=(args.output/"controller_manager.log").open("w")
    command=[str(executable),"--ros-args","-r","__ns:=/cps_cell","--params-file",str(args.controllers.resolve()),"--params-file",str(args.output/"hardware_params.yaml")]
    process=subprocess.Popen(command,stdout=logfile,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    rclpy.init();node=rclpy.create_node("cps_controller_supervisor")
    qos=QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL,reliability=ReliabilityPolicy.RELIABLE)
    publisher=node.create_publisher(String,"/cps_cell/robot_description",qos)
    publisher.publish(String(data=xml))
    active=False
    def wait(predicate,timeout=60):
        deadline=time.monotonic()+timeout
        while not predicate() and time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError(f"Controller Manager exited {process.returncode}")
            rclpy.spin_once(node,timeout_sec=.03)
        if not predicate():raise TimeoutError("External controller condition timed out")
    def call(kind,name,request):
        client=node.create_client(kind,"/cps_cell/controller_manager/"+name)
        wait(client.service_is_ready)
        future=client.call_async(request);wait(future.done)
        value=future.result();node.destroy_client(client)
        if value is None or not value.ok:raise RuntimeError(f"Controller call failed: {name}")
    result={"completed_cleanup":False}
    try:
        for name in ("joint_state_broadcaster","arm_controller"):
            call(LoadController,"load_controller",LoadController.Request(name=name))
            call(ConfigureController,"configure_controller",ConfigureController.Request(name=name))
        call(SwitchController,"switch_controller",SwitchController.Request(activate_controllers=["joint_state_broadcaster","arm_controller"],strictness=SwitchController.Request.STRICT))
        active=True
        (args.output/"ready.json").write_text(json.dumps({"hardware_plugin":"topic_based_ros2_control/TopicBasedSystem","controller_process_id":process.pid}))
        deadline=time.monotonic()+args.max_wall_seconds
        while not args.stop_file.exists() and time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError("Controller Manager exited during task")
            rclpy.spin_once(node,timeout_sec=.1)
    except Exception as exc:
        result["error"]=repr(exc)
        raise
    finally:
        def graceful():
            if active:
                call(SwitchController,"switch_controller",SwitchController.Request(deactivate_controllers=["arm_controller","joint_state_broadcaster"],strictness=SwitchController.Request.STRICT))
                for name in ("arm_controller","joint_state_broadcaster"):
                    call(UnloadController,"unload_controller",UnloadController.Request(name=name))
        result.update(stop_owned_controller(process,graceful))
        try:node.destroy_node();rclpy.shutdown()
        finally:
            logfile.close();(args.output/"result.json").write_text(json.dumps(result,indent=2))
        if result.get('cleanup_error') and 'error' not in result:
            raise RuntimeError('Controller graceful cleanup failed; owned child was terminated: '+result['cleanup_error'])


if __name__=="__main__":main()

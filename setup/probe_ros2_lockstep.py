"""Development probe (sub-phase R, not evidence): does the in-process ros2_control ControllerManager of
isaacsim.ros2.control follow the native cycle's manual 1/120 s stepping deterministically?

Runs inside the Isaac Sim Pixi runtime (see setup/run_ros2_lockstep_probe.py). The UR10 is loaded as in
native_robot_loading.py (same asset, mount and physics dt), a JointTrajectoryController and joint_state_broadcaster
are activated through the CM services. Two motion requests with a stamped start in the future, each sampled at the
physics frames, go as JSON (std_msgs/String) to the external motion client (sim/materialflow/robot_motion_client.py),
which sends them as FollowJointTrajectory goals; physics waits for its acknowledgement. Probe v1 created the action
client inside Isaac and crashed loading the control_msgs type support (0xc0000139), so the action lives outside. Every manual frame records the articulation's position targets, so the
lag and error against the sampled reference and the repeatability across probe runs can be measured.
"""
import argparse
import json
import math
from pathlib import Path
import tempfile
import time

from isaacsim import SimulationApp

parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--update-rate',type=int,default=120)
args,_=parser.parse_known_args()
app=SimulationApp({'headless':True})

import carb
import numpy as np
import isaacsim.core.experimental.utils.app as app_utils
import isaacsim.core.experimental.utils.stage as stage_utils
import omni.graph.core as og
import omni.timeline
from isaacsim.core.simulation_manager import SimulationManager
from isaacsim.storage.native import get_assets_root_path_async
from pxr import Gf,UsdGeom

ROOT=Path(__file__).resolve().parents[1]
DT=1/120
YAML="""controller_manager:
  ros__parameters:
    update_rate: {rate}
    joint_state_broadcaster:
      type: joint_state_broadcaster/JointStateBroadcaster
    arm_controller:
      type: joint_trajectory_controller/JointTrajectoryController

arm_controller:
  ros__parameters:
    joints: [shoulder_pan_joint, shoulder_lift_joint, elbow_joint, wrist_1_joint, wrist_2_joint, wrist_3_joint]
    command_interfaces: [position]
    state_interfaces: [position, velocity]
    interpolation_method: splines
    allow_partial_joints_goal: false
    constraints:
      goal_time: 0.0
      stopped_velocity_tolerance: 1.0
"""


def main():
    out=args.output;out.mkdir(parents=True,exist_ok=False)
    for ext in ('isaacsim.ros2.core','isaacsim.ros2.bridge','isaacsim.ros2.control'):app_utils.enable_extension(ext)
    app.update()
    import rclpy
    from std_msgs.msg import String
    from controller_manager_msgs.srv import ConfigureController,LoadController,SwitchController
    from isaacsim.ros2.control import Ros2ControlManager
    from isaacsim.ros2.control.bindings import _isaacsim_ros2_control as backend
    from isaacsim.core.experimental.prims import Articulation

    arm=json.loads((ROOT/'configs/design/robot_handling_v5.json').read_text());spec=json.loads((ROOT/arm['robot_spec']).read_text())
    stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1.0)
    mount=UsdGeom.Xform.Define(stage,'/World/RobotMount');mount.AddTranslateOp().Set(Gf.Vec3d(*arm['base_translation_m']))
    asset=app.run_coroutine(get_assets_root_path_async())+arm['asset_relative_path'];stage_utils.add_reference_to_stage(usd_path=asset,path=arm['robot_prim'])
    for _ in range(15):app.update()
    og.Controller.edit({'graph_path':'/ROS2ClockGraph','evaluator_name':'execution'},{
        og.Controller.Keys.CREATE_NODES:[('OnPlaybackTick','omni.graph.action.OnPlaybackTick'),('ReadSimTime','isaacsim.core.nodes.IsaacReadSimulationTime'),
            ('PublishClock','isaacsim.ros2.bridge.ROS2PublishClock')],
        og.Controller.Keys.CONNECT:[('OnPlaybackTick.outputs:tick','PublishClock.inputs:execIn'),('ReadSimTime.outputs:simulationTime','PublishClock.inputs:timeStamp')]})
    yaml_path=out/'controllers.yaml';yaml_path.write_text(YAML.format(rate=args.update_rate))
    SimulationManager.setup_simulation(dt=DT,device='cpu');timeline=omni.timeline.get_timeline_interface()
    if not rclpy.ok():rclpy.init()
    node=rclpy.create_node('cps_lockstep_probe')
    spin=lambda:rclpy.spin_once(node,timeout_sec=0)
    def wait_until(cond,iters,step=True):
        for _ in range(iters):
            if cond():return True
            spin()
            if step:app.update()
            else:time.sleep(.002)
        return cond()
    def call(client,request):
        if not wait_until(client.service_is_ready,1200):raise RuntimeError(f'service {client.srv_name} not ready')
        future=client.call_async(request)
        if not wait_until(future.done,1200):raise RuntimeError(f'service {client.srv_name} timed out')
        return future.result()
    timeline.play()
    for _ in range(5):app.update()
    if not wait_until(backend.is_ready,600):raise RuntimeError('ros2_control backend not ready')
    timeline.pause();app.update();app.update()
    rc=Ros2ControlManager.setup(arm['robot_prim'],str(yaml_path));timeline.play()
    if rc!=0:raise RuntimeError(f'setup {rc}')
    cm='/controller_manager';names=['joint_state_broadcaster','arm_controller']
    for n in names:
        if not call(node.create_client(LoadController,cm+'/load_controller'),LoadController.Request(name=n)).ok:raise RuntimeError('load '+n)
        if not call(node.create_client(ConfigureController,cm+'/configure_controller'),ConfigureController.Request(name=n)).ok:raise RuntimeError('configure '+n)
    if not call(node.create_client(SwitchController,cm+'/switch_controller'),SwitchController.Request(activate_controllers=names,strictness=2)).ok:raise RuntimeError('switch')
    robot=Articulation(arm['robot_prim']);dof=list(robot.dof_names);idx=[dof.index(n) for n in spec['joints']]
    # Native clock contract: physics only on SimulationManager.step(); app.update() renders and ticks OmniGraph.
    for _ in range(10):app.update()
    carb.settings.get_settings().set_bool('/app/player/playSimulations',False)
    requests=node.create_publisher(String,'/cps_robot/motion_request',10);acks={}
    node.create_subscription(String,'/cps_robot/motion_ack',lambda m:acks.update({json.loads(m.data)['token']:json.loads(m.data)}),10)
    if not wait_until(lambda:requests.get_subscription_count()>0,3000):raise RuntimeError('motion client not connected')
    rows=[];goals=[];frame=0;wall=[]
    def step():
        nonlocal frame
        t0=time.perf_counter();SimulationManager.step();app.update();spin();wall.append(time.perf_counter()-t0);frame+=1
        q=robot.get_dof_positions().numpy()[0,idx].astype(float);target=robot.get_dof_position_targets().numpy()[0,idx].astype(float)
        rows.append({'frame':frame,'sim_s':SimulationManager.get_simulation_time(),'q':q.tolist(),'target':target.tolist()})
    for _ in range(60):step()
    q0=np.array(rows[-1]['q']);home=np.array(arm['home_joints_rad'])
    for k,(goal_q,duration) in enumerate([(home,2.0),(home+np.array([.3,-.2,.25,0,-.3,.4]),1.5)]):
        start_q=np.array(rows[-1]['target']) if k else q0
        now=SimulationManager.get_simulation_time();start_s=round((now+.25)/DT)*DT;n=round(duration/DT)
        points=[(start_q+(10*u**3-15*u**4+6*u**5)*(goal_q-start_q)).tolist() for u in (i/n for i in range(n+1))]
        token=f'probe-{k}';requests.publish(String(data=json.dumps({'token':token,'joint_names':spec['joints'],'start_s':start_s,'dt_s':DT,'points':points})))
        # Lockstep: physics waits until the external client reports the controller's acceptance.
        sent_frame=frame;t0=time.perf_counter()
        if not wait_until(lambda:token in acks,5000,step=False):raise RuntimeError('goal not acknowledged')
        goals.append({'goal':k,'sent_frame':sent_frame,'sent_sim_s':now,'start_s':start_s,'points':n+1,'accepted':acks[token]['accepted'],
            'ack_wall_ms':1e3*(time.perf_counter()-t0),'reference':points})
        for _ in range(round((start_s-now+duration+.5)/DT)):step()
    timeline.stop()
    for _ in range(3):app.update()
    # Lag analysis: the target written at a frame equals the reference at (frame time - lag*dt).
    analysis=[]
    for g in goals:
        ref=np.array(g['reference']);best=None
        for lag in range(-3,6):
            errs=[]
            for r in rows:
                i=round((r['sim_s']-lag*DT-g['start_s'])/DT)
                if 0<=i<len(ref):errs.append(float(np.max(np.abs(np.array(r['target'])-ref[i]))))
            if errs and (best is None or max(errs)<best['max_abs_rad']):best={'lag_frames':lag,'max_abs_rad':max(errs),'frames':len(errs)}
        analysis.append({'goal':g['goal'],'accepted':g['accepted'],**(best or {})})
    summary={'update_rate':args.update_rate,'dt':DT,'frames':frame,'goals':[{k:v for k,v in g.items() if k!='reference'} for g in goals],'analysis':analysis,
        'wall_per_frame_ms':{'median':1e3*float(np.median(wall)),'p99':1e3*float(np.percentile(wall,99)),'max':1e3*max(wall)},
        'target_sequence_sha256':__import__('hashlib').sha256(json.dumps([r['target'] for r in rows]).encode()).hexdigest()}
    (out/'rows.json').write_text(json.dumps(rows));(out/'summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
    Ros2ControlManager.teardown(arm['robot_prim']);node.destroy_node()


try:main()
finally:app.close()

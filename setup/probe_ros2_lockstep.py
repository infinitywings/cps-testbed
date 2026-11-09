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
import subprocess
import sys
import tempfile
import time

from isaacsim import SimulationApp

parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--update-rate',type=int,default=120)
# R1a: 'playing' is R0's startup (controller services answered while app.update() runs the playing timeline; one of two
# R0 v2 starts crashed there). 'paused' loads/configures with the timeline paused and no app.update(), and activates
# while only physics steps (SimulationManager.step) drive the ControllerManager's post-step update.
parser.add_argument('--startup',choices=['playing','paused'],default='paused')
# R1a series v1: 1 of 10 starts crashed while the in-process CM created a controller node and this process spun rclpy on
# the shared context. 'spawner' loads/configures from a separate process (controller_manager spawner --inactive) while
# Isaac neither spins nor updates; 'probe' keeps the in-process service calls.
parser.add_argument('--loader',choices=['probe','spawner'],default='spawner')
# R1a series v2: the target sequence depended on how many physics steps the activation took (3-6, wall-timing dependent)
# because the arm was still settling. Settle a fixed number of steps first, so activation finds it at rest.
parser.add_argument('--settle-steps',type=int,default=360)
parser.add_argument('--teardown',choices=['cm','exit'],default='exit')
# R1a series v5: identical commands (<= 3e-8 rad) but joint positions differing by up to 0.009 rad between runs.
parser.add_argument('--enhanced-determinism',action='store_true',help='PhysxSceneAPI enableEnhancedDeterminism')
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
    if args.enhanced_determinism:
        from pxr import UsdPhysics,PhysxSchema
        for prim in stage.Traverse():
            if prim.IsA(UsdPhysics.Scene):PhysxSchema.PhysxSceneAPI.Apply(prim).CreateEnableEnhancedDeterminismAttr(True)
    # Created before the first play so its physics tensor entity initializes with the simulation.
    robot=Articulation(arm['robot_prim'])
    if not rclpy.ok():rclpy.init()
    node=rclpy.create_node('cps_lockstep_probe')
    spin=lambda:rclpy.spin_once(node,timeout_sec=0)
    def wait_until(cond,iters,step=True):
        for _ in range(iters):
            if cond():return True
            spin()
            if step is True:app.update()
            elif step:step()
            else:time.sleep(.002)
        return cond()
    stages=[];t_start=time.perf_counter()
    def stage(name):
        stages.append({'stage':name,'wall_s':time.perf_counter()-t_start});(out/'startup.json').write_text(json.dumps({'startup':args.startup,'stages':stages},indent=1))
    def call(client,request,step=True):
        if not wait_until(client.service_is_ready,1200,step):raise RuntimeError(f'service {client.srv_name} not ready')
        future=client.call_async(request)
        if not wait_until(future.done,1200,step):raise RuntimeError(f'service {client.srv_name} timed out')
        return future.result()
    # R1a series v3: physics stepped a wall-timing-dependent number of frames while waiting for the backend, and the
    # CM hardware latched that state, so the settled pose was bimodal. In 'paused' mode physics never runs outside
    # explicit SimulationManager.step() calls, from the first play on.
    # Physics tensors and the CM hardware need an app-driven start of the simulation (manual steps alone leave the
    # articulation invalid and the physics scene absent), so the first play runs exactly 8 app updates, as the native
    # cycle does, and only then switches to manual stepping. The step count is recorded.
    stage('stage_ready');timeline.play()
    for _ in range(8 if args.startup=='paused' else 5):app.update()
    if args.startup=='paused':
        carb.settings.get_settings().set_bool('/app/player/playSimulations',False);stage('app_driven_start');stages[-1]['physics_steps']=SimulationManager.get_num_physics_steps()
    if args.startup=='paused':
        # R1a determinism v1: two exactly reproducible settled states (0.0 or 0.0517 rad/s), physics deterministic within
        # each. Pad the backend wait to a fixed number of app updates so nothing before activation depends on wall timing.
        updates=0
        while not backend.is_ready() and updates<600:spin();app.update();updates+=1
        if not backend.is_ready():raise RuntimeError('ros2_control backend not ready')
        for _ in range(30-updates):app.update()
        stage('backend_wait');stages[-1]['app_updates_until_ready']=updates
    elif not wait_until(backend.is_ready,600):raise RuntimeError('ros2_control backend not ready')
    timeline.pause();app.update();app.update();stage('backend_ready_paused')
    # R1a smoke v5: the process heap was corrupted right after the CM received the extension's own latched
    # /robot_description (it already holds the URDF and ignores the duplicate). Do not publish it.
    rc=Ros2ControlManager.setup(arm['robot_prim'],str(yaml_path),publish_robot_description=False)
    if rc!=0:raise RuntimeError(f'setup {rc}')
    stage('cm_setup')
    cm='/controller_manager';names=['joint_state_broadcaster','arm_controller']
    if args.startup=='playing':timeline.play()
    services=True if args.startup=='playing' else False
    if args.loader=='spawner':
        with (out/'spawner.log').open('w') as log:
            code=subprocess.run([sys.executable,'-m','controller_manager.spawner',*names,'--inactive','-c',cm,'--controller-manager-timeout','60'],
                stdout=log,stderr=subprocess.STDOUT,timeout=300).returncode
        if code!=0:raise RuntimeError(f'spawner exit {code}')
        stage('configured by spawner')
    else:
        for n in names:
            if not call(node.create_client(LoadController,cm+'/load_controller'),LoadController.Request(name=n),services).ok:raise RuntimeError('load '+n)
            stage('loaded '+n)
            if not call(node.create_client(ConfigureController,cm+'/configure_controller'),ConfigureController.Request(name=n),services).ok:raise RuntimeError('configure '+n)
            stage('configured '+n)
    if args.startup=='paused':
        # Manual clock from here on: physics only on SimulationManager.step(); app.update() renders and ticks OmniGraph.
        carb.settings.get_settings().set_bool('/app/player/playSimulations',False);timeline.play();app.update()
        for _ in range(args.settle_steps):SimulationManager.step()
        stage('settled');stages[-1]['physics_steps']=SimulationManager.get_num_physics_steps();stages[-1]['max_abs_joint_velocity']=float(np.max(np.abs(robot.get_dof_velocities().numpy())))
    switch=node.create_client(SwitchController,cm+'/switch_controller')
    if not wait_until(switch.service_is_ready,1200,services):raise RuntimeError('switch service not ready')
    request=SwitchController.Request(activate_controllers=names,strictness=2);request.timeout.sec=5
    future=switch.call_async(request);switch_steps=0
    if args.startup=='paused':
        # The CM performs a switch in its update, which only the physics post-step drives. Let the request register first
        # (ROS only, no stepping), then advance one physics step at a time until it completes, and count the steps.
        wait_until(lambda:False,150,False)
        def physics():
            nonlocal switch_steps
            SimulationManager.step();switch_steps+=1;time.sleep(.05)
        if not wait_until(future.done,100,physics):raise RuntimeError('switch timed out')
    elif args.startup=='playing' and not wait_until(future.done,1200,True):raise RuntimeError('switch timed out')
    if not future.result().ok:raise RuntimeError('switch')
    stage('activated');stages[-1]['physics_steps_during_switch']=switch_steps;stages[-1]['sim_s']=SimulationManager.get_simulation_time()
    dof=list(robot.dof_names);idx=[dof.index(n) for n in spec['joints']]
    if args.startup=='playing':
        for _ in range(10):app.update()
        carb.settings.get_settings().set_bool('/app/player/playSimulations',False)
    requests=node.create_publisher(String,'/cps_robot/motion_request',10);acks={}
    node.create_subscription(String,'/cps_robot/motion_ack',lambda m:acks.update({json.loads(m.data)['token']:json.loads(m.data)}),10)
    if not wait_until(lambda:requests.get_subscription_count()>0,3000):raise RuntimeError('motion client not connected')
    stage('motion_client_connected');rows=[];goals=[];frame=0;wall=[]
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
    # Teardown after the results are safe (R1a series v1: 5 of 10 runs crashed in app.update() after timeline.stop()
    # with the CM still active): rows first, then the CM, then the timeline.
    (out/'rows.json').write_text(json.dumps(rows))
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
    stage('done');summary={'enhanced_determinism':args.enhanced_determinism,'startup':args.startup,'loader':args.loader,'startup_stages':stages,'update_rate':args.update_rate,'dt':DT,'frames':frame,'goals':[{k:v for k,v in g.items() if k!='reference'} for g in goals],'analysis':analysis,
        'wall_per_frame_ms':{'median':1e3*float(np.median(wall)),'p99':1e3*float(np.percentile(wall,99)),'max':1e3*max(wall)},
        'target_sequence_sha256':__import__('hashlib').sha256(json.dumps([r['target'] for r in rows]).encode()).hexdigest()}
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2),flush=True)
    # R1a series v2: 5 of 10 runs crashed inside Ros2ControlManager.teardown with the controllers still active. Deactivate
    # and unload them from a separate process first (its switch needs CM updates, so physics steps until it exits).
    node.destroy_node()
    with (out/'unspawner.log').open('w') as log:
        unspawn=subprocess.Popen([sys.executable,'-m','controller_manager.unspawner',*names,'-c',cm],stdout=log,stderr=subprocess.STDOUT)
        t_end=time.monotonic()+60
        while unspawn.poll() is None and time.monotonic()<t_end:SimulationManager.step();time.sleep(.02)
        if unspawn.poll() is None:unspawn.kill()
    stage('controllers_unloaded');stages[-1]['unspawner_exit']=unspawn.returncode
    if args.teardown=='exit':
        # R1a series v3: Ros2ControlManager.teardown corrupted the heap in 4 of 10 runs even with the controllers unloaded.
        # Every result is on disk and the controllers are unloaded; end the process without the extension's teardown.
        stage('timeline_stopped');stages[-1]['exit']='os._exit(0) without Ros2ControlManager.teardown'
        import os;os._exit(0)
    Ros2ControlManager.teardown(arm['robot_prim']);stage('cm_torn_down')
    timeline.stop()
    for _ in range(3):app.update()
    stage('timeline_stopped')


try:main()
except BaseException:
    import traceback;(args.output/'error.txt').write_text(traceback.format_exc());traceback.print_exc();raise
finally:app.close()

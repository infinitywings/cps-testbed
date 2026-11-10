"""In-process ros2_control hosting for the UR10 in the native cycle (sub-phase R1b).

Import after SimulationApp. The isaacsim.ros2.control extension hosts a ControllerManager whose update is driven by the
physics post-step; a JointTrajectoryController writes the arm's position targets. The external motion client
(sim/materialflow/robot_motion_client.py, its own process) turns each JSON motion request into a FollowJointTrajectory
goal; physics waits for its acknowledgement. The startup sequence is the one R1a converged on (see
docs/PLAN_NEXT_STEPS_20261109_EN.md, R1a results and R1b design details).
"""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

YAML="""controller_manager:
  ros__parameters:
    update_rate: {rate}
    joint_state_broadcaster:
      type: joint_state_broadcaster/JointStateBroadcaster
    arm_controller:
      type: joint_trajectory_controller/JointTrajectoryController

arm_controller:
  ros__parameters:
    joints: [{joints}]
    command_interfaces: [position]
    state_interfaces: [position, velocity]
    interpolation_method: splines
    allow_partial_joints_goal: false
    # dev_smoke_v2: with closed-loop start the controller blends from the measured state to point 0 before the start
    # stamp; open-loop start uses its last command, so the window before the start stamp is an exact hold.
    open_loop_control: true
    constraints:
      goal_time: 0.0
      stopped_velocity_tolerance: 1.0
"""
CONTROLLERS=['joint_state_broadcaster','arm_controller']
CM='/controller_manager'


class Ros2Arm:
    def __init__(self,robot_path,joints,output,*,settle_steps=360,lead_frames=30,backend_updates=30):
        import omni.graph.core as og
        self.robot_path=robot_path;self.joints=list(joints);self.output=Path(output)
        self.settle_steps=settle_steps;self.lead_frames=lead_frames;self.backend_updates=backend_updates
        self.stages=[];self.requests=[];self.acks={};self.results={};self.node=None;self.frame=0;self.active=False
        self.t0=time.perf_counter();self.trace=None
        # /clock from the simulation time on every app update (the CM runs with use_sim_time). Must exist before play.
        og.Controller.edit({'graph_path':'/ROS2ClockGraph','evaluator_name':'execution'},{
            og.Controller.Keys.CREATE_NODES:[('OnPlaybackTick','omni.graph.action.OnPlaybackTick'),('ReadSimTime','isaacsim.core.nodes.IsaacReadSimulationTime'),
                ('PublishClock','isaacsim.ros2.bridge.ROS2PublishClock')],
            og.Controller.Keys.CONNECT:[('OnPlaybackTick.outputs:tick','PublishClock.inputs:execIn'),('ReadSimTime.outputs:simulationTime','PublishClock.inputs:timeStamp')]})
        self.stage('clock_graph_created')

    @staticmethod
    def enable_extensions(app):
        import isaacsim.core.experimental.utils.app as app_utils
        for ext in ('isaacsim.ros2.core','isaacsim.ros2.bridge','isaacsim.ros2.control'):app_utils.enable_extension(ext)
        app.update()

    def stage(self,name,**fields):
        self.stages.append({'stage':name,'wall_s':time.perf_counter()-self.t0,**fields})
        (self.output/'ros2_control_startup.json').write_text(json.dumps({'stages':self.stages},indent=1),encoding='utf-8')

    def spin(self):
        import rclpy
        rclpy.spin_once(self.node,timeout_sec=0)

    def start(self,app,timeline,dt):
        """Bring up the CM and activate the controllers. Call with the timeline playing and
        /app/player/playSimulations already False (after the cycle's app-driven start)."""
        import carb
        import rclpy
        from std_msgs.msg import String
        from controller_manager_msgs.srv import SwitchController
        from isaacsim.ros2.control import Ros2ControlManager
        from isaacsim.ros2.control.bindings import _isaacsim_ros2_control as backend
        from isaacsim.core.simulation_manager import SimulationManager
        from isaacsim.core.experimental.prims import Articulation
        if carb.settings.get_settings().get_as_bool('/app/player/playSimulations'):raise RuntimeError('Manual clock required before ROS2 startup')
        yaml_path=self.output/'ros2_controllers.yaml'
        yaml_path.write_text(YAML.format(rate=round(1/dt),joints=', '.join(self.joints)),encoding='utf-8')
        if not rclpy.ok():rclpy.init()
        self.node=rclpy.create_node('cps_robot_cell')
        # Fixed number of app updates (no physics) so nothing before activation depends on wall timing.
        updates=0
        while not backend.is_ready() and updates<600:self.spin();app.update();updates+=1
        if not backend.is_ready():raise RuntimeError('ros2_control backend not ready')
        for _ in range(self.backend_updates-updates):app.update()
        self.stage('backend_ready',app_updates_until_ready=updates,physics_steps=SimulationManager.get_num_physics_steps())
        timeline.pause();app.update();app.update()
        # R1a: the heap was corrupted after the CM received the extension's own latched /robot_description; do not publish it.
        rc=Ros2ControlManager.setup(self.robot_path,str(yaml_path),publish_robot_description=False)
        if rc!=0:raise RuntimeError(f'Ros2ControlManager.setup returned {rc}')
        self.stage('cm_setup')
        # Load and configure from a separate process while Isaac neither spins nor updates (R1a series v2).
        with (self.output/'ros2_spawner.log').open('w') as log:
            code=subprocess.run([sys.executable,'-m','controller_manager.spawner',*CONTROLLERS,'--inactive','-c',CM,'--controller-manager-timeout','60'],
                stdout=log,stderr=subprocess.STDOUT,timeout=300).returncode
        if code!=0:raise RuntimeError(f'spawner exit {code}')
        self.stage('configured')
        timeline.play();app.update()
        robot=Articulation(self.robot_path);n0=SimulationManager.get_num_physics_steps()
        for _ in range(self.settle_steps):SimulationManager.step()
        dof=list(robot.dof_names);idx=[dof.index(n) for n in self.joints]
        self.stage('settled',physics_steps=SimulationManager.get_num_physics_steps()-n0,sim_s=SimulationManager.get_simulation_time(),
            max_abs_joint_velocity=float(np.max(np.abs(robot.get_dof_velocities().numpy()[0,idx]))))
        switch=self.node.create_client(SwitchController,CM+'/switch_controller');deadline=time.monotonic()+60
        while not switch.service_is_ready() and time.monotonic()<deadline:self.spin();time.sleep(.002)
        if not switch.service_is_ready():raise RuntimeError('switch_controller service not ready')
        request=SwitchController.Request(activate_controllers=CONTROLLERS,strictness=2);request.timeout.sec=5
        future=switch.call_async(request)
        # The CM performs the switch in its update, which only the physics post-step drives: let the request register
        # (ROS only), then advance one physics step at a time until it completes.
        for _ in range(150):self.spin();time.sleep(.002)
        steps=0
        while not future.done() and steps<100:
            self.spin()
            if future.done():break
            SimulationManager.step();steps+=1;time.sleep(.05)
        if not future.done() or not future.result().ok:raise RuntimeError('controller activation failed')
        self.active=True;hold=robot.get_dof_position_targets().numpy()[0,idx].astype(float)
        self.stage('activated',physics_steps_during_switch=steps,sim_s=SimulationManager.get_simulation_time(),activation_hold=hold.tolist())
        self.publisher=self.node.create_publisher(String,'/cps_robot/motion_request',10)
        self.node.create_subscription(String,'/cps_robot/motion_ack',self._on_ack,10)
        self.node.create_subscription(String,'/cps_robot/motion_result',self._on_result,10)
        self.job_publisher=self.node.create_publisher(String,'/cps_robot/plc_command',10);self.job_replies={}
        self.node.create_subscription(String,'/cps_robot/job_reply',self._on_job_reply,10)
        deadline=time.monotonic()+60
        while self.publisher.get_subscription_count()==0 and time.monotonic()<deadline:self.spin();time.sleep(.01)
        if self.publisher.get_subscription_count()==0:raise RuntimeError('motion client not connected')
        self.stage('motion_client_connected')
        self.trace=gzip.open(self.output/'ros2_control_trace.jsonl.gz','wt',encoding='utf-8',compresslevel=1)
        return hold

    def _on_ack(self,msg):
        from isaacsim.core.simulation_manager import SimulationManager
        d=json.loads(msg.data);self.acks[d['token']]={**d,'frame':self.frame,'sim_s':SimulationManager.get_simulation_time()}

    def _on_result(self,msg):
        from isaacsim.core.simulation_manager import SimulationManager
        d=json.loads(msg.data);self.results[d['token']]={**d,'frame':self.frame,'sim_s':SimulationManager.get_simulation_time()}

    def request(self,token,frame,start_s,dt,points,*,kind,name):
        """Send one motion and block (no physics) until the controller has accepted it."""
        from std_msgs.msg import String
        from isaacsim.core.simulation_manager import SimulationManager
        if token in self.acks or any(r['token']==token for r in self.requests):raise RuntimeError('Duplicate motion token: '+token)
        now=SimulationManager.get_simulation_time();t0=time.perf_counter()
        self.publisher.publish(String(data=json.dumps({'token':token,'joint_names':self.joints,'start_s':start_s,'dt_s':dt,'points':[list(map(float,p)) for p in points]})))
        deadline=time.monotonic()+30
        while token not in self.acks and time.monotonic()<deadline:self.spin();time.sleep(.0005)
        record={'token':token,'kind':kind,'name':name,'frame':frame,'sent_sim_s':now,'start_s':start_s,'points':len(points),
            'ack_wall_ms':1e3*(time.perf_counter()-t0),'acknowledged':token in self.acks}
        self.requests.append(record)
        if token not in self.acks:raise RuntimeError('ROS2 motion request not acknowledged: '+token)
        if not self.acks[token]['accepted']:raise RuntimeError('ROS2 motion request rejected: '+token)
        return record

    def _on_job_reply(self,msg):
        d=json.loads(msg.data);self.job_replies[d['frame']]=d

    def job_scan(self,frame,payload):
        """R3: forward one PLC scan to the robot job server and block (no physics) until it answers this frame."""
        from std_msgs.msg import String
        from isaacsim.core.simulation_manager import SimulationManager
        deadline=time.monotonic()+60
        while self.job_publisher.get_subscription_count()==0 and time.monotonic()<deadline:self.spin();time.sleep(.01)
        if self.job_publisher.get_subscription_count()==0:raise RuntimeError('robot job server not connected')
        now=SimulationManager.get_simulation_time();t0=time.perf_counter()
        self.job_publisher.publish(String(data=json.dumps({**payload,'frame':frame,'sim_s':now,'joint_names':self.joints})))
        deadline=time.monotonic()+30
        while frame not in self.job_replies and time.monotonic()<deadline:self.spin();time.sleep(.0005)
        if frame not in self.job_replies:raise RuntimeError('robot job server did not answer frame %d'%frame)
        reply=self.job_replies.pop(frame);wall=1e3*(time.perf_counter()-t0)
        if reply.get('error'):raise RuntimeError('robot job server error: '+reply['error'])
        job=reply['job']
        if job is not None:
            if not reply.get('accepted'):raise RuntimeError('ROS2 job rejected: '+job['token'])
            self.requests.append({'token':job['token'],'kind':job['kind'],'name':job['name'],'frame':frame,'sent_sim_s':now,'start_s':job['start_s'],
                'points':len(job['points']),'ack_wall_ms':wall,'acknowledged':True,'via':'robot_job_server'})
        return job,wall

    def record(self,frame,sim_s,target,reference,token):
        self.frame=frame;self.spin()
        self.trace.write(json.dumps({'frame':frame,'sim_s':sim_s,'token':token,'target':target,'reference':reference},separators=(',',':'))+'\n')

    def close(self):
        """Write the request log and close the trace. The process must then end without the extension's teardown."""
        if self.trace:self.trace.close();self.trace=None
        (self.output/'ros2_requests.json').write_text(json.dumps({'requests':self.requests,'acks':self.acks,'results':self.results,
            'lead_frames':self.lead_frames,'settle_steps':self.settle_steps},indent=1),encoding='utf-8')
        self.stage('closed',requests=len(self.requests),results=len(self.results))

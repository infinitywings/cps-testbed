"""Actual UR10/tool hardware adapter for original-body loading.

Control receives only modeled instrument images. Payload custody is observed
elsewhere; this adapter never attaches, recreates or assigns a payload pose.

Two arm control modes (plan key ``robot_control``):
- ``native_motor_targets`` (default): the adapter writes the articulation's joint position targets before each step.
- ``ros2_control`` (sub-phase R1b): an in-process ros2_control JointTrajectoryController writes them. The adapter
  samples each planned motion at the physics frames and sends it as one request through the external motion client
  (sim/materialflow/ros2_arm.py); see docs/PLAN_NEXT_STEPS_20261109_EN.md, R1b design details.
"""
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from pxr import Gf,Usd,UsdGeom,UsdPhysics,PhysxSchema
from isaacsim.core.experimental.prims import Articulation,RigidPrim
from isaacsim.storage.native import get_assets_root_path_async
from sim.robotcell.kinematics import URDFKinematics,transform
from sim.materialflow.native_body_gripper import BodyGripper
from sim.materialflow.handling import HandlingImage,ReadyBody
from sim.materialflow.joint_encoder import JointEncoderRate


def quat(T):
    x,y,z,w=Rotation.from_matrix(T[:3,:3]).as_quat();return [float(w),float(x),float(y),float(z)]


class NativeRobotLoading:
    @staticmethod
    def prepare_runtime(app,ros2_control=False):
        import isaacsim.core.experimental.utils.app as app_utils
        if ros2_control:
            from sim.materialflow.ros2_arm import Ros2Arm
            Ros2Arm.enable_extensions(app);return
        app_utils.enable_extension('isaacsim.ros2.control');app.update()

    def __init__(self,stage,app,root,plan,package,body_paths,output):
        from isaacsim.core.experimental.utils.stage import add_reference_to_stage
        from isaacsim.ros2.control.urdf_synth import build_full_urdf
        self.stage=stage;self.output=Path(output);self.root=Path(root);self.plan=plan;self.package=package
        self.sensor_body_ids=list(body_paths);self.record_contact_points=False  # S0-2N: point contact data of jaw-body pairs when set
        self.arm_plan=json.loads((self.root/plan['arm_profile']).read_text());self.grip_plan=json.loads((self.root/plan['gripper_plan']).read_text())
        self.velocity_sensor=self.arm_plan.get('settling_velocity_sensor','solver_dof_velocity')
        if self.velocity_sensor not in ('solver_dof_velocity','encoder_difference'):raise ValueError('Unknown declared joint velocity instrument')
        if self.arm_plan['gripper_plan']!=plan['gripper_plan']:raise ValueError('Arm and transfer tool profiles differ')
        self.spec=json.loads((self.root/self.arm_plan['robot_spec']).read_text());self.robot_path=self.arm_plan['robot_prim'];self.frame=0;self.dt=None
        self.world_root=None;self.correction=None;self.robot=None;self.motion=None;self.motion_token='';self.mode='OPEN';self.freeze_target=None;self.velocity_feedforward=False
        self.events=[];self.paths=[];self.current=None;self.last_target=None;self.stable_since=None;self.planned={}
        self.control=plan.get('robot_control','native_motor_targets')
        if self.control not in ('native_motor_targets','ros2_control'):raise ValueError('Unknown robot control mode')
        self.ros2=None;self.ros2_points=None;self.ros2_start=None;self.ros2_sent=None;self.ros2_hold=None
        self.job_bridge=False;self.job_wall_ms=[]
        # Goal 2 M1e-a revision 14 (docs/scenarios/S1_M1EA_D3_FEEDFORWARD_20261205_EN.md): opt-in, ROS 2 path only.
        self.ros2_velocity_feedforward=False;self.ff_trace=None;self.ff_last=None
        mount=UsdGeom.Xform.Define(stage,'/World/RobotMount');mount.AddTranslateOp().Set(Gf.Vec3d(*self.arm_plan['base_translation_m']))
        asset=app.run_coroutine(get_assets_root_path_async())+self.arm_plan['asset_relative_path'];add_reference_to_stage(usd_path=asset,path=self.robot_path)
        for _ in range(15):app.update()
        if any('SurfaceGripper' in str(p.GetPath()) for p in stage.Traverse()):raise ValueError('Adhesion tool remains in body-contact scene')
        self.flange_path=self.robot_path+'/'+self.arm_plan['flange_link'];self.base_path=self.robot_path+'/'+self.arm_plan['base_link']
        self.authored_base=np.array(UsdGeom.Xformable(stage.GetPrimAtPath(self.base_path)).ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
        xml=build_full_urdf(stage,self.robot_path);(self.output/'robot.urdf').write_text(xml,encoding='utf-8')
        self.fk=URDFKinematics(xml,self.spec['joints'],self.arm_plan['flange_link']);self.base_fk=URDFKinematics(xml,[],self.arm_plan['base_link'])
        T_WF=np.array(UsdGeom.Xformable(stage.GetPrimAtPath(self.flange_path)).ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
        angle=self.grip_plan['robot_mount_candidate']['grasp_rotation_about_flange_Y_rad']
        self.T_FG=transform(self.grip_plan['robot_mount_candidate']['flange_local_translation_m'],[math.cos(angle/2),0,math.sin(angle/2),0]);T_WG=T_WF@self.T_FG
        self.tool=BodyGripper(stage,self.grip_plan,position=T_WG[:3,3],orientation=quat(T_WG),parent=self.flange_path,parent_local_position=self.T_FG[:3,3],parent_local_rotation=quat(self.T_FG))
        UsdPhysics.FixedJoint(stage.GetPrimAtPath(self.tool.root+'/Joints/FlangeMount')).CreateExcludeFromArticulationAttr(False)
        self.tool.box('/World/Handling/RobotPedestal',[0,0,.34],[.35,.35,.68],[.25,.3,.35])
        center=plan['q502_body_center_m'];size=plan['q502_deck_size_m'];deck_center=[center[0],center[1],center[2]-package['body_size_m'][2]/2-size[2]/2]
        self.q_path='/World/Handling/Q502Deck';prim=self.tool.box(self.q_path,deck_center,size,[.2,.4,.55]);UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
        self.tool.box('/World/Handling/Q502Support',[center[0],center[1],.375],[.35,.10,.75],[.25,.35,.4])
        self.contact_names=['ROBOT_JAW_MINUS','ROBOT_JAW_PLUS','ROBOT_CARRIER','Q502','FLOOR']
        self.contact_paths=self.tool.jaw_paths+[self.tool.tool_path,self.q_path,'/World/Floor']
        settings=[]
        for prim in stage.Traverse():
            path=str(prim.GetPath());robot_part=path.startswith(self.robot_path+'/') or path.startswith(self.tool.root+'/')
            if robot_part and prim.HasAPI(UsdPhysics.RigidBodyAPI):
                api=PhysxSchema.PhysxRigidBodyAPI.Apply(prim);api.CreateSolverPositionIterationCountAttr(self.arm_plan['solver_position_iterations']);api.CreateSolverVelocityIterationCountAttr(self.arm_plan['solver_velocity_iterations'])
                settings.append({'path':path,'kind':'rigid','position':api.GetSolverPositionIterationCountAttr().Get(),'velocity':api.GetSolverVelocityIterationCountAttr().Get()})
                if path.startswith(self.robot_path+'/'):self.contact_names.append('ROBOT_LINK:'+path.rsplit('/',1)[-1]);self.contact_paths.append(path)
            if path.startswith(self.robot_path+'/') and prim.HasAPI(UsdPhysics.ArticulationRootAPI):
                api=PhysxSchema.PhysxArticulationAPI.Apply(prim);api.CreateSolverPositionIterationCountAttr(self.arm_plan['solver_position_iterations']);api.CreateSolverVelocityIterationCountAttr(self.arm_plan['solver_velocity_iterations'])
                settings.append({'path':path,'kind':'articulation','position':api.GetSolverPositionIterationCountAttr().Get(),'velocity':api.GetSolverVelocityIterationCountAttr().Get()})
        self.flange=RigidPrim([self.flange_path]);self.base=RigidPrim([self.base_path]);self.jaw_sensor=RigidPrim(self.tool.jaw_paths,contact_filter_paths=list(body_paths.values()),max_contact_count=8192)
        self.write('robot_hardware.json',{'asset':asset,'robot_path':self.robot_path,'contacts':dict(zip(self.contact_names,self.contact_paths)),
            'actual_ROS2_control':self.control=='ros2_control',
            'controller':('ros2_control JointTrajectoryController (isaacsim.ros2.control in-process ControllerManager, external FollowJointTrajectory client)'
                if self.control=='ros2_control' else 'native_motor_targets_prototype'),'payload_constraints_to_tool':0,'solver_settings':settings,
            'asset_layers':[{'identifier':l.identifier,'sha256':hashlib.sha256(l.ExportToString().encode()).hexdigest()} for l in stage.GetUsedLayers()]})

        if self.control=='ros2_control':
            from sim.materialflow.ros2_arm import Ros2Arm
            self.ros2=Ros2Arm(self.robot_path,self.spec['joints'],self.output)

    def start_ros2_control(self,app,timeline,dt):
        """Bring up the ControllerManager before the plant clock starts (R1b design details)."""
        self.ros2_hold=self.ros2.start(app,timeline,dt)

    def close_ros2_control(self):
        if self.ff_trace:self.ff_trace.close();self.ff_trace=None
        if self.ros2:self.ros2.close()

    def _ros2_feedforward(self,next_frame):
        """Revision 14: the drives' velocity targets follow the rate of the reference the controller is tracking; the
        JointTrajectoryController keeps the position targets (sim/materialflow/arm_feedforward.py)."""
        from sim.materialflow.arm_feedforward import ros2_velocity_feedforward
        index,rate=ros2_velocity_feedforward(self.motion,self.ros2_start,self.ros2_sent,self.freeze_target is not None,next_frame,self.dt,len(self.idx))
        velocity=np.zeros((1,len(self.names)));velocity[0,self.idx]=rate;self.robot.set_dof_velocity_targets(velocity)
        # Criterion 4' (D3 doc section 8): read the targets back in the pre-step, right after they are set. Diagnostic only.
        pre_step=self.robot.get_dof_velocity_targets().numpy()[0,self.idx].astype(float)
        self.ff_last={'frame':next_frame,'index':index,'token':self.ros2_sent,'command':[float(x) for x in rate],
            'velocity_target_pre_step':pre_step.tolist()}

    def _ros2_feedforward_record(self,frame,v):
        """Revision 14 record: command, the drive velocity targets read back in the pre-step right after they were set
        (criterion 4') and after the step (criterion 4: the post-step write of the hardware interface has replaced them)."""
        import gzip
        if self.ff_trace is None:self.ff_trace=gzip.open(self.output/'ros2_velocity_feedforward.jsonl.gz','wt',encoding='utf-8',compresslevel=1)
        last=self.ff_last if self.ff_last and self.ff_last['frame']==frame else None
        readback=self.robot.get_dof_velocity_targets().numpy()[0,self.idx].astype(float)
        self.ff_trace.write(json.dumps({'frame':frame,'index':None if last is None else last['index'],'token':None if last is None else last['token'],
            'command':None if last is None else last['command'],'velocity_target_pre_step':None if last is None else last['velocity_target_pre_step'],
            'velocity_target':readback.tolist(),'joint_velocity':[float(x) for x in v]},separators=(',',':'))+'\n')

    def write(self,name,value):(self.output/name).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')

    def initialize(self,dt):
        self.dt=dt;self.encoder_rate=JointEncoderRate(dt);self.robot=Articulation(self.robot_path);self.names=list(self.robot.dof_names)
        if set(self.names)!=set(self.spec['joints']):raise ValueError('Unexpected arm DOFs')
        self.idx=[self.names.index(n) for n in self.spec['joints']];q=self.robot.get_dof_positions().numpy()[0,self.idx].astype(float)
        self.last_target=q.copy()
        if self.ros2:
            # dev_smoke_v1: the controller's hold is its last written target, not the value read at activation.
            self.ros2_hold=self.robot.get_dof_position_targets().numpy()[0,self.idx].astype(float);self.last_target=self.ros2_hold.copy()
        if self.job_bridge:return  # R3: HOME starts from the PLC's first HOME command, through the job server
        self._joint_motion('HOME:startup',q,np.array(self.arm_plan['home_joints_rad']),self.plan['motion_durations_s']['HOME'],0,'HOME')

    def _joint_motion(self,token,start,goal,duration,frame,name):
        self.motion={'token':token,'path':np.array([start,goal]),'goal_q':np.array(goal),'goal_pose':None,'start_frame':frame,'frames':round(duration/self.dt),'name':name}
        self.motion_token=token;self.stable_since=None;self.events.append({'frame':frame,'event':'motor_motion_started','token':token,'name':name,'duration_s':duration})

    def _target(self,name,lane):
        p=self.plan;T=np.eye(4)
        if name.startswith('PICK_'):
            center=np.array(p['pickup_centers_m'][lane],float);height={'PICK_HOVER':p['hover_above_body_m'],'PICK_LOW':0.,'PICK_CONTACT':p['contact_lift_m'],'PICK_CLEAR':p['hover_above_body_m']}[name]
            center[2]+=height;T[:3,3]=center
        else:
            center=np.array(p['q502_body_center_m'],float);center[2]=(p['q502_unload_tcp_z_m'] if name=='Q_LOW' else center[2]+p['hover_above_body_m']);T[:3,3]=center
        return T

    def _cartesian_path(self,start_T,target,q,points):
        relative=Rotation.from_matrix(start_T[:3,:3].T@target[:3,:3]).as_rotvec();path=[q.copy()]
        for u in np.linspace(0,1,points)[1:]:
            T=np.eye(4);T[:3,3]=(1-u)*start_T[:3,3]+u*target[:3,3];T[:3,:3]=start_T[:3,:3]@Rotation.from_rotvec(relative*u).as_matrix()
            q,_=self.fk.solve(np.linalg.inv(self.world_root)@T,q);path.append(q.copy())
        return np.array(path)

    def _preflight(self,q):
        # Test all near-workpiece Cartesian segments before the first body
        # reaches PICK, without moving or consulting a payload.
        lane=self.plan['target_body_id'][0];hover=self._target('PICK_HOVER',lane)
        q,_=self.fk.solve(np.linalg.inv(self.world_root)@hover,q);start=hover
        for name in ('PICK_LOW','PICK_CONTACT','PICK_CLEAR','Q_HOVER','Q_LOW','Q_RETRACT'):
            target=self._target(name,lane);path=self._cartesian_path(start,target,q,self.plan['cartesian_path_points']);q=path[-1];self.planned[name]={'path':path.tolist(),'start':start.tolist(),'target':target.tolist()};start=target
        self.write('robot_preflight_paths.json',self.planned)

    def apply(self,command,frame):
        if command['fault']:
            if self.freeze_target is None:self.freeze_target=self.last_target.copy()
            return
        self.mode=command['grip_mode']
        if command['motion'] is None or command['motion_token']==self.motion_token:return
        if self.world_root is None:raise ValueError('Arm frame not calibrated')
        q=self.robot.get_dof_positions().numpy()[0,self.idx].astype(float);target=self._target(command['motion'],command['lane']);start=self.world_root@self.fk.forward(q)
        goal,_=self.fk.solve(np.linalg.inv(self.world_root)@target,q)
        path=np.array([q,goal]) if command['motion']=='PICK_HOVER' else self._cartesian_path(start,target,q,self.plan['cartesian_path_points'])
        self.motion={'token':command['motion_token'],'path':path,'goal_q':goal,'goal_pose':target,'start_frame':frame,
            'frames':round(self.plan['motion_durations_s'][command['motion']]/self.dt),'name':command['motion']}
        self.motion_token=command['motion_token'];self.stable_since=None
        self.events.append({'frame':frame,'event':'motor_motion_started','token':self.motion_token,'name':command['motion'],'goal_world':target.tolist(),'path':path.tolist()})

    def job_scan(self,frame,qw):
        """R3: forward the PLC's raw command words with the measured joints; adopt the server's job, if any."""
        q=self.robot.get_dof_positions().numpy()[0,self.idx].astype(float)
        payload={'qw':list(qw),'q':q.tolist(),'dt':self.dt,'manifest':str(self.output/'manifest.json'),'urdf':str(self.output/'robot.urdf'),
                 'activation_hold':[float(x) for x in self.ros2_hold]}
        if self.world_root is not None:payload['calibration']={'world_root':self.world_root.tolist(),'tip':self.fk.tip.tolist()}
        job,wall=self.ros2.job_scan(frame,payload);self.job_wall_ms.append(wall)
        if job is None:return
        self.ros2_points=np.array(job['points']);self.ros2_start=job['start_frame'];self.ros2_sent=job['token']
        if job['kind']=='fault_hold':
            self.freeze_target=np.array(job['freeze_target']);return
        self.motion={'token':job['token'],'path':np.array(job['path']),'goal_q':np.array(job['goal_q']),
                     'goal_pose':None if job['goal_pose'] is None else np.array(job['goal_pose']),'start_frame':job['start_frame'],'frames':job['frames'],'name':job['name']}
        self.motion_token=job['token'];self.stable_since=None
        self.events.append({'frame':job['start_frame'],**job['event'],'decided_frame':frame,'ros2_start_s':job['start_s'],'ros2_ack_wall_ms':wall,'via':'robot_job_server'})

    def _ros2_send(self,next_frame):
        """Send the current motion (or the fault hold) once, decided at frame next_frame-1 (R1b request form)."""
        from isaacsim.core.simulation_manager import SimulationManager
        frame=next_frame-1;frozen=self.freeze_target is not None
        token=('FAULT_HOLD:%d'%frame) if frozen else self.motion['token']
        if (frozen and str(self.ros2_sent).startswith('FAULT_HOLD:')) or (not frozen and self.ros2_sent==self.motion['token']):return
        # Point 0 is the controller's current command, so it holds exactly until the start stamp.
        hold=self._ros2_reference(frame)
        start=frame+self.ros2.lead_frames
        if frozen:points=np.array([hold,self.freeze_target])
        else:
            motion=self.motion;n=motion['frames'];points=[hold]
            for i in range(1,n+1):
                u=i/n;u=10*u**3-15*u**4+6*u**5
                k=u*(len(motion['path'])-1);j=min(int(k),len(motion['path'])-2);a=k-j;points.append((1-a)*motion['path'][j]+a*motion['path'][j+1])
            points=np.array(points);motion['start_frame']=start
        now=SimulationManager.get_simulation_time();start_s=round((now+self.ros2.lead_frames*self.dt)/self.dt)*self.dt
        record=self.ros2.request(token,frame,start_s,self.dt,points,kind='fault_hold' if frozen else 'motion',name='FAULT_HOLD' if frozen else self.motion['name'])
        self.ros2_points=points;self.ros2_start=start;self.ros2_sent=token
        if not frozen:
            # path_preflight_r1: readers take the motion-start event's frame as the frame the motor starts; with ROS2 that
            # is the start stamp. The decision frame is kept alongside.
            started=next(e for e in reversed(self.events) if e.get('event')=='motor_motion_started' and e['token']==token)
            started.update(frame=start,decided_frame=frame,ros2_start_s=start_s,ros2_ack_wall_ms=record['ack_wall_ms'])

    def _ros2_reference(self,frame):
        if self.ros2_points is None:return np.array(self.ros2_hold)
        return self.ros2_points[max(0,min(len(self.ros2_points)-1,frame-self.ros2_start))]

    def before_physics(self,next_frame):
        motion=self.motion
        if self.ros2:
            # The JointTrajectoryController owns the arm targets; only the tool is commanded here.
            if not self.job_bridge:self._ros2_send(next_frame)
            if self.ros2_velocity_feedforward:self._ros2_feedforward(next_frame)
            self.tool.command(close=self.mode!='OPEN',lock=self.mode=='HOLD');self.tool.before_physics(self.dt)
            if self.mode=='SOFT':
                for attr in self.tool.jaw_force_attrs:attr.Set(self.plan['q502_soft_closing_force_N'])
            return
        if self.freeze_target is not None:target=self.freeze_target
        else:
            r=(next_frame-motion['start_frame'])/motion['frames'];u=max(0.,min(1.,r));u=10*u**3-15*u**4+6*u**5
            k=u*(len(motion['path'])-1);i=min(int(k),len(motion['path'])-2);a=k-i;target=(1-a)*motion['path'][i]+a*motion['path'][i+1]
        full=self.robot.get_dof_positions().numpy().copy();full[0,self.idx]=target;self.robot.set_dof_position_targets(full);self.last_target=np.array(target)
        if self.velocity_feedforward:
            # S0-2N Amendment 3: the drive's velocity target is the reference trajectory's own rate, so the joint damping
            # no longer opposes the commanded motion (position-only targets left the damping term braking every step).
            rate=np.zeros(len(self.idx))
            if self.freeze_target is None and 0.<r<1.:
                rate=(30*r**2-60*r**3+30*r**4)/(motion['frames']*self.dt)*(len(motion['path'])-1)*(np.asarray(motion['path'][i+1])-np.asarray(motion['path'][i]))
            velocity=np.zeros_like(full);velocity[0,self.idx]=rate;self.robot.set_dof_velocity_targets(velocity)
        self.tool.command(close=self.mode!='OPEN',lock=self.mode=='HOLD');self.tool.before_physics(self.dt)
        if self.mode=='SOFT':
            for attr in self.tool.jaw_force_attrs:attr.Set(self.plan['q502_soft_closing_force_N'])

    def read(self,frame):
        self.frame=frame;q=self.robot.get_dof_positions().numpy()[0,self.idx].astype(float);v=self.robot.get_dof_velocities().numpy()[0,self.idx].astype(float)
        reference=None
        if self.ros2:
            from isaacsim.core.simulation_manager import SimulationManager
            self.last_target=self.robot.get_dof_position_targets().numpy()[0,self.idx].astype(float)
            reference=self._ros2_reference(frame);self.ros2.record(frame,SimulationManager.get_simulation_time(),self.last_target.tolist(),[float(x) for x in reference],self.ros2_sent)
            if self.ros2_velocity_feedforward:self._ros2_feedforward_record(frame,v)
        encoder=self.encoder_rate.update(frame,q)
        measured=v if self.velocity_sensor=='solver_dof_velocity' else encoder
        F=BodyGripper.states(self.flange)[0];B=BodyGripper.states(self.base)[0];tool=self.tool.read();G=tool['carrier'];Tf=transform(F['p'],F['q']);Tb=transform(B['p'],B['q']);Tg=transform(G['p'],G['q'])
        done=False;goal=self.motion['goal_pose'] if self.motion else None;pose_error=None
        if self.motion and frame>=self.motion['start_frame']+self.motion['frames']:
            if goal is None:position_ok=float(np.max(np.abs(q-self.motion['goal_q'])))<self.arm_plan['joint_tolerance_rad']
            else:
                predicted=self.world_root@self.fk.forward(q);pose_error=[float(np.linalg.norm(predicted[:3,3]-goal[:3,3])),float(np.linalg.norm(Rotation.from_matrix(predicted[:3,:3]@goal[:3,:3].T).as_rotvec()))]
                position_ok=pose_error[0]<self.plan['cartesian_position_tolerance_m'] and pose_error[1]<self.plan['cartesian_rotation_tolerance_rad']
            stable=position_ok and measured is not None and float(np.max(np.abs(measured)))<self.plan['joint_velocity_tolerance_rad_s']
            self.stable_since=(frame if self.stable_since is None else self.stable_since) if stable else None
            done=self.stable_since is not None and frame-self.stable_since>=round(self.plan['motion_settle_s']/self.dt)
        if self.world_root is None and done:
            if np.linalg.norm(Tb[:3,3]-self.authored_base[:3,3])>self.arm_plan['mount_position_tolerance_m']:raise ValueError('Declared pedestal base moved')
            self.world_root=Tb@np.linalg.inv(self.base_fk.forward([]));self.correction=np.linalg.inv(self.fk.forward(q))@np.linalg.inv(self.world_root)@Tf;self.fk.tip=self.correction@self.T_FG
            self.write('robot_frame_calibration.json',{'frame':frame,'world_root':self.world_root.tolist(),'correction':self.correction.tolist(),'flange_to_grasp':self.T_FG.tolist(),'joints':q.tolist(),'base':B,'flange':F,'grasp':G})
            self._preflight(q)
        normal=self.jaw_sensor.get_contact_force_matrix(dt=self.dt).numpy();friction=np.zeros_like(normal)
        ff,_,counts,starts=self.jaw_sensor.get_friction_data(dt=self.dt);ff=ff.numpy();counts=counts.numpy();starts=starts.numpy()
        for i in range(normal.shape[0]):
            for j in range(normal.shape[1]):
                start=int(starts[i,j]);count=int(counts[i,j])
                if count:friction[i,j]=ff[start:start+count].sum(axis=0)
        points=None
        if self.record_contact_points:
            # S0-2N: every point contact of each touching jaw-body pair (force along the normal), for the ledge/other split.
            cf,cp,cn,cd,cc,cs=[v.numpy() for v in self.jaw_sensor.get_contact_force_data(dt=self.dt)];points=[]
            for i in range(normal.shape[0]):
                for j in range(normal.shape[1]):
                    start=int(cs[i,j]);count=int(cc[i,j])
                    if count:points.append({'jaw':i,'item_id':self.sensor_body_ids[j],'points':[{'force_N':float(cf[k,0]),'point_world_m':cp[k].astype(float).tolist(),
                        'normal':cn[k].astype(float).tolist(),'distance_m':float(cd[k,0])} for k in range(start,start+count)]})
        load=float(-(normal+friction)[:,:,2].sum()/self.plan['gravity_m_s2']);R=np.array(Gf.Matrix3d(Gf.Quatd(float(G['q'][0]),Gf.Vec3d(*G['q'][1:]))))
        relative=[(np.array(j['p'])-G['p'])@R.T for j in tool['jaws']];strokes=[abs(abs(p[1])-self.grip_plan['jaw_open_center_m']) for p in relative]
        predicted=self.world_root@self.fk.forward(q) if self.world_root is not None else None
        clear={}
        for lane,center in self.plan['pickup_centers_m'].items():
            clear[lane]=bool(predicted is not None and (np.linalg.norm(predicted[:2,3]-np.array(center[:2]))>self.plan['robot_clear_xy_m'] or predicted[2,3]+self.grip_plan['ledge_center_z_m']-self.grip_plan['ledge_size_m'][2]/2>center[2]+self.package['body_size_m'][2]/2+self.plan['robot_clear_above_product_m']))
        self.current={'frame':frame,'joints':q.tolist(),'joint_velocities':v.tolist(),'joint_targets':self.last_target.tolist(),'flange':F,'base':B,'tool':tool,
            'joint_encoder_velocities_rad_s':list(encoder) if encoder is not None else None,'settling_velocity_sensor':self.velocity_sensor,
            'motion_token':self.motion_token,'motion_done':bool(done and self.world_root is not None),'motion_pose_error_m_rad':pose_error,
            'grip_load_kg':load,'jaw_strokes_m':strokes,'jaws_closed':bool(min(strokes)>=self.plan['jaw_closed_stroke_m']),
            'jaws_open':bool(max(strokes)<self.plan['jaw_open_stroke_m']),'source_workspace_clear':clear,
            'jaw_normal_forces_N':normal.astype(float).tolist(),'jaw_friction_forces_N':friction.astype(float).tolist(),
            'predicted_grasp_world':predicted.tolist() if predicted is not None else None,'mode':self.mode,'actual_ROS2_control':self.ros2 is not None,
            'ros2_reference_targets':[float(x) for x in reference] if reference is not None else None}
        if points is not None:self.current['jaw_contact_points']=points
        return self.current

    def pick_candidates(self,items):
        """R4c: the single body resting at each pickup pose (the geometry robot.image uses), before any weigh claim."""
        p=self.plan;out={}
        for lane,center in p['pickup_centers_m'].items():
            candidates=[]
            for uid,b in items.items():
                pos=b['position_world_m'];q=b['orientation_wxyz'];yaw=math.atan2(2*(q[0]*q[3]+q[1]*q[2]),1-2*(q[2]**2+q[3]**2))
                if abs(pos[0]-center[0])<p['pickup_x_tolerance_m'] and abs(pos[1]-center[1])<p['pickup_y_tolerance_m'] and abs(pos[2]-center[2])<p['station_pose_z_tolerance_m'] and abs(yaw)<p['pickup_yaw_tolerance_rad'] and np.linalg.norm(b['velocity'][:3])<p['stationary_speed_m_s']:candidates.append(uid)
            out[lane]=candidates[0] if len(candidates)==1 else None
        return out

    def image(self,items,weigh_claims,control):
        r=self.current;p=self.plan;ready=[]
        for lane,center in p['pickup_centers_m'].items():
            candidates=[]
            for uid,b in items.items():
                pos=b['position_world_m'];q=b['orientation_wxyz'];yaw=math.atan2(2*(q[0]*q[3]+q[1]*q[2]),1-2*(q[2]**2+q[3]**2))
                if abs(pos[0]-center[0])<p['pickup_x_tolerance_m'] and abs(pos[1]-center[1])<p['pickup_y_tolerance_m'] and abs(pos[2]-center[2])<p['station_pose_z_tolerance_m'] and abs(yaw)<p['pickup_yaw_tolerance_rad'] and np.linalg.norm(b['velocity'][:3])<p['stationary_speed_m_s']:candidates.append(uid)
            if len(candidates)==1 and candidates[0] in weigh_claims[lane]:
                uid=candidates[0];ready.append(ReadyBody(uid,lane,float(weigh_claims[lane][uid]['reported_gross_kg'])))
        q_center=p['q502_body_center_m'];q_candidates=[]
        for uid,b in items.items():
            pos=b['position_world_m']
            if abs(pos[0]-q_center[0])<p['q502_position_tolerance_m'] and abs(pos[1]-q_center[1])<p['q502_position_tolerance_m'] and abs(pos[2]-q_center[2])<.005:q_candidates.append(uid)
        q_tag=q_candidates[0] if len(q_candidates)==1 else None;q_load=sum(b['handling_contact_forces_N'].get('Q502',[0,0,0])[2]+b['friction_forces_N'].get('Q502',[0,0,0])[2] for b in items.values())/p['gravity_m_s2']
        source_clear=False
        if control.lane:
            center=p['pickup_centers_m'][control.lane];beam=p['source_beam_z_m']
            source_clear=not any(abs(b['position_world_m'][0]-center[0])<.12 and abs(b['position_world_m'][1]-center[1])<.10 and b['aabb_min_world_m'][2]<=beam<=b['aabb_max_world_m'][2] for b in items.values())
        return HandlingImage(tuple(ready),r['motion_token'],r['motion_done'],r['jaws_closed'],r['jaws_open'],r['grip_load_kg'],bool(source_clear),q_tag,True,float(q_load),bool(q_tag and np.linalg.norm(items[q_tag]['velocity'][:3])<p['stationary_speed_m_s']),dict(r['source_workspace_clear']))

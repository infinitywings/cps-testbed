"""Physical under-base fingers; payload remains unconstrained by the tool.

Import after SimulationApp. The same tool can mount to an actual robot flange;
the optional world Z actuator is a contact/load calibration fixture only.
"""
import math
import numpy as np
from pxr import Gf,UsdGeom,UsdPhysics,UsdShade,PhysxSchema
from isaacsim.core.experimental.prims import RigidPrim


def rotation(q):return np.array(Gf.Matrix3d(Gf.Quatd(float(q[0]),Gf.Vec3d(*map(float,q[1:])))))


class BodyGripper:
    def __init__(self,stage,plan,*,position,orientation=(1,0,0,0),parent=None,parent_local_position=None,parent_local_rotation=None,friction=None):
        self.stage=stage;self.plan=plan;self.root='/World/BodyGripper';self.position=list(position);self.orientation=list(orientation)
        self.target_z=0.;self.goal_z=0.;self.z_velocity=0.;self.close=False;self.jaw_targets=[0.,0.]
        self.hold_lock=None;self.lock_request=False;self.locked=False;self.lock_settle=0;self.lock_events=[]
        self.speed=plan['carrier_speed_m_s'];self.mat=UsdShade.Material.Define(stage,self.root+'/ContactMaterial')
        material=UsdPhysics.MaterialAPI.Apply(self.mat.GetPrim());mu=plan['normal_friction'] if friction is None else friction
        material.CreateStaticFrictionAttr(mu);material.CreateDynamicFrictionAttr(mu);material.CreateRestitutionAttr(0.)
        self.tool_mass=plan['tool_density_kg_m3']*sum(math.prod(plan[k]) for k in ('bridge_size_m','post_size_m'))
        self.calibration_rod_mass=plan['tool_density_kg_m3']*math.prod(plan.get('calibration_rod_size_m',[0,0,0])) if parent is None else 0.
        self.jaw_mass=plan['tool_density_kg_m3']*sum(math.prod(plan[k]) for k in ('jaw_stem_size_m','ledge_size_m','jaw_knee_size_m','jaw_neck_size_m') if k in plan)
        self.tool_path=self.root+'/Carrier';self.rigid(self.tool_path,position,orientation,self.tool_mass+self.calibration_rod_mass)
        self.box(self.tool_path+'/Bridge',plan['bridge_center_m'],plan['bridge_size_m'],[.35,.5,.6])
        self.box(self.tool_path+'/Post',plan['post_center_m'],plan['post_size_m'],[.35,.5,.6])
        self.z_attr=None
        if parent is None:
            if self.calibration_rod_mass:
                self.box(self.tool_path+'/ActuatorRod',plan['calibration_rod_center_m'],plan['calibration_rod_size_m'],[.55,.6,.65])
                # A hollow fixed guide avoids replacing a mechanical support
                # with an unexplained suspended tool or an intersecting box.
                x,y,z=position;housing_z=z+plan['calibration_housing_center_above_initial_tcp_m'];length=plan['calibration_housing_length_m']
                outer=plan['calibration_housing_outer_m'];inner=plan['calibration_housing_inner_m'];wall=(outer-inner)/2
                for sign,name in [(-1,'Minus'),(1,'Plus')]:
                    self.box(self.root+'/Frame/HousingX'+name,[x+sign*(inner+wall)/2,y,housing_z],[wall,outer,length],[.25,.35,.4])
                    self.box(self.root+'/Frame/HousingY'+name,[x,y+sign*(inner+wall)/2,housing_z],[inner,wall,length],[.25,.35,.4])
                    self.box(self.root+'/Frame/Post'+name,[x+sign*.35,y+.12,.75],[.05,.05,1.5],[.25,.35,.4])
                self.box(self.root+'/Frame/Crossmember',[x,y+.12,1.525],[.8,.05,.05],[.25,.35,.4])
                self.box(self.root+'/Frame/HousingMount',[x,y+.06,1.525],[.10,.17,.05],[.25,.35,.4])
            j=UsdPhysics.PrismaticJoint.Define(stage,self.root+'/Joints/CalibrationZ');j.CreateBody1Rel().SetTargets([self.tool_path]);j.CreateAxisAttr('Z')
            j.CreateLocalPos0Attr(Gf.Vec3f(*map(float,position)));j.CreateLocalPos1Attr(Gf.Vec3f(0,0,0));j.CreateLowerLimitAttr(plan['pickup_carrier_offset_m']-.01);j.CreateUpperLimitAttr(.01)
            self.z_attr,_=self.drive(j,plan['carrier_stiffness_N_m'],plan['carrier_damping_N_s_m'],plan['carrier_force_limit_N'])
        else:
            if parent_local_position is None or parent_local_rotation is None:raise ValueError('Explicit calibrated flange mount required')
            j=UsdPhysics.FixedJoint.Define(stage,self.root+'/Joints/FlangeMount');j.CreateBody0Rel().SetTargets([parent]);j.CreateBody1Rel().SetTargets([self.tool_path])
            j.CreateLocalPos0Attr(Gf.Vec3f(*map(float,parent_local_position)));j.CreateLocalRot0Attr(Gf.Quatf(float(parent_local_rotation[0]),Gf.Vec3f(*map(float,parent_local_rotation[1:]))))
            j.CreateLocalPos1Attr(Gf.Vec3f(0,0,0));j.CreateLocalRot1Attr(Gf.Quatf(1,0,0,0));j.CreateExcludeFromArticulationAttr(True)
        self.jaw_paths=[];self.jaw_attrs=[];self.jaw_force_attrs=[];self.jaw_drives=[]
        R=rotation(orientation)
        for sign,name in [(-1,'Minus'),(1,'Plus')]:
            path=self.root+'/Jaw'+name;self.jaw_paths.append(path)
            p=np.array(position)+np.array([0,sign*plan['jaw_open_center_m'],0])@R
            self.rigid(path,p,orientation,self.jaw_mass)
            self.box(path+'/Stem',[0,0,plan['jaw_stem_center_z_m']],plan['jaw_stem_size_m'],[.55,.6,.65])
            if 'jaw_knee_size_m' in plan:self.box(path+'/Knee',[0,sign*plan['jaw_knee_outward_offset_m'],plan['jaw_knee_center_z_m']],plan['jaw_knee_size_m'],[.55,.6,.65])
            if 'jaw_neck_size_m' in plan:self.box(path+'/Neck',[0,sign*plan['jaw_neck_outward_offset_m'],plan['jaw_neck_center_z_m']],plan['jaw_neck_size_m'],[.55,.6,.65])
            ledge_y=-sign*(plan['jaw_stem_size_m'][1]/2+plan['ledge_size_m'][1]/2)
            self.box(path+'/Ledge',[0,ledge_y,plan['ledge_center_z_m']],plan['ledge_size_m'],[.2,.65,.5])
            j=UsdPhysics.PrismaticJoint.Define(stage,self.root+'/Joints/Jaw'+name);j.CreateBody0Rel().SetTargets([self.tool_path]);j.CreateBody1Rel().SetTargets([path]);j.CreateAxisAttr('Y')
            j.CreateLocalPos0Attr(Gf.Vec3f(0,sign*plan['jaw_open_center_m'],0));j.CreateLocalPos1Attr(Gf.Vec3f(0,0,0))
            j.CreateLowerLimitAttr(min(0,-sign*plan['jaw_stroke_m']));j.CreateUpperLimitAttr(max(0,-sign*plan['jaw_stroke_m']));j.CreateExcludeFromArticulationAttr(True)
            target,force=self.drive(j,plan['jaw_stiffness_N_m'],plan['jaw_damping_N_s_m'],plan['jaw_force_limit_N'])
            self.jaw_attrs.append(target);self.jaw_force_attrs.append(force);self.jaw_drives.append(UsdPhysics.DriveAPI(j.GetPrim(),'linear'))
        self.tool=RigidPrim([self.tool_path]);self.jaws=RigidPrim(self.jaw_paths)

    def rigid(self,path,position,orientation,mass):
        g=UsdGeom.Xform.Define(self.stage,path);g.AddTranslateOp().Set(Gf.Vec3d(*map(float,position)))
        g.AddOrientOp().Set(Gf.Quatf(float(orientation[0]),Gf.Vec3f(*map(float,orientation[1:]))))
        UsdPhysics.RigidBodyAPI.Apply(g.GetPrim());UsdPhysics.MassAPI.Apply(g.GetPrim()).CreateMassAttr(mass)
        p=PhysxSchema.PhysxRigidBodyAPI.Apply(g.GetPrim());p.CreateSleepThresholdAttr(0.);p.CreateEnableCCDAttr(True)
        PhysxSchema.PhysxContactReportAPI.Apply(g.GetPrim()).CreateThresholdAttr(0.)

    def box(self,path,position,size,color):
        g=UsdGeom.Cube.Define(self.stage,path);g.CreateSizeAttr(1);g.AddTranslateOp().Set(Gf.Vec3d(*map(float,position)));g.AddScaleOp().Set(Gf.Vec3d(*map(float,size)));g.CreateDisplayColorAttr([Gf.Vec3f(*color)])
        UsdPhysics.CollisionAPI.Apply(g.GetPrim());p=PhysxSchema.PhysxCollisionAPI.Apply(g.GetPrim());p.CreateContactOffsetAttr(self.plan['contact_offset_m']);p.CreateRestOffsetAttr(self.plan['rest_offset_m'])
        UsdShade.MaterialBindingAPI.Apply(g.GetPrim()).Bind(self.mat,UsdShade.Tokens.weakerThanDescendants,'physics');return g.GetPrim()

    @staticmethod
    def drive(joint,stiffness,damping,maximum):
        d=UsdPhysics.DriveAPI.Apply(joint.GetPrim(),'linear');d.CreateTypeAttr('force');d.CreateStiffnessAttr(stiffness);d.CreateDampingAttr(damping)
        return d.CreateTargetPositionAttr(0.),d.CreateMaxForceAttr(maximum)

    def set_hold_lock(self,profile):
        """S0-2N Amendment 2: a declared self-locking hold (configs/design/grip_hold_lock_v1.json).

        After a HOLD close has finished its stroke ramp and both jaws have stopped, each jaw drive is re-targeted at its own
        measured position plus a small inward preload and stiffened, as a non-back-drivable (worm or lead-screw) jaw drive
        holds where it stalled. The payload stays unconstrained: the jaws still carry it only through contact. Any non-HOLD
        command (OPEN, SOFT, or the actuator-level forced release) restores the force-limited drive at once."""
        engage='engage_jaw_position_range_below_m' if 'engage_jaw_position_range_below_m' in profile else 'engage_jaw_speed_below_m_s'
        for k in ('lock_stiffness_N_m','lock_damping_N_s_m','lock_force_limit_N','preload_N',engage,'engage_settle_s'):
            if not(isinstance(profile[k],(int,float)) and math.isfinite(profile[k]) and profile[k]>0):raise ValueError('Invalid hold-lock '+k)
        self.hold_lock=profile

    def joint_states(self):
        """Measured jaw joint positions and speeds along the jaw axis (carrier frame), as from the jaw encoders."""
        c=self.states(self.tool)[0];R=rotation(c['q']);out=[]
        for i,(sign,j) in enumerate(zip((-1,1),self.states(self.jaws))):
            local=(np.array(j['p'])-np.array(c['p']))@R.T;v=(np.array(j['v'])-np.array(c['v']))@R.T
            out.append((float(local[1]-sign*self.plan['jaw_open_center_m']),float(v[1])))
        return out

    def _unlock(self):
        for d in self.jaw_drives:d.GetStiffnessAttr().Set(self.plan['jaw_stiffness_N_m']);d.GetDampingAttr().Set(self.plan['jaw_damping_N_s_m'])
        self.locked=False;self.lock_settle=0;self.lock_window=[];self.lock_events.append({'event':'unlock','jaw_targets_m':self.jaw_targets.copy()})

    def command(self,*,close,z=None,speed=None,lock=False):
        if type(close) is not bool or type(lock) is not bool:raise ValueError('Boolean jaw command required')
        self.lock_request=bool(close and lock)
        if z is not None:
            if self.z_attr is None or not math.isfinite(z) or not self.plan['pickup_carrier_offset_m']<=z<=0:raise ValueError('Invalid calibration Z request')
            self.goal_z=z
        if speed is not None:
            if not math.isfinite(speed) or not 0<speed<=self.plan['carrier_speed_m_s']:raise ValueError('Invalid actuator speed')
            self.speed=speed
        self.close=close

    def before_physics(self,dt):
        if self.z_attr is not None:
            delta=self.goal_z-self.target_z;a=self.plan['carrier_acceleration_m_s2']
            desired=math.copysign(min(self.speed,math.sqrt(2*a*abs(delta))),delta) if delta else 0.
            self.z_velocity+=max(-a*dt,min(a*dt,desired-self.z_velocity));step=self.z_velocity*dt
            if abs(step)>=abs(delta):self.target_z=self.goal_z;self.z_velocity=0.
            else:self.target_z+=step
            self.z_attr.Set(self.target_z)
        if self.locked and not self.lock_request:self._unlock()
        if self.locked:
            for attr in self.jaw_force_attrs:attr.Set(self.hold_lock['lock_force_limit_N'])
            return
        ramped=True
        for i,sign in enumerate((-1,1)):
            self.jaw_force_attrs[i].Set(self.plan['jaw_force_limit_N'] if self.close else self.plan.get('jaw_open_force_limit_N',self.plan['jaw_force_limit_N']))
            goal=-sign*self.plan['jaw_stroke_m']*self.close;delta=goal-self.jaw_targets[i]
            self.jaw_targets[i]+=max(-self.plan['jaw_speed_m_s']*dt,min(self.plan['jaw_speed_m_s']*dt,delta));self.jaw_attrs[i].Set(self.jaw_targets[i])
            ramped=ramped and abs(self.jaw_targets[i]-goal)<1e-9
        if self.hold_lock and self.lock_request and ramped:
            lock=self.hold_lock;states=self.joint_states();window=round(lock['engage_settle_s']/dt)
            if 'engage_jaw_position_range_below_m' in lock:
                # v2: the jaws chatter at the step rate (several mm/s) while their positions hold within microns, so
                # stillness is judged on the position range over the settle window, not on the instantaneous speed.
                self.lock_window=(getattr(self,'lock_window',[])+[[q for q,_ in states]])[-window:]
                spread=max(max(w[i] for w in self.lock_window)-min(w[i] for w in self.lock_window) for i in range(2))
                self.lock_settle=len(self.lock_window) if spread<lock['engage_jaw_position_range_below_m'] else 0
            else:self.lock_settle=self.lock_settle+1 if max(abs(v) for _,v in states)<lock['engage_jaw_speed_below_m_s'] else 0
            if self.lock_settle>=window:
                for i,(sign,(q,_)) in enumerate(zip((-1,1),states)):
                    lo,hi=min(0,-sign*self.plan['jaw_stroke_m']),max(0,-sign*self.plan['jaw_stroke_m'])
                    self.jaw_targets[i]=max(lo,min(hi,q-sign*lock['preload_N']/lock['lock_stiffness_N_m']));self.jaw_attrs[i].Set(self.jaw_targets[i])
                    self.jaw_drives[i].GetStiffnessAttr().Set(lock['lock_stiffness_N_m']);self.jaw_drives[i].GetDampingAttr().Set(lock['lock_damping_N_s_m'])
                    self.jaw_force_attrs[i].Set(lock['lock_force_limit_N'])
                self.locked=True;self.lock_window=[];self.lock_events.append({'event':'lock','jaw_positions_m':[q for q,_ in states],'jaw_targets_m':self.jaw_targets.copy()})

    @staticmethod
    def states(view):
        p,q=view.get_world_poses();v,w=view.get_velocities();p=p.numpy();q=q.numpy();v=v.numpy();w=w.numpy()
        return [{'p':p[i].astype(float).tolist(),'q':q[i].astype(float).tolist(),'v':v[i].astype(float).tolist(),'w':w[i].astype(float).tolist()} for i in range(len(p))]

    def read(self):
        return {'carrier':self.states(self.tool)[0],'jaws':self.states(self.jaws),'jaw_masses_kg':self.jaws.get_masses().numpy().astype(float).reshape(-1).tolist(),
            'carrier_mass_kg':float(self.tool.get_masses().numpy().reshape(-1)[0]),'target_z_m':self.target_z,'jaw_targets_m':self.jaw_targets.copy(),
            'jaw_force_limits_N':[float(v.Get()) for v in self.jaw_force_attrs],'hold_locked':self.locked if self.hold_lock else None}

"""Native finite lid feed, guided landing, driven press and physical retainer.

Import after SimulationApp starts. The controller image and private physical
retention witnesses are separate. No method sets a payload pose or velocity.
"""
import math
import numpy as np
from pxr import Gf,UsdGeom,UsdPhysics,UsdShade,PhysxSchema,PhysicsSchemaTools
from isaacsim.core.experimental.prims import RigidPrim
from omni.physx import get_physx_interface
from omni.physx.bindings._physx import SimulationEvent
from .capping import CapReading,ReferenceRetainer
from .dry_chain import BeltDrive


def rotation(q):return np.array(Gf.Matrix3d(Gf.Quatd(float(q[0]),Gf.Vec3d(*map(float,q[1:])))))


def seat_geometry(body,lid,package,plan):
    bp=np.array(body['p']);lp=np.array(lid['p']);br=rotation(body['q']);lr=rotation(lid['q'])
    x,y,z=package['body_size_m'];sx,sy,sz=package['lid_size_m'];rim=package['lid_skirt_width_m']
    underside=sz/2-package['lid_membrane_m']
    corners=[(np.array([a*x/2,b*y/2,z/2])@br+bp-lp)@lr.T for a in (-1,1) for b in (-1,1)]
    margin=plan['seat_corner_margin_m']
    return {'seated':bool(np.dot(br[2],lr[2])>.9999 and all(abs(c[0])<sx/2-rim-margin and abs(c[1])<sy/2-rim-margin and abs(c[2]-underside)<plan['seat_z_tolerance_m'] for c in corners)),
        'rim_corners_in_lid_m':[c.tolist() for c in corners],
        'relative_p_body_m':((lp-bp)@br.T).tolist(),'up_dot':float(np.dot(br[2],lr[2]))}


class CapperScene:
    def __init__(self,stage,plan,package,body_paths,lane='A',x=2.6,y=-.35,lids=None,weak=False):
        self.stage=stage;self.plan=plan;self.package=package;self.body_paths=dict(body_paths)
        self.body_ids=list(body_paths);self.lane=lane;self.x=x;self.y=y;self.sign=1 if lane=='A' else -1
        self.root='/World/Capper_'+lane;self.axes={};self.goals={};self.targets={};self.last_command=None
        self.frame=0;self.events=[];self.break_pending=[];self.law=ReferenceRetainer(plan);self.weak=weak
        self._arrived=set();self._departed=set();self._dry_events=[];self.last=None
        self.mat=UsdShade.Material.Define(stage,self.root+'/ContactMaterial')
        m=UsdPhysics.MaterialAPI.Apply(self.mat.GetPrim());m.CreateStaticFrictionAttr(.6);m.CreateDynamicFrictionAttr(.5);m.CreateRestitutionAttr(0)
        # Slotted support: the body index stop travels through the actual4mm gap.
        self.support_path=self.root+'/BodySupport';support=UsdGeom.Xform.Define(stage,self.support_path)
        UsdPhysics.RigidBodyAPI.Apply(support.GetPrim()).CreateKinematicEnabledAttr(True)
        self.box(self.support_path+'/Downstream',[x-.16675,y,.775],[.1665,.24,.05],[.4,.5,.55])
        self.box(self.support_path+'/Upstream',[x+.08525,y,.775],[.3295,.24,.05],[.4,.5,.55])
        surface=PhysxSchema.PhysxSurfaceVelocityAPI.Apply(support.GetPrim());surface.CreateSurfaceVelocityLocalSpaceAttr(False)
        self.body_belt_attr=surface.CreateSurfaceVelocityAttr(Gf.Vec3f(0,0,0))
        # External source is a pair of powered rails, with a real center slot.
        self.source_attrs=[];self.source_filters=[]
        lo,hi=plan['source_inner_s_m'],plan['source_outer_s_m'];top=plan['source_top_z_m']
        for s,name in [(-1,'Minus'),(1,'Plus')]:
            rail=self.root+'/SourceRail'+name;self.source_filters.append(rail)
            prim=self.box(rail,[x+s*plan['source_rail_x_m'],self.y_at((lo+hi)/2),top-.01],[plan['source_rail_width_m'],hi-lo,.02],[.3,.4,.5])
            UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
            a=PhysxSchema.PhysxSurfaceVelocityAPI.Apply(prim);a.CreateSurfaceVelocityLocalSpaceAttr(False)
            self.source_attrs.append(a.CreateSurfaceVelocityAttr(Gf.Vec3f(0,0,0)))
            self.box(self.root+'/LidGuide'+name,[x+s*(plan['guide_inner_x_m']+.001),self.y_at((hi-.07)/2),plan['guide_bottom_z_m']+.0125],
                     [.002,hi+.07,.025],[.5,.55,.6])
        self.box(self.root+'/LidNestStop',[x,self.y_at(plan['lid_nest_stop_s_m']-.005),plan['guide_bottom_z_m']+.0125],[.18,.01,.025],[.6,.25,.2])
        self.source_drive=BeltDrive(.2)
        self.linear('BodyStop',[x-.0815,y,.82],'Z',(-.08,0),.05,.08,50,shape=[.003,.08,.04])
        self.linear('SourceStop',[x,self.y_at(plan['source_stop_s_m']-.003),.8875],'Z',(-.04,0),.03,.08,15,shape=[.11,.006,.012])
        self.linear('ShuttleY',[x,self.y_at(plan['pusher_home_s_m']),plan['pusher_raised_z_m']],'Y',
                    (min(0,-self.sign*plan['pusher_travel_m']),max(0,-self.sign*plan['pusher_travel_m'])),.15,plan['pusher_speed_m_s'],15)
        self.linear('ShuttleZ',[x,self.y_at(plan['pusher_home_s_m']),plan['pusher_raised_z_m']],'Z',(-plan['pusher_z_stroke_m'],0),.05,.08,15,
                    parent=self.axes['ShuttleY']['path'],shape=[.10,.01,.005])
        self.roller_paths=[]
        for s,name in [(-1,'Minus'),(1,'Plus')]:
            self.linear('Finger'+name,[x+s*plan['finger_x_m'],y,plan['finger_top_z_m']-.001],'X',(min(0,s*plan['finger_travel_m']),max(0,s*plan['finger_travel_m'])),.02,.06,10,shape=[.002,plan['finger_length_m'],.002])
            self.linear('Guide'+name,[x,y+s*plan['body_guide_offset_m'],.83],'Y',(min(0,-s*plan['body_guide_stroke_m']),max(0,-s*plan['body_guide_stroke_m'])),.2,.09,15)
            path=self.root+'/GuideRoller'+name;self.roller_paths.append(path)
            g=UsdGeom.Cylinder.Define(stage,path);g.CreateRadiusAttr(.01);g.CreateHeightAttr(.08);g.CreateAxisAttr('X')
            g.AddTranslateOp().Set(Gf.Vec3d(x,y+s*plan['body_guide_offset_m'],.83));g.CreateDisplayColorAttr([Gf.Vec3f(.45,.5,.6)])
            self.collision(g.GetPrim());UsdPhysics.RigidBodyAPI.Apply(g.GetPrim());UsdPhysics.MassAPI.Apply(g.GetPrim()).CreateMassAttr(.02)
            j=UsdPhysics.RevoluteJoint.Define(stage,self.root+'/Bearing'+name)
            j.CreateBody0Rel().SetTargets([self.axes['Guide'+name]['path']]);j.CreateBody1Rel().SetTargets([path]);j.CreateAxisAttr('X')
            j.CreateLocalPos0Attr(Gf.Vec3f(0,0,0));j.CreateLocalPos1Attr(Gf.Vec3f(0,0,0))
        self.linear('Head',[x,y,plan['platen_home_z_m']],'Z',(-plan['platen_stroke_m'],0),.3,plan['platen_speed_m_s'],15)
        hp=self.axes['Head']['path']
        self.box(hp+'/XMinus',[-.079,0,0],[.008,.126,.012],[.3,.55,.65]);self.box(hp+'/XPlus',[.079,0,0],[.008,.126,.012],[.3,.55,.65])
        self.box(hp+'/YMinus',[0,-.059,0],[.15,.008,.012],[.3,.55,.65]);self.box(hp+'/YPlus',[0,.059,0],[.15,.008,.012],[.3,.55,.65])
        PhysxSchema.PhysxContactReportAPI.Apply(stage.GetPrimAtPath(hp)).CreateThresholdAttr(0.)
        self.lid_paths={};sx,sy,sz=package['lid_size_m'];mem=package['lid_membrane_m'];t=package['lid_skirt_width_m'];h=sz-mem
        n=plan['lids_per_lane'] if lids is None else lids
        for i in range(n):
            uid=f'L{lane}{i:03d}';path=self.root+'/Lids/'+uid;self.lid_paths[uid]=path
            g=UsdGeom.Xform.Define(stage,path);g.AddTranslateOp().Set(Gf.Vec3d(x,self.y_at(plan['source_first_s_m']+i*plan['source_pitch_m']),top+sz/2))
            UsdPhysics.RigidBodyAPI.Apply(g.GetPrim());UsdPhysics.MassAPI.Apply(g.GetPrim()).CreateMassAttr(package['lid_tare_kg'])
            a=PhysxSchema.PhysxRigidBodyAPI.Apply(g.GetPrim());a.CreateEnableCCDAttr(True);a.CreateSleepThresholdAttr(0.)
            PhysxSchema.PhysxContactReportAPI.Apply(g.GetPrim()).CreateThresholdAttr(0.)
            self.box(path+'/Membrane',[0,0,sz/2-mem/2],[sx,sy,mem],[.7,.75,.8])
            for sign,name in [(-1,'Minus'),(1,'Plus')]:
                self.box(path+'/SkirtX'+name,[sign*(sx/2-t/2),0,-mem/2],[t,sy,h],[.7,.75,.8])
                self.box(path+'/SkirtY'+name,[0,sign*(sy/2-t/2),-mem/2],[sx-2*t,t,h],[.7,.75,.8])
        self.lid_ids=list(self.lid_paths)
        self.mechanics=RigidPrim([v['path'] for v in self.axes.values()]);self.rollers=RigidPrim(self.roller_paths)
        self.bodies=RigidPrim(list(body_paths.values()))
        self.contact_paths=list(body_paths.values())+self.source_filters+[self.axes[k]['path'] for k in ('FingerMinus','FingerPlus','ShuttleZ','SourceStop','Head')]
        self.lids=RigidPrim(list(self.lid_paths.values()),contact_filter_paths=self.contact_paths,max_contact_count=8192) if self.lid_ids else None
        self.head=RigidPrim([hp],contact_filter_paths=list(body_paths.values())+list(self.lid_paths.values()),max_contact_count=8192)
        stream=get_physx_interface().get_simulation_event_stream_v2()
        def on_event(e):
            if e.type==int(SimulationEvent.JOINT_BREAK):
                path=str(PhysicsSchemaTools.decodeSdfPath(e.payload['jointPath'][0],e.payload['jointPath'][1]))
                if path.startswith(self.root+'/Fasteners/'):self.break_pending.append(path)
        self._break_subscription=stream.create_subscription_to_pop(on_event)

    def y_at(self,s):return self.y+self.sign*s

    def collision(self,prim):
        UsdPhysics.CollisionAPI.Apply(prim);a=PhysxSchema.PhysxCollisionAPI.Apply(prim)
        a.CreateContactOffsetAttr(self.plan['contact_offset_m']);a.CreateRestOffsetAttr(self.plan['rest_offset_m'])
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(self.mat,UsdShade.Tokens.weakerThanDescendants,'physics')

    def box(self,path,center,size,color):
        g=UsdGeom.Cube.Define(self.stage,path);g.CreateSizeAttr(1);g.AddTranslateOp().Set(Gf.Vec3d(*map(float,center)));g.AddScaleOp().Set(Gf.Vec3d(*map(float,size)))
        g.CreateDisplayColorAttr([Gf.Vec3f(*color)]);self.collision(g.GetPrim());return g.GetPrim()

    def linear(self,key,center,axis,limits,mass,speed,max_force,parent=None,shape=None):
        path=self.root+'/Mechanisms/'+key
        if shape:prim=self.box(path,center,shape,[.5,.55,.6])
        else:
            g=UsdGeom.Xform.Define(self.stage,path);g.AddTranslateOp().Set(Gf.Vec3d(*map(float,center)));prim=g.GetPrim()
        UsdPhysics.RigidBodyAPI.Apply(prim);UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(mass)
        PhysxSchema.PhysxRigidBodyAPI.Apply(prim).CreateSleepThresholdAttr(0.)
        j=UsdPhysics.PrismaticJoint.Define(self.stage,self.root+'/Joints/'+key);j.CreateBody1Rel().SetTargets([path]);j.CreateAxisAttr(axis)
        if parent:j.CreateBody0Rel().SetTargets([parent]);p0=[0,0,0]
        else:p0=center
        j.CreateLocalPos0Attr(Gf.Vec3f(*map(float,p0)));j.CreateLocalPos1Attr(Gf.Vec3f(0,0,0));j.CreateLowerLimitAttr(limits[0]);j.CreateUpperLimitAttr(limits[1])
        d=UsdPhysics.DriveAPI.Apply(j.GetPrim(),'linear');d.CreateTypeAttr('force');d.CreateStiffnessAttr(5000.);d.CreateDampingAttr(100.);d.CreateMaxForceAttr(max_force)
        self.axes[key]={'path':path,'axis':axis,'reference':list(center),'speed':speed,'attr':d.CreateTargetPositionAttr(0.)};self.targets[key]=0.;self.goals[key]=0.

    def command(self,c):
        self.last_command=c
        if c['hold']:return
        p=self.plan
        self.goals.update(BodyStop=-p['body_stop_stroke_m']*c['body_stop_down'],SourceStop=-.04*c['source_stop_down'],
            ShuttleZ=-p['pusher_z_stroke_m']*c['pusher_down'],Head=-p['platen_stroke_m']*c['head_down'])
        travel={'home':0.,'feed':p['pusher_travel_m'],'relieve':p['pusher_travel_m']-p['pusher_relieve_m']}[c['pusher_position']]
        self.goals['ShuttleY']=-self.sign*travel
        for s,name in [(-1,'Minus'),(1,'Plus')]:
            self.goals['Finger'+name]=s*p['finger_travel_m']*c['fingers_out'];self.goals['Guide'+name]=-s*p['body_guide_stroke_m']*c['guides_close']

    def before_physics(self,dt,base_belt_speed=0.):
        c=self.last_command
        for key,a in self.axes.items():
            if not c or not c['hold']:
                self.targets[key]+=max(-a['speed']*dt,min(a['speed']*dt,self.goals[key]-self.targets[key]))
            a['attr'].Set(self.targets[key])
        speed=self.source_drive.step(self.plan['source_speed_m_s'] if c and c['source_belt'] and not c['hold'] else 0.,dt)
        for attr in self.source_attrs:attr.Set(Gf.Vec3f(0,-self.sign*speed,0))
        v=.01 if c and c['creep'] else base_belt_speed;self.body_belt_attr.Set(Gf.Vec3f(-v,0,0))

    @staticmethod
    def states(view,ids):
        p,q=view.get_world_poses();v,w=view.get_velocities();p=p.numpy();q=q.numpy();v=v.numpy();w=w.numpy()
        return {uid:{'p':p[i].astype(float).tolist(),'q':q[i].astype(float).tolist(),'v':v[i].astype(float).tolist(),'w':w[i].astype(float).tolist()} for i,uid in enumerate(ids)}

    @staticmethod
    def forces(view,dt):
        normal=view.get_contact_force_matrix(dt=dt).numpy();friction=np.zeros_like(normal)
        f,_,counts,starts=view.get_friction_data(dt=dt);f=f.numpy();counts=counts.numpy();starts=starts.numpy()
        for i in range(normal.shape[0]):
            for j in range(normal.shape[1]):
                st=int(starts[i,j]);n=int(counts[i,j])
                if n:friction[i,j]=f[st:st+n].sum(axis=0)
        return normal,friction

    def read(self,frame,dt):
        self.frame=frame
        for path in self.break_pending:
            self.law.broken(path,frame)
            if self.stage.GetPrimAtPath(path):self.stage.RemovePrim(path)
        self.break_pending.clear()
        bodies=self.states(self.bodies,self.body_ids);lids=self.states(self.lids,self.lid_ids) if self.lids else {};mech=self.states(self.mechanics,list(self.axes))
        contact,friction=self.forces(self.lids,dt) if self.lids else (np.zeros((0,len(self.contact_paths),3)),np.zeros((0,len(self.contact_paths),3)))
        hn,hf=self.forces(self.head,dt);head_force=float((hn+hf)[0,:,2].sum())
        geometries={}
        for i,lid in enumerate(self.lid_ids):
            for j,body in enumerate(self.body_ids):
                if np.linalg.norm(np.array(lids[lid]['p'])-np.array(bodies[body]['p']))>.2:continue
                geom=seat_geometry(bodies[body],lids[lid],self.package,self.plan);geometries[body+':'+lid]=geom
                force=float(np.dot(contact[i,j],rotation(bodies[body]['q'])[2]));speed=float(np.linalg.norm(np.array(lids[lid]['v'])-bodies[body]['v']))
                geom.update(compression_N=force,relative_speed_m_s=speed)
                self.law.observe(frame,dt,body,lid,geom['seated'],force,speed,lambda b,l:self.create_fastener(b,l,bodies[b],lids[l]))
            lp=lids[lid]['p'];r=rotation(lids[lid]['q']);sx,sy,sz=self.package['lid_size_m']
            bounds=[(np.array([a*sx/2,b*sy/2,c*sz/2])@r+lp).tolist() for a in (-1,1) for b in (-1,1) for c in (-1,1)]
            source_s=[self.sign*(v[1]-self.y) for v in bounds];max_z=max(v[2] for v in bounds)
            if min(source_s)<self.plan['source_inner_s_m'] and lid not in self._departed:
                self._departed.add(lid);self._dry_events.append({'event':'lid_source_boundary_departure','frame':frame,'lid_id':lid,'p':lp,'q':lids[lid]['q']})
            ps=self.sign*(mech['ShuttleZ']['p'][1]-self.y)-.005
            released=ps-max(source_s)>.005 or mech['ShuttleZ']['p'][2]-.0025>max_z+.005
            supported=float((contact+friction)[i,:,2].sum())>.25*self.package['lid_tare_kg']*9.81
            if (lid in self._departed and lid not in self._arrived and max(source_s)<self.plan['source_inner_s_m']
                    and abs(self.sign*(lp[1]-self.y))<.003 and abs(lp[0]-self.x)<.003 and released and supported):
                self._arrived.add(lid);self._dry_events.append({'event':'lid_nest_supported_receipt','frame':frame,'lid_id':lid,'p':lp,'q':lids[lid]['q'],'support_N':float((contact+friction)[i,:,2].sum()),'released_from_pusher':True})
        raw={'frame':frame,'bodies':bodies,'lids':lids,'mechanisms':mech,'geometries':geometries,'head_force_N':head_force,
             'lid_normal_forces_N':contact.astype(float).tolist(),'lid_friction_forces_N':friction.astype(float).tolist(),'contact_paths':self.contact_paths,'joint_targets_m':self.targets.copy(),
             'head_normal_force_N':hn[0].sum(axis=0).astype(float).tolist(),'head_friction_force_N':hf[0].sum(axis=0).astype(float).tolist(),
             'lid_source_custody':{lid:('CAP_NEST' if lid in self._arrived else ('TRANSIT' if lid in self._departed else 'EXTERNAL_LID_SOURCE')) for lid in self.lid_ids},
             'retainers':dict(self.law.records),'roller_angular_velocity_rad_s':self.rollers.get_velocities()[1].numpy().astype(float).tolist()}
        self.last=raw;return raw

    def create_fastener(self,body,lid,b,l):
        path=self.root+'/Fasteners/'+body+'__'+lid;j=UsdPhysics.FixedJoint.Define(self.stage,path)
        j.CreateBody0Rel().SetTargets([self.body_paths[body]]);j.CreateBody1Rel().SetTargets([self.lid_paths[lid]])
        bp=np.array(b['p']);lp=np.array(l['p']);local=(lp-bp)@rotation(b['q']).T
        qb=Gf.Quatd(float(b['q'][0]),Gf.Vec3d(*map(float,b['q'][1:])));ql=Gf.Quatd(float(l['q'][0]),Gf.Vec3d(*map(float,l['q'][1:])))
        q=qb.GetInverse()*ql
        j.CreateLocalPos0Attr(Gf.Vec3f(*map(float,local)));j.CreateLocalRot0Attr(Gf.Quatf(q));j.CreateLocalPos1Attr(Gf.Vec3f(0,0,0));j.CreateLocalRot1Attr(Gf.Quatf(1,0,0,0))
        j.CreateExcludeFromArticulationAttr(True);j.CreateCollisionEnabledAttr(False)
        j.CreateBreakForceAttr(self.plan['weak_fastener_break_N'] if self.weak else self.plan['fastener_break_N']);j.CreateBreakTorqueAttr(self.plan['fastener_break_torque_Nm'])
        return path

    def instruments(self,raw):
        p=self.plan;m=raw['mechanisms'];bodies=raw['bodies'];lids=raw['lids']
        body=next((uid for uid,b in bodies.items() if abs(b['p'][0]-self.x)<.025 and abs(b['p'][1]-self.y)<.03),None)
        def z_delta(key):return m[key]['p'][2]-self.axes[key]['reference'][2]
        def s_pos(key):return self.sign*(m[key]['p'][1]-self.y)
        source=next((uid for uid,l in lids.items() if abs(self.sign*(l['p'][1]-self.y)-p['source_first_s_m'])<.003 and abs(l['p'][0]-self.x)<.003 and np.linalg.norm(l['v'])<.01),None)
        at_nest=next((uid for uid,l in lids.items() if abs(self.sign*(l['p'][1]-self.y))<.003 and abs(l['p'][0]-self.x)<.003),None)
        travel=p['pusher_home_s_m']-s_pos('ShuttleZ');guide=[abs(m[k]['p'][1]-self.axes[k]['reference'][1]) for k in ('GuideMinus','GuidePlus')]
        finger=[abs(m[k]['p'][0]-self.axes[k]['reference'][0]) for k in ('FingerMinus','FingerPlus')]
        geom=raw['geometries'].get(str(body)+':'+str(at_nest),{})
        return CapReading(body_id=body,body_present=body is not None,indexed=bool(body and abs(bodies[body]['p'][0]-self.x)<.0008),
            stopped=bool(body and np.linalg.norm(bodies[body]['v'])<.01),guides_closed=bool(min(guide)>.040),guides_open=bool(max(guide)<.003),
            body_stop_up=abs(z_delta('BodyStop'))<.003,body_stop_down=z_delta('BodyStop')<-p['body_stop_stroke_m']+.003,
            source_lid_id=source,source_ready=source is not None,source_stop_up=abs(z_delta('SourceStop'))<.003,source_stop_down=z_delta('SourceStop')<-.037,
            pusher_home=abs(travel)<.003,pusher_feed=abs(travel-p['pusher_travel_m'])<.002,pusher_relieved=abs(travel-(p['pusher_travel_m']-p['pusher_relieve_m']))<.002,
            pusher_up=abs(z_delta('ShuttleZ'))<.003,pusher_down=z_delta('ShuttleZ')<-p['pusher_z_stroke_m']+.003,
            fingers_in=max(finger)<.002,fingers_out=min(finger)>p['finger_travel_m']-.002,head_up=abs(z_delta('Head'))<.003,
            head_down=z_delta('Head')<-p['platen_stroke_m']+.002,lid_id=at_nest,lid_at_nest=at_nest is not None,lid_seated=bool(geom.get('seated',False)),press_force_N=raw['head_force_N'])

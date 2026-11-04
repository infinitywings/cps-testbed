"""Physical Q502 reference fixture. Import only after SimulationApp starts.

The free fine-Z head loads the actual lid overhang through contact. No payload
forces/poses or bond handles are used by this module or its controller image.
"""
import math
from pathlib import Path
import json
import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade, PhysxSchema
from isaacsim.core.experimental.prims import RigidPrim
from scipy.spatial.transform import Rotation
from .native_body_gripper import BodyGripper
from .native_capping import CapperScene, seat_geometry, rotation
from .native_robot_loading import NativeRobotLoading
from .handling import HandlingControl
from .q502 import ProofImage
from .contact_filters import shared_filter_paths


class PathSweepControl(HandlingControl):
    """Unloaded hardware admission only; never claims receipt of a product."""
    phases=('HOME','PICK_HOVER','PICK_LOW','PICK_CONTACT','PICK_CLEAR','Q_HOVER','Q_LOW','Q_RETRACT','Q_SAFE')

    def __init__(self,plan):
        super().__init__(plan);self.lane='A'

    def step(self,tick,image):
        if tick<=self.last_tick:raise ValueError('Nonmonotone unloaded sweep scan')
        self.last_tick=tick
        done=image.motion_done and image.motion_token==self.token()
        if self.state in self.phases:
            if done:
                index=self.phases.index(self.state)+1
                self._move(self.phases[index] if index<len(self.phases) else 'SWEEP_DONE',tick)
            elif tick-self.state_since>round((self.plan['motion_durations_s'][self.state]+self.plan['motion_timeout_extra_s'])*600):
                self.fault('unloaded_sweep_timeout:'+self.state,tick)
        return {'state':self.state,'item_id':None,'lane':self.lane,
                'motion':self.state if self.state in self.phases else None,'motion_token':self.token(),
                'grip_mode':'OPEN','fault':self.fault_reason}


class InspectHandlingControl(HandlingControl):
    def step(self, tick, image):
        if self.state in ('Q_SAFE', 'WAIT_PROOF'):
            if tick <= self.last_tick:
                raise ValueError('Nonmonotone handling scan')
            self.last_tick = tick
            if self.state == 'Q_SAFE' and image.motion_token == self.token() and image.motion_done:
                self._move('WAIT_PROOF', tick)
            if self.state == 'Q_SAFE' and tick-self.state_since > round((self.plan['motion_durations_s']['Q_SAFE']+self.plan['motion_timeout_extra_s'])*600):
                self.fault('phase_timeout:Q_SAFE', tick)
            return {'state': self.state, 'item_id': self.item, 'lane': self.lane,
                    'motion': 'Q_SAFE' if self.state == 'Q_SAFE' else None,
                    'motion_token': self.token(), 'grip_mode': 'OPEN', 'fault': self.fault_reason}
        command = super().step(tick, image)
        if self.state == 'HOLD_Q':
            self._move('Q_SAFE', tick)
            command.update(state=self.state, motion='Q_SAFE', motion_token=self.token(), grip_mode='OPEN')
        return command


class InspectRobot(NativeRobotLoading):
    def __init__(self,stage,app,root,plan,package,body_paths,output):
        super().__init__(stage,app,root,plan,package,body_paths,output)
        if plan.get('robot_reset_joints')=='home_before_first_physics':
            self._author_home_reset(body_paths)

    def _author_home_reset(self,body_paths):
        """Initial USD articulation/tool configuration, before any physics step."""
        time=Usd.TimeCode.Default()
        world=lambda path:np.array(UsdGeom.Xformable(self.stage.GetPrimAtPath(path)).ComputeLocalToWorldTransform(time)).T
        products_before={uid:world(path).copy() for uid,path in body_paths.items()}
        joints={}
        for prim in self.stage.Traverse():
            if str(prim.GetPath()).startswith(self.robot_path+'/') and prim.IsA(UsdPhysics.RevoluteJoint) and prim.GetName() in self.spec['joints']:
                joints[prim.GetName()]=prim
        if set(joints)!=set(self.spec['joints']):raise ValueError('Missing native joints for declared reset')
        original={}
        for name,prim in joints.items():
            value=PhysxSchema.JointStateAPI(prim,'angular').GetPositionAttr().Get()
            original[name]=math.radians(value) if value is not None else 0.
        home=dict(zip(self.spec['joints'],self.arm_plan['home_joints_rad']))
        def frames(values):
            T=np.eye(4);result={self.fk.root_link:T.copy()}
            for index,(name,kind,parent,origin,axis) in enumerate(self.fk.chain):
                T=T@origin;motion=np.eye(4)
                if kind in ('revolute','continuous'):motion[:3,:3]=Rotation.from_rotvec(np.array(axis)*values[name]).as_matrix()
                elif kind=='prismatic':motion[:3,3]=np.array(axis)*values[name]
                T=T@motion
                child=self.fk.chain[index+1][2] if index+1<len(self.fk.chain) else self.arm_plan['flange_link']
                result[child]=T.copy()
            return result
        initial_frames,home_frames=frames(original),frames(home)
        root=self.authored_base@np.linalg.inv(self.base_fk.forward([]))
        robot_paths=[p for p in self.contact_paths if p.startswith(self.robot_path+'/')]
        before={path:world(path) for path in robot_paths};after={}
        for path,T in before.items():
            link=path.rsplit('/',1)[-1]
            if link not in initial_frames:raise ValueError('No reset kinematics for physical link: '+link)
            offset=np.linalg.inv(root@initial_frames[link])@T
            after[path]=root@home_frames[link]@offset
        old_flange=world(self.flange_path);new_flange=after[self.flange_path]
        tool_paths=[self.tool.tool_path]+self.tool.jaw_paths
        for path in tool_paths:before[path]=world(path);after[path]=new_flange@np.linalg.inv(old_flange)@before[path]
        for path in sorted(after,key=lambda value:value.count('/')):
            prim=self.stage.GetPrimAtPath(path);parent=np.array(UsdGeom.Xformable(prim.GetParent()).ComputeLocalToWorldTransform(time)).T
            local=np.linalg.inv(parent)@after[path]
            UsdGeom.Xformable(prim).MakeMatrixXform().Set(Gf.Matrix4d(*[float(v) for v in local.T.reshape(-1)]))
        for name,prim in joints.items():
            state=PhysxSchema.JointStateAPI.Apply(prim,'angular');state.CreatePositionAttr(math.degrees(home[name]));state.CreateVelocityAttr(0.)
            drive=UsdPhysics.DriveAPI.Get(prim,'angular')
            if drive:drive.CreateTargetPositionAttr(math.degrees(home[name]));drive.CreateTargetVelocityAttr(0.)
        if any(np.max(np.abs(world(body_paths[uid])-T))>1e-12 for uid,T in products_before.items()):
            raise ValueError('Robot-only reset altered a product transform')
        self.write('robot_home_reset.json',{'scope':'Authored robot/tool initial state before first physics; no product/lid assignment',
            'original_joint_rad':original,'home_joint_rad':home,'native_joint_state_units':'degrees',
            'original_world':{k:v.tolist() for k,v in before.items()},'initial_home_world':{k:v.tolist() for k,v in after.items()},
            'product_transforms_unchanged':True,'post_start_joint_pose_resets':0})

    def apply(self,command,frame):
        if command['motion']!='PICK_HOVER' or command['fault'] or command['motion_token']==self.motion_token:
            return super().apply(command,frame)
        if self.world_root is None:raise ValueError('Arm frame not calibrated')
        q=self.robot.get_dof_positions().numpy()[0,self.idx].astype(float)
        target=self._target('PICK_HOVER',command['lane']);start=self.world_root@self.fk.forward(q)
        path=self._cartesian_path(start,target,q,self.plan['cartesian_path_points'])
        self.mode=command['grip_mode'];self.motion_token=command['motion_token'];self.stable_since=None
        self.motion={'token':self.motion_token,'path':path,'goal_q':path[-1],'goal_pose':target,
                     'start_frame':frame,'frames':round(self.plan['motion_durations_s']['PICK_HOVER']/self.dt),'name':'PICK_HOVER'}
        self.events.append({'frame':frame,'event':'motor_motion_started','token':self.motion_token,'name':'PICK_HOVER',
                            'path_type':'Cartesian_continuation','goal_world':target.tolist(),'path':path.tolist()})

    def _target(self, name, lane):
        if name == 'Q_SAFE':
            T = np.eye(4)
            T[:3, 3] = self.plan['robot_safe_tcp_m']
            return T
        return super()._target(name, lane)

    def _preflight(self, q):
        start=self.world_root@self.fk.forward(q)
        for name in ('PICK_HOVER','PICK_LOW','PICK_CONTACT','PICK_CLEAR','Q_HOVER','Q_LOW','Q_RETRACT','Q_SAFE'):
            target=self._target(name,self.plan['target_body_id'][0])
            path=self._cartesian_path(start,target,q,self.plan['cartesian_path_points']);q=path[-1]
            self.planned[name]={'path':path.tolist(),'start':start.tolist(),'target':target.tolist()};start=target
        self.write('robot_preflight_paths.json', self.planned)


class ProofScene:
    def __init__(self, stage, plan, package, center, body_paths, lid_paths, robot, output):
        self.stage, self.plan, self.package = stage, plan, package
        self.center = np.array(center, float)
        self.root = '/World/Q502Proof'
        self.axes = {}
        self.fixed_paths=[]
        self.command_image = None
        self.current = None
        self.last_fine_force = 0.
        self.fine_drive_mode='POSITION';self.force_contact_position=0.;self.fine_mode_changes=[]
        self.body_ids = list(body_paths)
        self.lid_ids = list(lid_paths)
        p = plan
        self.mat = UsdShade.Material.Define(stage, self.root+'/ContactMaterial')
        mat = UsdPhysics.MaterialAPI.Apply(self.mat.GetPrim())
        mat.CreateStaticFrictionAttr(.1)
        mat.CreateDynamicFrictionAttr(.1)
        mat.CreateRestitutionAttr(0.)
        x, y, z = self.center
        hy = y+p['gantry_home_y_offset_m']
        gz = p['gantry_reference_z_m']
        post_y=y+p.get('frame_post_y_offset_m',p['gantry_home_y_offset_m']+.12)
        rail_near=y+p.get('frame_rail_near_y_offset_m',-.065);rail_far=y+p.get('frame_rail_far_y_offset_m',.415)
        for sign, suffix in [(-1, 'Minus'), (1, 'Plus')]:
            self.box(self.root+'/Frame/Post'+suffix, [x+sign*.30, post_y, gz/2], [.04,.04,gz], [.25,.35,.4])
            self.box(self.root+'/Frame/Rail'+suffix, [x+sign*.30, (rail_near+rail_far)/2, gz-.03], [.04,rail_far-rail_near,.025], [.25,.35,.4])
            self.box(self.root+'/Frame/RearBracket'+suffix, [x+sign*.30, post_y-.055, gz-.065], [.04,.15,.05], [.25,.35,.4])
        self.linear('GantryY', [x,hy,gz], 'Y', (-p['gantry_home_y_offset_m']-p.get('gantry_alignment_limit_m',0.),0.), 1.0, p['gantry_speed_m_s'], 100., shape=[.64,.04,.02])
        self.linear('CoarseZ', [x,hy,p['probe_home_z_m']], 'Z', (p['probe_lower_z_m']-p['probe_home_z_m'],0.), .4, p['probe_coarse_speed_m_s'], 100., parent='GantryY', shape=[.08,.08,.01])
        # A physical rod connects the carrier to its driven bearing on the gantry.
        rod_length=p.get('coarse_rod_length_m',.18)
        self.box(self.axes['CoarseZ']['path']+'/Rod', [0,0,rod_length/2], [.015,.015,rod_length], [.45,.5,.55])
        head_mass = p['probe_density_kg_m3']*math.prod(p['probe_head_size_m'])
        hook_mass = p['probe_density_kg_m3']*(math.prod(p['hook_stem_size_m'])+math.prod(p['hook_foot_size_m']))
        self.moving_mass = head_mass+2*hook_mass
        self.linear('FineZ', [x,hy,p['probe_home_z_m']], 'Z', (0.,p['fine_stroke_m']), head_mass, p['fine_seek_speed_m_s'], 100., parent='CoarseZ', shape=p['probe_head_size_m'])
        for sign, suffix in [(-1,'Minus'),(1,'Plus')]:
            self.linear('Hook'+suffix, [x,hy+sign*p['hook_open_y_m'],p['probe_home_z_m']], 'Y',
                        (min(0.,-sign*(p['hook_open_y_m']-p['hook_closed_y_m'])),max(0.,-sign*(p['hook_open_y_m']-p['hook_closed_y_m']))),
                        hook_mass,p['hook_speed_m_s'],p['hook_force_limit_N'],parent='FineZ')
            path = self.axes['Hook'+suffix]['path']
            self.box(path+'/Stem', [0,0,p['hook_stem_center_z_m']], p['hook_stem_size_m'], [.6,.65,.7])
            inward = -sign*(p['hook_stem_size_m'][1]+p['hook_foot_size_m'][1])/2
            self.box(path+'/Foot', [0,inward,p['hook_foot_center_z_m']], p['hook_foot_size_m'], [.2,.7,.5])
            self.linear('Clamp'+suffix, [x+sign*p['clamp_open_offset_m'],y,z], 'X',
                        (min(0.,-sign*p['clamp_stroke_m']),max(0.,-sign*p['clamp_stroke_m'])),
                        p['clamp_pad_mass_kg'],p['clamp_speed_m_s'],p['clamp_force_N'],shape=p['clamp_pad_size_m'])
            self.box(self.root+'/Frame/ClampSupport'+suffix,[x+sign*.115,y,.39],[.04,.08,.78],[.25,.35,.4])
        bw, bl = p['scrap_outer_size_m']
        fz = p['scrap_floor_z_m']
        self.bin_paths = [self.root+'/Scrap/Floor']
        self.box(self.bin_paths[0],[x,hy,fz-.01],[bw,bl,.02],[.55,.25,.25])
        self.box(self.root+'/Scrap/Support',[x,hy,fz/2-.01],[.12,.12,fz-.02],[.3,.3,.35])
        for sign,suffix in [(-1,'Minus'),(1,'Plus')]:
            for axis in ('X','Y'):
                path=self.root+'/Scrap/'+axis+suffix;self.bin_paths.append(path)
                c=[x,hy,fz+p['scrap_wall_height_m']/2]
                c[0 if axis=='X' else 1]+=sign*((bw if axis=='X' else bl)/2-.005)
                size=[.01,bl,p['scrap_wall_height_m']] if axis=='X' else [bw-.02,.01,p['scrap_wall_height_m']]
                self.box(path,c,size,[.6,.25,.25])
        self.axis_names=list(self.axes)
        self.mechanics=RigidPrim([a['path'] for a in self.axes.values()])
        self.fine=RigidPrim([self.axes['FineZ']['path']])
        self.coarse=RigidPrim([self.axes['CoarseZ']['path']])
        self.hook_paths=[self.axes['Hook'+s]['path'] for s in ('Minus','Plus')]
        self.clamp_paths=[self.axes['Clamp'+s]['path'] for s in ('Minus','Plus')]
        self.hook_filters=shared_filter_paths(self.hook_paths,list(lid_paths.values())+list(body_paths.values()))
        self.clamp_filters=shared_filter_paths(self.clamp_paths,list(body_paths.values()))
        self.lid_filters=shared_filter_paths(list(lid_paths.values()),self.hook_paths+self.bin_paths)
        self.hooks=RigidPrim(self.hook_paths,contact_filter_paths=self.hook_filters,max_contact_count=8192)
        self.clamps=RigidPrim(self.clamp_paths,contact_filter_paths=self.clamp_filters,max_contact_count=8192)
        self.lids=RigidPrim(list(lid_paths.values()),contact_filter_paths=self.lid_filters,max_contact_count=8192)
        self.contact_names=['Q_CLAMP_MINUS','Q_CLAMP_PLUS','Q_FINE_HEAD','Q_HOOK_MINUS','Q_HOOK_PLUS']
        self.contact_paths=self.clamp_paths+[self.axes['FineZ']['path']]+self.hook_paths
        requested_paths=[v for v in robot.contact_paths if v.startswith(robot.robot_path+'/')]+robot.tool.jaw_paths+[robot.tool.tool_path]
        cache=UsdGeom.BBoxCache(Usd.TimeCode.Default(),[UsdGeom.Tokens.default_,UsdGeom.Tokens.render,UsdGeom.Tokens.proxy,UsdGeom.Tokens.guide],False,True)
        self.link_bounds=[];self.robot_paths=[];excluded_frames={}
        collision_bounds_sources={};bounds_diagnostics={}
        for path in requested_paths:
            prim=stage.GetPrimAtPath(path)
            shapes=[child for child in Usd.PrimRange(prim,Usd.TraverseInstanceProxies()) if child.HasAPI(UsdPhysics.CollisionAPI) and child.IsA(UsdGeom.Gprim) and UsdPhysics.CollisionAPI(child).GetCollisionEnabledAttr().Get() is not False]
            if not shapes:
                if path!=robot.flange_path:raise ValueError('Required physical robot/tool link has no discoverable collider: '+path)
                excluded_frames[path]={'reason':'empty_geometry_frame','collision_shapes':[]}
                continue
            # Bound actual collision shapes only. Including every guide-purpose
            # descendant also includes multi-metre joint visualization arrows.
            actor_world=np.array(UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
            u,scale,vt=np.linalg.svd(actor_world[:3,:3]);actor_rotation=u@vt
            if np.linalg.det(actor_rotation)<0:raise ValueError('Reflected rigid-body collision frame unsupported: '+path)
            points=[];shape_diagnostics=[]
            import itertools
            for shape in shapes:
                boundable=UsdGeom.Boundable(shape)
                extent=UsdGeom.Boundable.ComputeExtentFromPlugins(boundable,Usd.TimeCode.Default())
                if extent is None or len(extent)!=2:raise ValueError('Cannot compute actual collision-shape extent: '+str(shape.GetPath()))
                shape_world=np.array(UsdGeom.Xformable(shape).ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
                corners=np.array(list(itertools.product(*zip(extent[0],extent[1]))))
                world_points=corners@shape_world[:3,:3].T+shape_world[:3,3]
                points.extend(((world_points-actor_world[:3,3])@actor_rotation).tolist())
                authored=boundable.GetExtentAttr().Get()
                shape_diagnostics.append({'path':str(shape.GetPath()),'type':shape.GetTypeName(),
                    'computed_extent':[list(v) for v in extent],'authored_extent':[list(v) for v in authored] if authored is not None else None,
                    'world_transform':shape_world.tolist()})
            points=np.array(points);lo,hi=points.min(axis=0),points.max(axis=0)
            if not np.isfinite(lo).all() or not np.isfinite(hi).all() or np.any(lo>hi):raise ValueError('No conservative robot-link bounds: '+path)
            self.robot_paths.append(path)
            self.link_bounds.append((lo,hi))
            collision_bounds_sources[path]=[str(shape.GetPath()) for shape in shapes]
            bounds_diagnostics[path]={'actor_world_transform':actor_world.tolist(),'linear_singular_values':scale.tolist(),'shapes':shape_diagnostics}
            PhysxSchema.PhysxContactReportAPI.Apply(prim).CreateThresholdAttr(0.)
        self.obstacle_paths=self.fixed_paths+[a['path'] for a in self.axes.values()]+[robot.q_path]
        self.robot_links=RigidPrim(self.robot_paths,contact_filter_paths=self.obstacle_paths,max_contact_count=16384)
        hardware={'plan':p,'head_mass_kg':head_mass,'hook_mass_kg':hook_mass,'moving_head_hooks_mass_kg':self.moving_mass,
                  'axes':{k:{n:v for n,v in a.items() if n not in ('drive','target_attr')} for k,a in self.axes.items()},
                  'robot_link_local_bounds':{path:{'min':lo.tolist(),'max':hi.tolist()} for path,(lo,hi) in zip(self.robot_paths,self.link_bounds)},
                  'excluded_non_geometry_frames':excluded_frames,'robot_fixture_contact_filters':self.obstacle_paths,
                  'collision_bounds_sources':collision_bounds_sources,
                  'collision_bounds_diagnostics':bounds_diagnostics,
                  'shared_contact_filter_paths':{'hooks':self.hook_filters,'clamps':self.clamp_filters,'lids':self.lid_filters},
                  'fine_velocity_sensor':'Encoder displacement / canonical physics dt; solver body velocity retained separately',
                  'payload_constraints':0,'payload_force_targets':[],'fine_effort_targets':[self.axes[k]['path'] for k in ('FineZ','CoarseZ')]}
        (Path(output)/'q502_hardware.json').write_text(json.dumps(hardware,indent=2),encoding='utf-8')

    def box(self,path,center,size,color):
        if not path.startswith(self.root+'/Axes/'):self.fixed_paths.append(path)
        g=UsdGeom.Cube.Define(self.stage,path);g.CreateSizeAttr(1.)
        g.AddTranslateOp().Set(Gf.Vec3d(*map(float,center)));g.AddScaleOp().Set(Gf.Vec3d(*map(float,size)))
        g.CreateDisplayColorAttr([Gf.Vec3f(*color)]);UsdPhysics.CollisionAPI.Apply(g.GetPrim())
        c=PhysxSchema.PhysxCollisionAPI.Apply(g.GetPrim());c.CreateContactOffsetAttr(self.plan['contact_offset_m']);c.CreateRestOffsetAttr(self.plan['rest_offset_m'])
        UsdShade.MaterialBindingAPI.Apply(g.GetPrim()).Bind(self.mat,UsdShade.Tokens.weakerThanDescendants,'physics')
        return g.GetPrim()

    def linear(self,key,center,axis,limits,mass,speed,force,parent=None,shape=None):
        path=self.root+'/Axes/'+key
        root=UsdGeom.Xform.Define(self.stage,path);root.AddTranslateOp().Set(Gf.Vec3d(*map(float,center)))
        UsdPhysics.RigidBodyAPI.Apply(root.GetPrim());UsdPhysics.MassAPI.Apply(root.GetPrim()).CreateMassAttr(mass)
        PhysxSchema.PhysxContactReportAPI.Apply(root.GetPrim()).CreateThresholdAttr(0.)
        a=PhysxSchema.PhysxRigidBodyAPI.Apply(root.GetPrim());a.CreateEnableCCDAttr(True);a.CreateSleepThresholdAttr(0.);a.CreateSolverPositionIterationCountAttr(32);a.CreateSolverVelocityIterationCountAttr(8)
        if shape:self.box(path+'/Shape',[0,0,0],shape,[.4,.55,.65])
        j=UsdPhysics.PrismaticJoint.Define(self.stage,self.root+'/Joints/'+key);j.CreateBody1Rel().SetTargets([path]);j.CreateAxisAttr(axis)
        reference=np.array(center,float)
        if parent:
            j.CreateBody0Rel().SetTargets([self.axes[parent]['path']]);reference-=self.axes[parent]['reference_m']
        j.CreateLocalPos0Attr(Gf.Vec3f(*map(float,reference)));j.CreateLocalPos1Attr(Gf.Vec3f(0,0,0));j.CreateLowerLimitAttr(limits[0]);j.CreateUpperLimitAttr(limits[1]);j.CreateExcludeFromArticulationAttr(True)
        d=UsdPhysics.DriveAPI.Apply(j.GetPrim(),'linear');d.CreateTypeAttr('force');d.CreateStiffnessAttr(self.plan['position_stiffness_N_m']);d.CreateDampingAttr(self.plan['position_damping_N_s_m']);d.CreateMaxForceAttr(force)
        self.axes[key]={'path':path,'axis':axis,'reference_m':list(center),'speed_m_s':speed,'force_limit_N':force,
                        'parent':parent,'target_m':0.,'drive':d,'target_attr':d.CreateTargetPositionAttr(0.)}

    def command(self,command):self.command_image=dict(command)

    def before_physics(self,dt):
        c=self.command_image or {'hold_all':False,'clamp_close':False,'gantry_dock':False,'coarse_lower':False,'hooks_close':False,'fine_mode':'HOME','pull_target_N':0.}
        p=self.plan
        goals={'GantryY':c.get('gantry_y_target_m',-p['gantry_home_y_offset_m']) if c['gantry_dock'] else 0.,
               'CoarseZ':(p['probe_lower_z_m']-p['probe_home_z_m'])*c['coarse_lower'],'FineZ':0.}
        if c['coarse_lower'] and c.get('coarse_z_target_m') is not None:
            # Declared partial lowering (reject recovery above the scrap tray); bounded by the physical coarse travel.
            if not p['probe_lower_z_m']-p['probe_home_z_m']<=c['coarse_z_target_m']<=0.:raise ValueError('Public coarse target outside physical travel')
            goals['CoarseZ']=c['coarse_z_target_m']
        if not -p['gantry_home_y_offset_m']-p.get('gantry_alignment_limit_m',0.)<=goals['GantryY']<=0.:
            raise ValueError('Public gantry target outside physical travel')
        for sign,suffix in [(-1,'Minus'),(1,'Plus')]:
            goals['Hook'+suffix]=-sign*(p['hook_open_y_m']-p['hook_closed_y_m'])*c['hooks_close']
            goals['Clamp'+suffix]=-sign*p['clamp_stroke_m']*c['clamp_close']
        if c['fine_mode']=='SEEK':goals['FineZ']=p['fine_stroke_m']-p['fine_hardstop_margin_m']
        if c['hold_all'] and self.current:
            for key in self.axes:goals[key]=self.current['encoders_m'][key]
        force_mode=c['fine_mode']=='FORCE' and not c['hold_all']
        impedance=force_mode and p.get('proof_actuator_mode')=='implicit_impedance'
        selected='IMPEDANCE' if impedance else ('DIRECT_FORCE' if force_mode else 'POSITION')
        fine_axis=self.axes['FineZ']
        if selected!=self.fine_drive_mode:
            # Configure drive coefficients at mode boundaries. Re-authoring
            # unchanged stiffness/damping every physics step is unnecessary.
            if self.current:
                fine_axis['target_m']=self.current['encoders_m']['FineZ']
                self.force_contact_position=fine_axis['target_m']
                # Author the new target too (in force mode the per-axis loop below skips FineZ).
                fine_axis['target_attr'].Set(fine_axis['target_m'])
            # Drive attribute changes take effect one physics step later, but apply_forces acts at once: on the switching
            # frame the old position spring still holds the head, so the explicit force waits one frame. Applying both
            # gave the one-frame 2.85-2.93 N lid impulse at SEEK->PROOF in F2 v2/v3 and dev_v2/v3.
            self.explicit_force_wait=selected!='POSITION'
            stiffness=(p['proof_spring_stiffness_N_m'] if impedance else (0. if force_mode else p['position_stiffness_N_m']))
            damping=(p['proof_spring_damping_N_s_m'] if impedance else (0. if force_mode else p['position_damping_N_s_m']))
            limit=p['maximum_net_actuator_pull_N'] if impedance else fine_axis['force_limit_N']
            fine_axis['drive'].GetStiffnessAttr().Set(stiffness);fine_axis['drive'].GetDampingAttr().Set(damping);fine_axis['drive'].GetMaxForceAttr().Set(limit)
            self.fine_mode_changes.append({'from':self.fine_drive_mode,'to':selected,'encoder_m':fine_axis['target_m']})
            self.fine_drive_mode=selected
        if impedance:
            target=self.force_contact_position+c['pull_target_N']/p['proof_spring_stiffness_N_m']
            if not 0.<=target<p['fine_stroke_m']-p['fine_hardstop_margin_m']:raise ValueError('Impedance target exceeds declared fine travel')
            goals['FineZ']=target
        for key,a in self.axes.items():
            if key=='FineZ' and force_mode and not impedance:
                continue
            if c['hold_all']:a['target_m']=goals[key]
            else:a['target_m']+=max(-a['speed_m_s']*dt,min(a['speed_m_s']*dt,goals[key]-a['target_m']))
            a['target_attr'].Set(a['target_m'])
        self.last_fine_force=0.
        if force_mode and getattr(self,'explicit_force_wait',False):
            self.explicit_force_wait=False
        elif force_mode:
            current=self.current or {'lid_pull_N':0.,'fine_velocity_m_s':0.}
            requested=0. if impedance else c['pull_target_N']+p['force_feedback_gain']*(c['pull_target_N']-current['lid_pull_N'])-p['force_velocity_damping_N_s_m']*current['fine_velocity_m_s']
            net=max(-1.,min(p['maximum_net_actuator_pull_N'],requested))
            self.last_fine_force=self.moving_mass*p['gravity_m_s2']+net
            self.fine.apply_forces([[0,0,self.last_fine_force]])
            self.coarse.apply_forces([[0,0,-self.last_fine_force]])

    def read(self,frame,dt,items):
        states=BodyGripper.states(self.mechanics);state=dict(zip(self.axis_names,states));enc={}
        for key,a in self.axes.items():
            rel=np.array(state[key]['p'])-a['reference_m']
            if a['parent']:rel-=np.array(state[a['parent']]['p'])-self.axes[a['parent']]['reference_m']
            enc[key]=float(rel['XYZ'.index(a['axis'])])
        hn,hf=CapperScene.forces(self.hooks,dt);cn,cf=CapperScene.forces(self.clamps,dt);ln,lf=CapperScene.forces(self.lids,dt)
        if hn.shape[1]!=len(self.hook_filters) or cn.shape[1]!=len(self.clamp_filters) or ln.shape[1]!=len(self.lid_filters):
            raise ValueError('Actual SDK contact matrix does not match declared common filter binding')
        rn,rf=CapperScene.forces(self.robot_links,dt)
        lid_pull=float(-np.sum((hn+hf)[:,:len(self.lid_ids),2],dtype=np.float64))
        clear=True;bounds={};center=np.array(self.plan['robot_work_volume_center_m']);size=np.array(self.plan['robot_work_volume_size_m']);wlo=center-size/2;whi=center+size/2
        links=BodyGripper.states(self.robot_links)
        import itertools
        for path,s,(lo,hi) in zip(self.robot_paths,links,self.link_bounds):
            corners=np.array(list(itertools.product(*zip(lo,hi))))@rotation(s['q'])+s['p'];a,b=corners.min(axis=0),corners.max(axis=0)
            inside=bool(np.all(b>wlo) and np.all(a<whi));clear &= not inside
            bounds[path]={'pose':s,'min_m':a.tolist(),'max_m':b.tolist(),'intersects_work_volume':inside}
        lid_states=dict(zip(self.lid_ids,BodyGripper.states(self.lids)))
        scrap=[];sx,sy=self.plan['scrap_outer_size_m'];hy=self.center[1]+self.plan['gantry_home_y_offset_m']
        for i,uid in enumerate(self.lid_ids):
            pos=lid_states[uid]['p'];force=sum((ln+lf)[i,j,2] for j in range(2,2+len(self.bin_paths)))
            if abs(pos[0]-self.center[0])<(sx-self.package['lid_size_m'][0])/2-.005 and abs(pos[1]-hy)<(sy-self.package['lid_size_m'][1])/2-.005 and self.plan['scrap_floor_z_m']-.003<pos[2]<self.plan['scrap_floor_z_m']+.04 and force>.8*self.package['lid_tare_kg']*self.plan['gravity_m_s2']:
                scrap.append(uid)
        encoder_velocity=(enc['FineZ']-self.current['encoders_m']['FineZ'])/dt if self.current is not None else 0.
        self.current={'frame':frame,'axis_states':state,'encoders_m':enc,'lid_pull_N':lid_pull,
                      'fine_velocity_m_s':encoder_velocity,'fine_encoder_velocity_m_s':encoder_velocity,
                      'fine_solver_relative_velocity_m_s':state['FineZ']['v'][2]-state['CoarseZ']['v'][2],
                      'hook_normal_forces_N':hn.astype(float).tolist(),'hook_friction_forces_N':hf.astype(float).tolist(),
                      'clamp_normal_forces_N':cn.astype(float).tolist(),'clamp_friction_forces_N':cf.astype(float).tolist(),
                      'lid_normal_forces_N':ln.astype(float).tolist(),'lid_friction_forces_N':lf.astype(float).tolist(),
                      'lid_states':lid_states,'robot_clear':bool(clear),'robot_bounds':bounds,'scrap_lid_ids':scrap,
                      'robot_fixture_normal_forces_N':rn.astype(float).tolist(),'robot_fixture_friction_forces_N':rf.astype(float).tolist(),
                      'fine_actuator_head_force_N':self.last_fine_force,'fine_actuator_carrier_force_N':-self.last_fine_force,
                      'fine_drive_mode':self.fine_drive_mode,'fine_contact_position_m':self.force_contact_position,
                      'fine_drive_stiffness_N_m':float(self.axes['FineZ']['drive'].GetStiffnessAttr().Get()),
                      'fine_drive_damping_N_s_m':float(self.axes['FineZ']['drive'].GetDampingAttr().Get()),
                      'fine_drive_force_limit_N':float(self.axes['FineZ']['drive'].GetMaxForceAttr().Get()),
                      'targets_m':{k:a['target_m'] for k,a in self.axes.items()},'command':self.command_image}
        return self.current

    def image(self,items,handling_image,cap_plan):
        raw=self.current;tag=handling_image.q_tag;candidates=[];relative=gap=0.
        if tag:
            b=items[tag];body={'p':b['position_world_m'],'q':b['orientation_wxyz']}
            for lid,state in raw['lid_states'].items():
                rel=(np.array(state['p'])-body['p'])@rotation(body['q']).T
                if abs(rel[0])<.02 and abs(rel[1])<.02 and abs(rel[2]-.0391)<.03:
                    candidates.append(lid)
            if len(candidates)==1:
                state=raw['lid_states'][candidates[0]];geo=seat_geometry(body,state,self.package,cap_plan)
                relative=geo['relative_p_body_m'][2]
                underside=self.package['lid_size_m'][2]/2-self.package['lid_membrane_m']
                gap=max(abs(c[2]-underside) for c in geo['rim_corners_in_lid_m'])
        idx=self.body_ids.index(tag) if tag in self.body_ids else None
        forces=np.array(raw['clamp_normal_forces_N'])+np.array(raw['clamp_friction_forces_N'])
        contact=tuple(abs(float(forces[i,idx,0])) for i in range(2)) if idx is not None else (0.,0.)
        e=raw['encoders_m']
        return ProofImage(body_tag=tag,lid_tag=candidates[0] if len(candidates)==1 else None,
                          robot_clear=raw['robot_clear'],body_position_m=tuple(items[tag]['position_world_m']) if tag else (0.,0.,0.),
                          body_speed_m_s=math.sqrt(sum(v*v for v in items[tag]['velocity'][:3])) if tag else 0.,
                          deck_load_kg=handling_image.q_load_kg,lid_relative_z_m=relative,lid_gap_m=gap,
                          clamp_contact_N=contact,clamp_strokes_m=(abs(e['ClampMinus']),abs(e['ClampPlus'])),
                          gantry_y_m=e['GantryY'],coarse_z_m=e['CoarseZ'],fine_z_m=e['FineZ'],
                          fine_velocity_m_s=raw['fine_velocity_m_s'],hook_strokes_m=(abs(e['HookMinus']),abs(e['HookPlus'])),
                          lid_pull_N=raw['lid_pull_N'],scrap_count=len(raw['scrap_lid_ids']),
                          lid_position_m=tuple(raw['lid_states'][candidates[0]]['p']) if len(candidates)==1 else None)

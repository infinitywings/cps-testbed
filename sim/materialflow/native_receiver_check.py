"""Native PhysX receiver-support component experiment, not a plant demo.

One EMPTY body is placed in a declared component fixture at reset. Conveyors
alone move it. No poses/velocities/masses are assigned after physics starts.
The paired negative case omits only the external receiving support.
"""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
parser=argparse.ArgumentParser()
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--case',choices=['supported','absent_dock'],required=True)
parser.add_argument('--max-wall-seconds',type=float,default=180)
args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
design_path=ROOT/'configs/design/material_chain_v2.json'
d=json.loads(design_path.read_text());out=d['outbound'][0]
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE')


def write(name,value):
    (args.output/name).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')


manifest={'case':args.case,'scope':'native empty-container receiver-support component only',
    'design_sha256':hashlib.sha256(design_path.read_bytes()).hexdigest(),
    'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'initial_body':'declared reset fixture inventory; not internally generated production',
    'mass_kg':d['package']['body_tare_kg'],'liquid_contents_kg':0,
    'physics_dt_s':1/60,'speed_m_s':.08,'max_sim_s':45,
    'predeclared_positive':'full-body export, specific dock contact, upright and stable >=0.5s',
    'predeclared_negative':'missing dock causes unsupported/fallen body; no accepted supported receipt',
    'actual_fluid_PLC_ROS_robot_capping':False,'post_start_payload_pose_velocity_assignments':0}
manifest.update(contact_tracking_enabled=True,body_sleep_threshold=0.,physics_engine_required='physx')
manifest['surface_velocity_frame']='world; explicit localSpace=false prevents geometry-scale multiplication'
write('manifest.json',manifest)
(args.output/'source_snapshot.py').write_bytes(Path(__file__).read_bytes())
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':960,'height':540,'enable_crashreporter':False,'fast_shutdown':True})
import numpy as np
import omni.timeline
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from pxr import Gf,UsdGeom,UsdPhysics,UsdLux,UsdShade,PhysxSchema


def main():
    timeline=omni.timeline.get_timeline_interface();trace=[];attrs=[]
    result={'case_expectation_met':False,'support_received':False,'case':args.case}
    try:
        stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1)
        UsdLux.DomeLight.Define(stage,'/World/Light').CreateIntensityAttr(700)
        material=UsdShade.Material.Define(stage,'/World/ContactMaterial')
        pm=UsdPhysics.MaterialAPI.Apply(material.GetPrim());pm.CreateStaticFrictionAttr(.6)
        pm.CreateDynamicFrictionAttr(.5);pm.CreateRestitutionAttr(0)
        def box(path,center,size,color):
            geom=UsdGeom.Cube.Define(stage,path);geom.CreateSizeAttr(1)
            geom.AddTranslateOp().Set(Gf.Vec3d(*map(float,center)))
            geom.AddScaleOp().Set(Gf.Vec3d(*map(float,size)))
            geom.CreateDisplayColorAttr([Gf.Vec3f(*color)])
            UsdPhysics.CollisionAPI.Apply(geom.GetPrim())
            UsdShade.MaterialBindingAPI.Apply(geom.GetPrim()).Bind(material,UsdShade.Tokens.weakerThanDescendants,'physics')
            return geom.GetPrim()
        box('/World/Floor',[.35,1.7,-.05],[1.5,4.0,.1],[.20,.23,.27])
        offset=d['frame']['world_translation_m'][2]
        supports=out['segments']+([out['external_dock']] if args.case=='supported' else [])
        paths=[]
        for seg in supports:
            yi,yo=seg['in_port'][1],seg['out_port'][1];deck=seg['deck_z_m']+offset
            path='/World/'+seg['id'];paths.append(path)
            prim=box(path,[seg['in_port'][0],(yi+yo)/2,deck-.025],
                [seg['width_m'],yo-yi,.05],[.15,.38,.43] if 'DOCK' not in path else [.20,.55,.25])
            UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
            surface=PhysxSchema.PhysxSurfaceVelocityAPI.Apply(prim)
            surface.CreateSurfaceVelocityLocalSpaceAttr(False)
            attrs.append(surface.CreateSurfaceVelocityAttr(Gf.Vec3f(0,.08,0)))
        body_path='/World/EmptyBody';root=UsdGeom.Xform.Define(stage,body_path)
        root.AddTranslateOp().Set(Gf.Vec3d(.35,.65,d['frame']['package_root_z_m']+offset))
        UsdPhysics.RigidBodyAPI.Apply(root.GetPrim());UsdPhysics.MassAPI.Apply(root.GetPrim()).CreateMassAttr(manifest['mass_kg'])
        PhysxSchema.PhysxContactReportAPI.Apply(root.GetPrim()).CreateThresholdAttr(0.)
        PhysxSchema.PhysxRigidBodyAPI.Apply(root.GetPrim()).CreateSleepThresholdAttr(0.)
        sx,sy,sz=d['package']['body_size_m'];t=.002
        box(body_path+'/Floor',[0,0,-sz/2+t/2],[sx,sy,t],[.85,.55,.16])
        for side in (-1,1):
            tag='Minus' if side<0 else 'Plus'
            box(body_path+'/SideX'+tag,[side*(sx/2-t/2),0,t/2],[t,sy,sz-t],[.85,.55,.16])
            box(body_path+'/SideY'+tag,[0,side*(sy/2-t/2),t/2],[sx-2*t,t,sz-t],[.85,.55,.16])
        body=RigidPrim(body_path,contact_filter_paths=paths,max_contact_count=64)
        SimulationManager.setup_simulation(dt=manifest['physics_dt_s'],device='cpu')
        engine=SimulationManager.get_active_physics_engine()
        write('physics_engine.json',{'engine':engine})
        if engine!='physx':raise ValueError('This component contract requires PhysX')
        timeline.play()
        for _ in range(8):app.update()
        origin=SimulationManager.get_simulation_time();deadline=time.monotonic()+args.max_wall_seconds
        stable_since=None;stopped=False;crossed=False;fell=False
        corners=np.array(list(itertools.product(*[(-s/2,s/2) for s in (sx,sy,sz)])))
        while app.is_running() and time.monotonic()<deadline:
            app.update();now=SimulationManager.get_simulation_time()-origin
            pos,quat=body.get_world_poses();p=pos.numpy()[0].astype(float);q=quat.numpy()[0].astype(float)
            linear,angular=body.get_velocities()
            velocity=np.r_[linear.numpy()[0],angular.numpy()[0]].astype(float)
            rotation=np.array(Gf.Matrix3d(Gf.Quatd(float(q[0]),Gf.Vec3d(*q[1:]))))
            points=corners@rotation+p;lower,upper=points.min(axis=0),points.max(axis=0)
            contact=body.get_contact_force_matrix(dt=manifest['physics_dt_s']).numpy()[0].astype(float)
            dock_index=paths.index('/World/'+out['external_dock']['id']) if args.case=='supported' else None
            dock_force=float(abs(contact[dock_index,2])) if dock_index is not None else 0.
            crossed=bool(crossed or lower[1]>out['external_exit_plane_y_m'])
            fell=bool(fell or p[2]<d['frame']['deck_z_m']+offset-.04)
            if args.case=='supported' and p[1]>=out['external_dock']['accept_center_cell_m'][1] and not stopped:
                for attr in attrs:attr.Set(Gf.Vec3f(0,0,0))
                stopped=True
            upright=float(rotation[2,2])>.99
            supported=(args.case=='supported' and lower[1]>out['external_exit_plane_y_m']
                and upper[1]<out['external_dock']['out_port'][1]
                and abs(lower[2]-(d['frame']['deck_z_m']+offset))<.005
                and dock_force>.25*manifest['mass_kg']*9.81)
            stable=bool(supported and upright and np.linalg.norm(velocity[:3])<.02)
            stable_since=(now if stable_since is None else stable_since) if stable else None
            trace.append({'sim_s':now,'body_path':body_path,'position_m':p.tolist(),'orientation_wxyz':q.tolist(),
                'velocity':velocity.tolist(),'aabb_min_m':lower.tolist(),'aabb_max_m':upper.tolist(),
                'contact_forces_N':{path:force.tolist() for path,force in zip(paths,contact)},
                'full_export_seen':crossed,'supported_dock':bool(supported),'stable':stable,'belts_stopped':stopped})
            if len(trace)%60==0:write('progress.json',{'samples':len(trace),'sim_s':now,'position_m':p.tolist(),'dock_force_N':dock_force})
            if stable_since is not None and now-stable_since>=.5:
                result['support_received']=True;break
            if args.case=='absent_dock' and fell and now>25:break
            if now>=manifest['max_sim_s']:break
        result.update(case_expectation_met=bool(result['support_received'] and not fell) if args.case=='supported' else bool(fell and not result['support_received']),
            full_export_seen=crossed,fell_below_deck=fell,samples=len(trace),final=trace[-1] if trace else None,
            actual_mass_kg=float(body.get_masses().numpy().reshape(-1)[0]),contact_filter_paths=paths,
            scope=manifest['scope'],whole_testbed_qualified=False)
        timeline.pause();stage.GetRootLayer().Export(str(args.output/'component.usda'))
        try:
            from isaacsim.core.utils.viewports import set_camera_view
            from omni.kit.viewport.utility import capture_viewport_to_file,get_active_viewport
            set_camera_view(eye=np.array([1.9,1.7,2.0]),target=np.array([.35,1.9,.6]))
            app.update();viewport=get_active_viewport()
            if viewport is not None:
                capture=capture_viewport_to_file(viewport,str(args.output/'component.png'))
                app.run_coroutine(capture.wait_for_result(completion_frames=5))
        except Exception as capture_error:
            result['capture_error']=repr(capture_error)
        write('result.json',result)
    except Exception as exc:
        result.update(error=repr(exc),whole_testbed_qualified=False);write('failure.json',result)
        (args.output/'failure_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
    finally:
        with (args.output/'trace.jsonl').open('w',encoding='utf-8') as f:
            for row in trace:f.write(json.dumps(row,allow_nan=False)+'\n')
        timeline.stop()
        for _ in range(3):app.update()
        print(json.dumps(result,allow_nan=False),flush=True)
        app.close(exit_code=0 if result['case_expectation_met'] else 1)
    print(json.dumps(result,allow_nan=False),flush=True)
    return 0 if result['case_expectation_met'] else 1


if __name__=='__main__':raise SystemExit(main())

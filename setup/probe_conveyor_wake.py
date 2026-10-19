"""Actual PhysX reproduction of stopped-conveyor sleep and explicit wake recovery."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
args.output.mkdir(parents=True,exist_ok=False);shutil.copyfile(__file__,args.output/'executed_probe.py')
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE')
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','enable_crashreporter':False})
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
import omni.timeline
import omni.usd
from omni.physx import get_physx_simulation_interface
from pxr import Gf,UsdGeom,UsdPhysics,PhysxSchema,PhysicsSchemaTools,Sdf

records=[];result={'passed':False};timeline=omni.timeline.get_timeline_interface()
try:
    stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1.)
    def box(path,xyz,size,mass=None):
        geom=UsdGeom.Cube.Define(stage,path);geom.CreateSizeAttr(1.);geom.AddTranslateOp().Set(Gf.Vec3d(*xyz));geom.AddScaleOp().Set(Gf.Vec3d(*size));UsdPhysics.CollisionAPI.Apply(geom.GetPrim())
        if mass is not None:UsdPhysics.RigidBodyAPI.Apply(geom.GetPrim());UsdPhysics.MassAPI.Apply(geom.GetPrim()).CreateMassAttr(mass)
        return geom.GetPrim()
    belt=box('/World/Infeed',(.9,-.35,.06),(.7,.25,.12))
    UsdPhysics.RigidBodyAPI.Apply(belt).CreateKinematicEnabledAttr(True)
    velocity=PhysxSchema.PhysxSurfaceVelocityAPI.Apply(belt).CreateSurfaceVelocityAttr(Gf.Vec3f(0,0,0))
    box('/World/Workpiece',(1.1,-.35,.16),(.16,.12,.08),1.1062234716380923)
    SimulationManager.setup_simulation(dt=1/60,device='cpu');timeline.play()
    for _ in range(5):app.update()
    part=RigidPrim('/World/Workpiece');physics=get_physx_simulation_interface()
    stage_id=omni.usd.get_context().get_stage_id();body=PhysicsSchemaTools.sdfPathToInt(Sdf.Path('/World/Workpiece'))
    restored=woken=False;before=None;no_wake=None;last=-1.
    while SimulationManager.get_simulation_time()<40.:
        now=SimulationManager.get_simulation_time();position=part.get_world_poses()[0].numpy()[0].copy()
        if not restored and now>=20.:
            before=position.copy();result['sleeping_before_restore']=bool(physics.is_sleeping(stage_id,body))
            velocity.Set(Gf.Vec3f(-.08,0,0));restored=True
        if not woken and now>=30.:
            no_wake=position.copy();result['sleeping_before_wake']=bool(physics.is_sleeping(stage_id,body))
            physics.wake_up(stage_id,body);after=part.get_world_poses()[0].numpy()[0].copy()
            result['wake_pose_unchanged']=bool((after==position).all());result['sleeping_after_wake']=bool(physics.is_sleeping(stage_id,body));woken=True
        if woken and position[0]<=.655:velocity.Set(Gf.Vec3f(0,0,0))
        if now-last>=.1:
            records.append({'time_s':now,'position':position.tolist(),'velocity':part.get_velocities()[0].numpy()[0].tolist(),'sleeping':bool(physics.is_sleeping(stage_id,body))});last=now
        app.update()
    final=part.get_world_poses()[0].numpy()[0]
    result.update(no_wake_displacement_m=float(abs(no_wake-before).max()),wake_travel_m=float(no_wake[0]-final[0]),final_position=final.tolist(),
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),api_reference='https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/extensions/runtime/source/omni.physx/docs/api/python.html')
    result['passed']=bool(result['sleeping_before_restore'] and result['sleeping_before_wake'] and not result['sleeping_after_wake'] and result['wake_pose_unchanged'] and result['no_wake_displacement_m']<1e-5 and result['wake_travel_m']>.1)
except Exception as exc:result['error']=repr(exc)
finally:
    (args.output/'result.json').write_text(json.dumps(result,indent=2))
    with (args.output/'trace.jsonl').open('w') as stream:
        for row in records:stream.write(json.dumps(row)+'\n')
    timeline.stop();app.update();app.close()
print(json.dumps(result,indent=2))
raise SystemExit(0 if result['passed'] else 1)

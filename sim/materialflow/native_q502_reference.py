"""External sealed-reference Q502 component calibration, NOT production/restart.

The one prefilled body/lid assembly is declared at reset, with a reference bond.
No CAP/robot-delivery/liquid-transfer credit is available from this script.
"""
import argparse
from dataclasses import asdict
from datetime import datetime,timezone
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from sim.materialflow.q502 import ProofControl
from sim.materialflow.filling import body_properties

p=argparse.ArgumentParser()
p.add_argument('--output',required=True,type=Path)
p.add_argument('--profile',type=Path,default=ROOT/'configs/design/q502_retention_v4.json')
p.add_argument('--reference-run',type=Path,default=ROOT/'outputs/materialflow_q502_20261027/nominal_v7')
p.add_argument('--gain',type=float,choices=[0.,2.],required=True)
p.add_argument('--alignment',choices=['public','nominal'],required=True)
p.add_argument('--velocity-damping',type=float,choices=[0.,15.],default=15.)
p.add_argument('--cleanup',action='store_true',help='Also require actual fixture cleanup after the measured proof')
p.add_argument('--body-offset-y',type=float,default=.0009431540966034)
p.add_argument('--lid-offset-y',type=float,default=0.)
p.add_argument('--lid-offset-x',type=float,default=0.)
p.add_argument('--alignment-reference',choices=['body','lid'])
a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
plan=json.loads(a.profile.read_text());plan.update(force_feedback_gain=a.gain,use_public_tag_alignment=a.alignment=='public',force_velocity_damping_N_s_m=a.velocity_damping)
if a.alignment_reference:plan['alignment_reference']=a.alignment_reference
if not math.isfinite(a.body_offset_y) or abs(a.body_offset_y)>.005:raise ValueError('Bounded declared external fixture offset required')
if any(not math.isfinite(v) or abs(v)>.00135 for v in (a.lid_offset_x,a.lid_offset_y)):raise ValueError('Reference lid offsets outside existing seated domain')
transfer_path=ROOT/'configs/design/robot_transfer_v1.json';transfer=json.loads(transfer_path.read_text())
transfer.update(robot_safe_tcp_m=plan['robot_safe_tcp_m'],robot_reset_joints=plan['robot_reset_joints']);transfer['motion_durations_s']['Q_SAFE']=6.
package_path=ROOT/'configs/design/reference_package_v3.json';package=json.loads(package_path.read_text())
cap_path=ROOT/'configs/design/capping_commissioning_v2.json';cap=json.loads(cap_path.read_text())
ref_result_path=a.reference_run/'result.json';ref=json.loads(ref_result_path.read_text())
fluid=ref['contents']['items']['A000'][0];density=ref['wet']['A']['nozzleDensity']
mass,com,inertia=body_properties(package['body_size_m'],package['body_wall_m'],package['body_tare_kg'],fluid,density)
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
source_paths=[Path(__file__),a.profile.resolve(),transfer_path,package_path,cap_path,ROOT/'sim/materialflow/q502.py',
              ROOT/'sim/materialflow/native_q502.py',ROOT/'sim/materialflow/native_robot_loading.py',ROOT/'sim/materialflow/native_body_gripper.py',ROOT/'sim/materialflow/joint_encoder.py',
              ROOT/'sim/materialflow/native_capping.py',ROOT/'sim/materialflow/capping.py',ROOT/'sim/materialflow/filling.py',
              ROOT/'sim/materialflow/handling.py',ROOT/'sim/materialflow/dry_chain.py',ROOT/'sim/materialflow/transfers.py',ROOT/'setup/audit_capping.py',
              ROOT/'sim/materialflow/contact_filters.py',
              ROOT/'sim/robotcell/kinematics.py',ROOT/transfer['arm_profile'],ROOT/'configs/robot/ur10_cell.json',ROOT/transfer['gripper_plan']]
manifest={'scope':'EXTERNAL_SEALED_REFERENCE_COMPONENT_ONLY_NOT_PRODUCTION_OR_COUPLED_RESTART','gain':a.gain,'alignment':a.alignment,
          'reference_condition':'One prefilled external body and one initially closed reference lid at reset; no internal process creation/restart claim.',
          'source_sha256':{path.relative_to(ROOT).as_posix():sha(path) for path in source_paths},'plan':plan,'package':package,
          'body_id':'REF_A000','lid_id':'REF_LA000','reference_body_fluid_kg':fluid,'reference_density_kg_m3':density,
          'body_mass_kg':mass,'body_com_m':com,'body_inertia_kg_m2':inertia,'body_offset_y_m':a.body_offset_y,
          'reference_lid_body_offset_xy_m':[a.lid_offset_x,a.lid_offset_y],
          'reference_parameter_source':{'path':str(ref_result_path),'sha256':sha(ref_result_path)},
          'reference_retention_N':cap['fastener_break_N'],'reference_retention_torque_Nm':cap['fastener_break_torque_Nm'],
          'initial_body_lid_reference_constraints':1,'tool_payload_constraints':0,'cleanup_required':a.cleanup,
          'physics_dt_s':1/120,'proof_criteria_changed':False,'whole_testbed_qualified':False,'production_qualified':False}
def write(name,value):(a.output/name).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')
write('manifest.json',manifest)
write('runtime_identity.json',{'pid':os.getpid(),'started_utc':datetime.now(timezone.utc).isoformat(),'scope':manifest['scope']})
for path in source_paths:
    dest=a.output/'source'/path.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE',ROS_DISTRO='jazzy',RMW_IMPLEMENTATION='rmw_zenoh_cpp')
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':960,'height':720,'enable_crashreporter':False,'fast_shutdown':True})
import numpy as np
import omni.timeline
import carb.settings
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from pxr import Gf,UsdGeom,UsdPhysics,UsdLux,UsdShade,PhysxSchema,PhysicsSchemaTools
from omni.physx import get_physx_interface
from omni.physx.bindings._physx import SimulationEvent
from sim.materialflow.native_q502 import InspectRobot,ProofScene


def main():
    timeline=omni.timeline.get_timeline_interface();stream=None;result={'scope':manifest['scope'],'proof_passed':False,'whole_testbed_qualified':False}
    control=None;broken=[]
    try:
        InspectRobot.prepare_runtime(app);stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1)
        UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z);UsdLux.DomeLight.Define(stage,'/World/Light').CreateIntensityAttr(700)
        mat=UsdShade.Material.Define(stage,'/World/Material');api=UsdPhysics.MaterialAPI.Apply(mat.GetPrim());api.CreateStaticFrictionAttr(.6);api.CreateDynamicFrictionAttr(.5);api.CreateRestitutionAttr(0.)
        def box(path,position,size,color):
            cube=UsdGeom.Cube.Define(stage,path);cube.CreateSizeAttr(1.);cube.AddTranslateOp().Set(Gf.Vec3d(*map(float,position)));cube.AddScaleOp().Set(Gf.Vec3d(*map(float,size)));cube.CreateDisplayColorAttr([Gf.Vec3f(*color)])
            UsdPhysics.CollisionAPI.Apply(cube.GetPrim());c=PhysxSchema.PhysxCollisionAPI.Apply(cube.GetPrim());c.CreateContactOffsetAttr(.0001);c.CreateRestOffsetAttr(0.)
            UsdShade.MaterialBindingAPI.Apply(cube.GetPrim()).Bind(mat,UsdShade.Tokens.weakerThanDescendants,'physics')
            return cube.GetPrim()
        box('/World/Floor',[1.5,0.,-.05],[7.,6.,.1],[.2,.23,.27])
        center=np.array(transfer['q502_body_center_m']);center[0]+=.0005535841;center[1]+=a.body_offset_y
        bp='/World/ReferenceBodies/REF_A000';lp='/World/ReferenceLids/REF_LA000'
        sx,sy,sz=package['body_size_m'];wall=package['body_wall_m']
        body=UsdGeom.Xform.Define(stage,bp);body.AddTranslateOp().Set(Gf.Vec3d(*center));UsdPhysics.RigidBodyAPI.Apply(body.GetPrim())
        ma=UsdPhysics.MassAPI.Apply(body.GetPrim());ma.CreateMassAttr(mass);ma.CreateCenterOfMassAttr(Gf.Vec3f(*com));ma.CreateDiagonalInertiaAttr(Gf.Vec3f(inertia[0],inertia[4],inertia[8]))
        PhysxSchema.PhysxContactReportAPI.Apply(body.GetPrim()).CreateThresholdAttr(0.);PhysxSchema.PhysxRigidBodyAPI.Apply(body.GetPrim()).CreateSleepThresholdAttr(0.)
        box(bp+'/Floor',[0,0,-sz/2+wall/2],[sx,sy,wall],[.8,.6,.25])
        for sign in (-1,1):
            suffix='Minus' if sign<0 else 'Plus'
            box(bp+'/X'+suffix,[sign*(sx/2-wall/2),0,wall/2],[wall,sy,sz-wall],[.8,.6,.25])
            box(bp+'/Y'+suffix,[0,sign*(sy/2-wall/2),wall/2],[sx-2*wall,wall,sz-wall],[.8,.6,.25])
        lx,ly,lz=package['lid_size_m'];mem=package['lid_membrane_m'];skirt=package['lid_skirt_width_m'];relative_z=sz/2-(lz/2-mem)
        lid=UsdGeom.Xform.Define(stage,lp);lid.AddTranslateOp().Set(Gf.Vec3d(*(center+[a.lid_offset_x,a.lid_offset_y,relative_z])));UsdPhysics.RigidBodyAPI.Apply(lid.GetPrim());UsdPhysics.MassAPI.Apply(lid.GetPrim()).CreateMassAttr(package['lid_tare_kg'])
        PhysxSchema.PhysxContactReportAPI.Apply(lid.GetPrim()).CreateThresholdAttr(0.);PhysxSchema.PhysxRigidBodyAPI.Apply(lid.GetPrim()).CreateSleepThresholdAttr(0.)
        box(lp+'/Membrane',[0,0,lz/2-mem/2],[lx,ly,mem],[.7,.75,.8])
        for sign in (-1,1):
            suffix='Minus' if sign<0 else 'Plus'
            box(lp+'/X'+suffix,[sign*(lx/2-skirt/2),0,-mem/2],[skirt,ly,lz-mem],[.7,.75,.8])
            box(lp+'/Y'+suffix,[0,sign*(ly/2-skirt/2),-mem/2],[lx-2*skirt,skirt,lz-mem],[.7,.75,.8])
        joint=UsdPhysics.FixedJoint.Define(stage,'/World/ReferenceAssemblyRetainer');joint.CreateBody0Rel().SetTargets([bp]);joint.CreateBody1Rel().SetTargets([lp])
        joint.CreateLocalPos0Attr(Gf.Vec3f(a.lid_offset_x,a.lid_offset_y,relative_z));joint.CreateLocalPos1Attr(Gf.Vec3f(0,0,0));joint.CreateLocalRot0Attr(Gf.Quatf(1,0,0,0));joint.CreateLocalRot1Attr(Gf.Quatf(1,0,0,0))
        joint.CreateBreakForceAttr(cap['fastener_break_N']);joint.CreateBreakTorqueAttr(cap['fastener_break_torque_Nm']);joint.CreateExcludeFromArticulationAttr(True)
        def on_event(event):
            if event.type==int(SimulationEvent.JOINT_BREAK):
                path=str(PhysicsSchemaTools.decodeSdfPath(event.payload['jointPath'][0],event.payload['jointPath'][1]))
                if path=='/World/ReferenceAssemblyRetainer':broken.append(path)
        subscription=get_physx_interface().get_simulation_event_stream_v2().create_subscription_to_pop(on_event)
        robot=InspectRobot(stage,app,ROOT,transfer,package,{'REF_A000':bp},a.output)
        fixture=ProofScene(stage,plan,package,transfer['q502_body_center_m'],{'REF_A000':bp},{'REF_LA000':lp},robot,a.output)
        body_view=RigidPrim([bp],contact_filter_paths=robot.contact_paths+fixture.contact_paths,max_contact_count=8192)
        control=ProofControl(plan);dt=manifest['physics_dt_s'];scan=round(plan['control_period_s']/dt)
        SimulationManager.setup_simulation(dt=dt,device='cpu')
        for prim in stage.Traverse():
            if prim.IsA(UsdPhysics.Scene):
                scene=PhysxSchema.PhysxSceneAPI.Apply(prim);scene.CreateEnableCCDAttr(True);scene.CreateTimeStepsPerSecondAttr(120)
        timeline.play()
        for _ in range(8):app.update()
        carb.settings.get_settings().set_bool('/app/player/playSimulations',False)
        clock=[]
        for _ in range(3):
            t0=SimulationManager.get_simulation_time();n0=SimulationManager.get_num_physics_steps();SimulationManager.step();t1=SimulationManager.get_simulation_time();n1=SimulationManager.get_num_physics_steps();app.update()
            clock.append({'manual_dt_s':t1-t0,'manual_steps':n1-n0,'render_extra_steps':SimulationManager.get_num_physics_steps()-n1})
        write('clock_checks.json',clock)
        if any(abs(v['manual_dt_s']-dt)>1e-8 or v['manual_steps']!=1 or v['render_extra_steps']!=0 for v in clock):raise ValueError('Reference manual clock contract failed')
        origin=SimulationManager.get_simulation_time();robot.initialize(dt);deadline=time.monotonic()+600;frame=0;image=None
        write('actual_reference_masses.json',{'fixture_axis_names':fixture.axis_names,'fixture_axis_masses_kg':fixture.mechanics.get_masses().numpy().astype(float).reshape(-1).tolist(),
              'actual_body_mass_kg':float(body_view.get_masses().numpy().reshape(-1)[0]),'actual_lid_mass_kg':float(fixture.lids.get_masses().numpy().reshape(-1)[0])})
        stream=gzip.open(a.output/'reference_physics.jsonl.gz','wt',encoding='utf-8',compresslevel=1)
        from sim.materialflow.native_capping import CapperScene
        while app.is_running() and time.monotonic()<deadline:
            robot.before_physics(frame+1);fixture.before_physics(dt);SimulationManager.step();app.update();frame+=1;now=SimulationManager.get_simulation_time()-origin;tick=round(now*600)
            if abs(now-frame*dt)>1e-7:raise ValueError('Reference physics time drift')
            b=CapperScene.states(body_view,['REF_A000'])['REF_A000'];n,f=CapperScene.forces(body_view,dt)
            names=robot.contact_names+fixture.contact_names
            row={'body_path':bp,'position_world_m':b['p'],'orientation_wxyz':b['q'],'velocity':b['v']+b['w'],
                 'handling_contact_forces_N':{name:n[0,index].astype(float).tolist() for index,name in enumerate(names)},
                 'friction_forces_N':{name:f[0,index].astype(float).tolist() for index,name in enumerate(names)}}
            items={'REF_A000':row};raw_robot=robot.read(frame);raw=fixture.read(frame,dt,items)
            if frame%scan==0:
                h=robot.image(items,{'A':{},'B':{}},SimpleNamespace(lane=None));image=fixture.image(items,h,cap)
                request='REF_A000' if raw_robot['motion_done'] else None
                command=control.step(tick,image,request_body=request,reported_gross_kg=mass+package['lid_tare_kg']);fixture.command(command)
            stream.write(json.dumps({'frame':frame,'tick':tick,'sim_s':now,'raw':raw,'body':b,
                'body_contact_names':names,'body_normal_forces_N':n.astype(float).tolist(),'body_friction_forces_N':f.astype(float).tolist(),
                'image':asdict(image) if image else None,'control':control.summary(),'broken_reference_joint':bool(broken)},allow_nan=False)+'\n')
            if frame%120==0:stream.flush();write('progress.json',{'sim_s':now,'control':control.summary(),'image':asdict(image) if image else None})
            if (control.verdict is not None and (control.verdict!='PASS' or not a.cleanup or control.state=='READY_UNLOAD')) or broken or now>=80:break
        result.update(final_sim_s=now,proof_passed=control.verdict=='PASS' and not broken,control=control.summary(),reference_joint_broken=bool(broken),fixture_cleaned=control.state=='READY_UNLOAD',cleanup_required=a.cleanup,production_qualified=False)
        write('result.json',result);timeline.pause();stage.GetRootLayer().Export(str(a.output/'reference.usda'))
    except Exception as exc:
        result['error']=repr(exc);write('failure.json',result);(a.output/'failure_traceback.txt').write_text(traceback.format_exc())
    finally:
        if stream:stream.close()
        if control:write('controller_events.json',control.events)
        timeline.stop();print(json.dumps(result,allow_nan=False),flush=True);app.close(exit_code=0 if result['proof_passed'] and (not a.cleanup or result['fixture_cleaned']) else 1)


if __name__=='__main__':main()

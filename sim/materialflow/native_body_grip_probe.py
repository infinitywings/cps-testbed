"""Native body-floor load-path calibration, not an arm/production episode."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from sim.materialflow.filling import body_properties

p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path)
p.add_argument('--case',choices=['nominal','low_friction','no_close','open_during_hold'],required=True);p.add_argument('--dt',type=float);a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=False);plan_path=ROOT/'configs/design/body_gripper_v3.json';plan=json.loads(plan_path.read_text())
pkg_path=ROOT/plan['package_profile'];pkg=json.loads(pkg_path.read_text());dt=a.dt or plan['physics_dt_s']
if min(abs(dt-v) for v in (plan['physics_dt_s'],plan['reference_physics_dt_s']))>1e-12:raise ValueError('Unsupported dt')
mu=plan['low_friction'] if a.case=='low_friction' else plan['normal_friction']
sources=[Path(__file__),ROOT/'sim/materialflow/native_body_gripper.py',ROOT/'sim/materialflow/filling.py',plan_path,pkg_path]
sha=lambda v:hashlib.sha256(v.read_bytes()).hexdigest()
def write(name,data):(a.output/name).write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')
manifest={'case':a.case,'plan':plan,'package':pkg,'physics_dt_s':dt,'friction':mu,'source_sha256':{s.relative_to(ROOT).as_posix():sha(s) for s in sources},
    'body_id':'CAL_BODY0','body_path':'/World/CalibrationBody','payload_constraints_to_tool':0,'post_start_payload_pose_velocity_assignments':0,
    'scope':'Explicit preassembled solid-insert calibration body on external fixture. World Z actuator characterizes contact only; no robot, liquid or production claim.',
    'robot_or_production_performed':False,'whole_testbed_qualified':False}
write('manifest.json',manifest)
for s in sources:
    target=a.output/'source'/s.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(s.read_bytes())
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE')
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':1280,'height':720,'fast_shutdown':True,'enable_crashreporter':False})
import numpy as np
import carb.settings
import omni.timeline
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from isaacsim.core.rendering_manager import ViewportManager
from pxr import Gf,UsdGeom,UsdPhysics,UsdLux,PhysxSchema
from sim.materialflow.native_body_gripper import BodyGripper


def main():
    timeline=omni.timeline.get_timeline_interface();stream=None
    result={'case':a.case,'case_expectation_met':False,'whole_testbed_qualified':False}
    try:
        stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z);UsdPhysics.SetStageKilogramsPerUnit(stage,1.)
        UsdLux.DomeLight.Define(stage,'/World/Light').CreateIntensityAttr(700.)
        tool=BodyGripper(stage,plan,position=plan['initial_tcp_m'],friction=mu)
        prim=tool.box('/World/Deck',plan['deck_center_m'],plan['deck_size_m'],[.25,.35,.4]);UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
        tool.box('/World/Floor',[.65,-.35,-.05],[3,3,.1],[.2,.23,.27])
        path=manifest['body_path'];mass=plan['calibration_gross_kg'];insert=mass-pkg['body_tare_kg'];density=plan['calibration_insert_density_kg_m3']
        tool.rigid(path,plan['initial_body_root_m'],[1,0,0,0],mass);sx,sy,sz=pkg['body_size_m'];t=pkg['body_wall_m']
        tool.box(path+'/Floor',[0,0,-sz/2+t/2],[sx,sy,t],[.85,.65,.2])
        for sign,name in [(-1,'Minus'),(1,'Plus')]:
            tool.box(path+'/X'+name,[sign*(sx-t)/2,0,t/2],[t,sy,sz-t],[.85,.65,.2])
            tool.box(path+'/Y'+name,[0,sign*(sy-t)/2,t/2],[sx-2*t,t,sz-t],[.85,.65,.2])
        h=insert/(density*(sx-2*t)*(sy-2*t))
        tool.box(path+'/SolidCalibrationInsert',[0,0,-sz/2+t+h/2],[sx-2*t,sy-2*t,h],[.45,.46,.48])
        m,com,I=body_properties(pkg['body_size_m'],t,pkg['body_tare_kg'],insert,density)
        mass_api=UsdPhysics.MassAPI(stage.GetPrimAtPath(path));mass_api.CreateCenterOfMassAttr(Gf.Vec3f(*com));mass_api.CreateDiagonalInertiaAttr(Gf.Vec3f(I[0],I[4],I[8]))
        body=RigidPrim([path],contact_filter_paths=['/World/Deck']+tool.jaw_paths,max_contact_count=8192)
        SimulationManager.setup_simulation(dt=dt,device='cpu')
        if SimulationManager.get_active_physics_engine()!='physx':raise ValueError('PhysX required')
        for prim in stage.Traverse():
            if prim.IsA(UsdPhysics.Scene):
                physics=UsdPhysics.Scene(prim);physics.CreateGravityDirectionAttr(Gf.Vec3f(0,0,-1));physics.CreateGravityMagnitudeAttr(plan['gravity_m_s2'])
                api=PhysxSchema.PhysxSceneAPI.Apply(prim);api.CreateTimeStepsPerSecondAttr(round(1/dt));api.CreateEnableCCDAttr(True)
        ViewportManager.set_camera_view('/OmniverseKit_Persp',eye=[1.7,-1.65,1.55],target=[.65,-.35,.91])
        for _ in range(15):app.update()
        timeline.play()
        for _ in range(8):app.update()
        carb.settings.get_settings().set_bool('/app/player/playSimulations',False)
        checks=[]
        for _ in range(3):
            t0=SimulationManager.get_simulation_time();n0=SimulationManager.get_num_physics_steps();SimulationManager.step();t1=SimulationManager.get_simulation_time();n1=SimulationManager.get_num_physics_steps();app.update();n2=SimulationManager.get_num_physics_steps()
            checks.append({'manual_dt_s':t1-t0,'manual_steps':n1-n0,'render_extra_steps':n2-n1})
        write('clock_driver_checks.json',checks)
        if any(abs(c['manual_dt_s']-dt)>1e-8 or c['manual_steps']!=1 or c['render_extra_steps']!=0 for c in checks):raise ValueError('Manual clock mismatch')
        origin=SimulationManager.get_simulation_time();deadline=time.monotonic()+plan['maximum_wall_s'];frame=0;hold=[];pre_drop=[];maximum_lift=0.;down_speed=0.;last=None;capture_done=False;drop_in_window=False
        stream=gzip.open(a.output/'trace.jsonl.gz','wt',encoding='utf-8');scan_frames=round(plan['control_period_s']/dt)
        def capture(name):
            from omni.kit.viewport.utility import capture_viewport_to_file,get_active_viewport
            view=get_active_viewport()
            if view is not None:app.run_coroutine(capture_viewport_to_file(view,str(a.output/name)).wait_for_result(completion_frames=5))
        while app.is_running() and time.monotonic()<deadline and frame<round(plan['maximum_simulation_s']/dt):
            # Timed actuator characterization; no physical-grasp oracle feeds
            # the motor commands or claims a custody transition.
            pickup=plan['pickup_carrier_offset_m'];lift=plan['lift_carrier_offset_m'];speed=plan['carrier_speed_m_s']
            if frame<round(1/dt):z=0.;close=False
            elif frame<round(7/dt):z=pickup;close=False
            elif frame<round(9/dt):z=pickup;close=a.case!='no_close'
            elif frame<round(13/dt):z=pickup+plan['slow_lift_distance_m'];close=a.case!='no_close';speed=plan['slow_lift_speed_m_s']
            elif frame<round(18/dt):z=lift;close=a.case!='no_close'
            elif frame<round(21/dt):z=pickup;close=a.case!='no_close'
            elif frame<round(23/dt):z=pickup;close=False
            else:z=0.;close=False
            if a.case=='open_during_hold' and frame>=round(plan['drop_open_start_s']/dt):close=False
            tool.command(close=close,z=z,speed=speed);tool.before_physics(dt);SimulationManager.step();app.update();frame+=1;now=SimulationManager.get_simulation_time()-origin
            if abs(now-frame*dt)>1e-7:raise ValueError('Physical clock discontinuity')
            b=BodyGripper.states(body)[0];normal=body.get_contact_force_matrix(dt=dt).numpy()[0];friction=np.zeros_like(normal)
            ff,_,counts,starts=body.get_friction_data(dt=dt);ff=ff.numpy();counts=counts.numpy();starts=starts.numpy()
            for j in range(len(normal)):
                start=int(starts[0,j]);count=int(counts[0,j])
                if count:friction[j]=ff[start:start+count].sum(axis=0)
            cf,cp,cn,cd,cc,cs=body.get_contact_force_data(dt=dt)
            cf,cp,cn,cd,cc,cs=[v.numpy() for v in (cf,cp,cn,cd,cc,cs)]
            contacts=[]
            for j in range(len(normal)):
                start=int(cs[0,j]);count=int(cc[0,j]);contacts.append([
                    {'force_N':float(cf[k,0]),'point_world_m':cp[k].astype(float).tolist(),'normal':cn[k].astype(float).tolist(),'distance_m':float(cd[k,0])}
                    for k in range(start,start+count)])
            lift=b['p'][2]-plan['initial_body_root_m'][2];maximum_lift=max(maximum_lift,lift);down_speed=max(down_speed,-b['v'][2])
            record={'frame':frame,'sim_s':now,'body':b,'body_mass_kg':float(body.get_masses().numpy().reshape(-1)[0]),'normal_forces_N':normal.astype(float).tolist(),
                'friction_forces_N':friction.astype(float).tolist(),'normal_contacts':contacts,'tool':tool.read(),'command':{'close':close,'z':z,'speed':speed}}
            stream.write(json.dumps(record,allow_nan=False)+'\n');last=record
            ok=lift>=plan['minimum_observed_lift_m'] and normal[1:,2].sum()>=plan['minimum_ledge_weight_fraction']*mass*9.81 and abs(normal[0,2])<=plan['maximum_deck_weight_fraction_in_hold']*mass*9.81
            if round(plan['hold_start_s']/dt)<=frame<round(plan['hold_end_s']/dt):hold.append(bool(ok))
            if round(plan['hold_start_s']/dt)<=frame<round(plan['drop_open_start_s']/dt):pre_drop.append(bool(ok))
            if round(plan['drop_window_start_s']/dt)<=frame<round(plan['drop_window_end_s']/dt) and -b['v'][2]>plan['minimum_drop_speed_m_s']:drop_in_window=True
            if not capture_done and frame>=round(16.5/dt):
                capture('lift.png');capture_done=True
            if frame%round(1/dt)==0:
                stream.flush();write('progress.json',{'sim_s':now,'body_z_m':b['p'][2],'maximum_lift_m':maximum_lift,'hold_samples':len(hold),'all_hold_samples':all(hold),'tool':record['tool']})
        if frame!=round(plan['maximum_simulation_s']/dt):raise TimeoutError('Native calibration horizon not reached')
        final_deck=last['normal_forces_N'][0][2];supported=final_deck>plan['minimum_final_deck_weight_fraction']*mass*9.81 and abs(last['body']['p'][2]-plan['initial_body_root_m'][2])<.002
        if a.case in ('nominal','low_friction'):expected=len(hold)==round((plan['hold_end_s']-plan['hold_start_s'])/dt) and all(hold) and supported
        elif a.case=='no_close':expected=maximum_lift<plan['maximum_no_grip_lift_m'] and supported
        else:expected=bool(pre_drop) and all(pre_drop) and not all(hold) and drop_in_window and maximum_lift>=plan['minimum_observed_lift_m'] and supported
        result.update(case_expectation_met=bool(expected),final_sim_s=now,frames=frame,maximum_body_lift_m=maximum_lift,maximum_down_speed_m_s=down_speed,
            hold_samples=len(hold),hold_good_samples=sum(hold),pre_drop_good_samples=sum(pre_drop),drop_in_window=drop_in_window,final_deck_support_N=final_deck,final_body=last['body'],
            tool_mass_kg=tool.tool_mass+2*tool.jaw_mass,calibration_actuator_rod_mass_kg=tool.calibration_rod_mass,
            payload_mass_kg=mass,physical_body_count=1,robot_or_production_performed=False)
        timeline.pause();stage.GetRootLayer().Export(str(a.output/'gripper.usda'));capture('final.png');write('result.json',result)
    except Exception as exc:
        result['error']=repr(exc);write('failure.json',result);(a.output/'failure_traceback.txt').write_text(traceback.format_exc())
    finally:
        if stream:stream.close()
        timeline.stop()
        for _ in range(3):app.update()
        print(json.dumps(result,allow_nan=False),flush=True);app.close(exit_code=0 if result['case_expectation_met'] else 1)


if __name__=='__main__':main()

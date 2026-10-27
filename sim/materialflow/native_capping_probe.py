"""Native lid feed/press/pull calibration, not a whole production campaign."""
import argparse
from dataclasses import asdict,replace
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
from sim.materialflow.capping import CapControl
from sim.materialflow.filling import body_properties

p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
p.add_argument('--case',choices=['nominal','weak_fastener','forged_press','empty_lid_supply'],required=True)
p.add_argument('--lane',choices=['A','B'],default='A')
p.add_argument('--plan',type=Path,default=ROOT/'configs/design/capping_commissioning_v1.json')
p.add_argument('--source-offset-s',type=float,default=0.,help='Declared first-lid reset perturbation, before physics; control source window stays nominal')
p.add_argument('--dt',type=float);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
if not math.isfinite(a.source_offset_s) or abs(a.source_offset_s)>.0025:raise ValueError('Reset source perturbation outside declared +/-2.5mm')
plan_path=a.plan.resolve();plan=json.loads(plan_path.read_text())
pkg_path=ROOT/plan['package_profile'];package=json.loads(pkg_path.read_text());dt=a.dt or plan['physics_dt_s']
if min(abs(dt-v) for v in (plan['physics_dt_s'],plan['reference_physics_dt_s']))>1e-12:raise ValueError('Unsupported calibration dt')
scan_frames=round(plan['control_period_s']/dt)
sources=[Path(__file__),ROOT/'sim/materialflow/native_capping.py',ROOT/'sim/materialflow/capping.py',ROOT/'sim/materialflow/filling.py',ROOT/'sim/materialflow/dry_chain.py',ROOT/'sim/materialflow/transfers.py',plan_path,pkg_path]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
body_y=-.35 if a.lane=='A' else -.75
manifest={'case':a.case,'lane':a.lane,'initial_first_lid_offset_s_m':a.source_offset_s,'capper_origin_m':[2.6,body_y],'scope':plan['probe_boundary'],'plan':plan,'package':package,'physics_dt_s':dt,
 'source_sha256':{s.relative_to(ROOT).as_posix():sha(s) for s in sources},'post_start_payload_pose_velocity_assignments':0,
 'constitutive_law':'actual seat + compression history + unload -> finite single-use current-pose connector; no control-bond feedback',
 'whole_testbed_qualified':False}
def write(name,data):(a.output/name).write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')
write('manifest.json',manifest)
for source in sources:
 target=a.output/'source'/source.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE')
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':1280,'height':720,'fast_shutdown':True,'enable_crashreporter':False})
import numpy as np
import carb.settings
import omni.timeline
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.simulation_manager import SimulationManager
from isaacsim.core.rendering_manager import ViewportManager
from pxr import Gf,UsdGeom,UsdPhysics,UsdLux,UsdShade,PhysxSchema
from sim.materialflow.native_capping import CapperScene,rotation


def main():
    timeline=omni.timeline.get_timeline_interface();cap=None;ctrl=None;stream=None
    result={'case_expectation_met':False,'whole_testbed_qualified':False,'case':a.case};faults=[]
    try:
        stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
        UsdPhysics.SetStageKilogramsPerUnit(stage,1.)
        UsdLux.DomeLight.Define(stage,'/World/Light').CreateIntensityAttr(700)
        # Calibration body is explicitly prefilled at reset, not produced here.
        body_id='CAL_'+a.lane+'0';body_path='/World/CalibrationBody';g=UsdGeom.Xform.Define(stage,body_path);g.AddTranslateOp().Set(Gf.Vec3d(2.6,body_y,.84))
        UsdPhysics.RigidBodyAPI.Apply(g.GetPrim());m,com,I=body_properties(package['body_size_m'],package['body_wall_m'],package['body_tare_kg'],1.,995.7656)
        ma=UsdPhysics.MassAPI.Apply(g.GetPrim());ma.CreateMassAttr(m);ma.CreateCenterOfMassAttr(Gf.Vec3f(*com));ma.CreateDiagonalInertiaAttr(Gf.Vec3f(I[0],I[4],I[8]))
        PhysxSchema.PhysxRigidBodyAPI.Apply(g.GetPrim()).CreateSleepThresholdAttr(0.)
        cap=CapperScene(stage,plan,package,{body_id:body_path},lane=a.lane,y=body_y,lids=0 if a.case=='empty_lid_supply' else None,weak=a.case=='weak_fastener')
        if cap.lid_ids and a.source_offset_s:
            # Explicit component reset fixture, before setup/play. The runtime
            # never moves a payload by assignment after physics starts.
            path=cap.lid_paths[cap.lid_ids[0]];op=UsdGeom.Xformable(stage.GetPrimAtPath(path)).GetOrderedXformOps()[0]
            value=op.Get();value[1]+=cap.sign*a.source_offset_s;op.Set(value)
        x,y,z=package['body_size_m'];t=package['body_wall_m']
        cap.box(body_path+'/Floor',[0,0,-z/2+t/2],[x,y,t],[.8,.6,.2])
        for s,name in [(-1,'Minus'),(1,'Plus')]:
            cap.box(body_path+'/X'+name,[s*(x/2-t/2),0,t/2],[t,y,z-t],[.8,.6,.2])
            cap.box(body_path+'/Y'+name,[0,s*(y/2-t/2),t/2],[x-2*t,t,z-t],[.8,.6,.2])
        h=1/(995.7656*(x-2*t)*(y-2*t));v=UsdGeom.Cube.Define(stage,body_path+'/LiquidVisual');v.CreateSizeAttr(1)
        v.AddTranslateOp().Set(Gf.Vec3d(0,0,-z/2+t+h/2));v.AddScaleOp().Set(Gf.Vec3d(x-2*t,y-2*t,h));v.CreateDisplayColorAttr([Gf.Vec3f(.05,.35,.65)])
        cap.box('/World/Floor',[2.6,.2,-.05],[4,4,.1],[.2,.23,.27])
        SimulationManager.setup_simulation(dt=dt,device='cpu')
        if SimulationManager.get_active_physics_engine()!='physx':raise ValueError('PhysX required')
        for prim in stage.Traverse():
            if prim.IsA(UsdPhysics.Scene):
                scene_api=PhysxSchema.PhysxSceneAPI.Apply(prim);scene_api.CreateEnableCCDAttr(True)
                # set_dt truncates the reciprocal; explicitly author the
                # intended integer rate (not239Hz for floating1/240).
                scene_api.CreateTimeStepsPerSecondAttr(round(1/dt))
        ctrl=CapControl(plan);ViewportManager.set_camera_view('/OmniverseKit_Persp',eye=[3.65,body_y-1.2,1.65],target=[2.6,body_y+.3,.87])
        for _ in range(15):app.update()
        timeline.play()
        for _ in range(8):app.update()
        settings=carb.settings.get_settings();settings.set_bool('/app/player/playSimulations',False)
        clock_checks=[]
        for _ in range(3):
            t0=SimulationManager.get_simulation_time();n0=SimulationManager.get_num_physics_steps()
            SimulationManager.step();t1=SimulationManager.get_simulation_time();n1=SimulationManager.get_num_physics_steps()
            app.update();n2=SimulationManager.get_num_physics_steps()
            clock_checks.append({'manual_dt_s':t1-t0,'manual_steps':n1-n0,'render_extra_steps':n2-n1})
        write('clock_driver_checks.json',clock_checks)
        if any(abs(v['manual_dt_s']-dt)>1e-8 or v['manual_steps']!=1 or v['render_extra_steps']!=0 for v in clock_checks):raise ValueError('Manual physics/render clock contract failed')
        origin=SimulationManager.get_simulation_time();deadline=time.monotonic()+plan['maximum_wall_s']
        stream=gzip.open(a.output/'trace.jsonl.gz','wt',encoding='utf-8');proof_start=None;proof_lid=None;proof_reference=None
        held_frames=0;hold_max=0.;rise_frames=round(plan['proof_force_N']/plan['pull_ramp_N_s']/dt);hold_frames=round(plan['proof_hold_s']/dt)
        stroke_cut=False;first_separation=None;rupture_force=None;max_separation=0.;closed_frame=None;empty_since=None
        frame=0;last_force=0.;forced_scans=0;last_raw=None;proof_done=False
        while app.is_running() and time.monotonic()<deadline:
            frame+=1;cap.before_physics(dt)
            applied=0.
            if proof_start is not None and not stroke_cut:
                pf=frame-proof_start
                applied=min(plan['proof_force_N'],pf*dt*plan['pull_ramp_N_s'])
                if pf>=rise_frames+hold_frames:applied=min(plan['pull_max_N'],plan['proof_force_N']+(pf-rise_frames-hold_frames)*dt*plan['pull_ramp_N_s'])
                cap.lids.apply_forces([[0,0,applied]],indices=[cap.lid_ids.index(proof_lid)])
            SimulationManager.step();app.update();now=SimulationManager.get_simulation_time()-origin;tick=round(now*600)
            if abs(now-frame*dt)>1e-7:raise ValueError('Physics frame/time diverged')
            raw=cap.read(frame,dt);last_raw=raw;reported=None;cmd=None
            if frame%scan_frames==0:
                image=cap.instruments(raw);reported=image
                if a.case=='forged_press' and ctrl.state=='PRESS' and forced_scans<plan['forged_press_max_scans']:
                    forced_scans+=1;reported=replace(image,head_down=True,press_force_N=6.)
                    faults.append({'tick':tick,'surface':'station feedback replacement','visible_state':ctrl.state,'raw':asdict(image),'reported':asdict(reported)})
                cmd=ctrl.step(tick,reported);cap.command(cmd)
                if ctrl.state=='DONE' and proof_start is None and ctrl.lid in raw['lids']:
                    proof_start=frame;proof_lid=ctrl.lid;closed_frame=frame
                    proof_reference=float(((np.array(raw['lids'][proof_lid]['p'])-raw['bodies'][body_id]['p'])@rotation(raw['bodies'][body_id]['q']).T)[2])
                if ctrl.state=='WAIT_LID':empty_since=frame if empty_since is None else empty_since
                else:empty_since=None
            dz=None
            if proof_lid:
                dz=float(((np.array(raw['lids'][proof_lid]['p'])-raw['bodies'][body_id]['p'])@rotation(raw['bodies'][body_id]['q']).T)[2])-proof_reference
                max_separation=max(max_separation,abs(dz))
                if abs(dz)>plan['proof_max_displacement_m'] and first_separation is None:first_separation={'frame':frame,'force_N':applied,'displacement_m':dz}
                if rise_frames<=frame-proof_start<rise_frames+hold_frames:
                    hold_max=max(hold_max,abs(dz))
                    if abs(applied-plan['proof_force_N'])<1e-8 and abs(dz)<=plan['proof_max_displacement_m']:held_frames+=1
                if cap.law.records.get(proof_lid,{}).get('broken') and rupture_force is None:rupture_force=max(applied,last_force)
                if abs(dz)>plan['proof_force_stroke_m']:stroke_cut=True
                if stroke_cut and first_separation and frame-first_separation['frame']>=round(.5/dt):proof_done=True
                if applied>=plan['pull_max_N'] and (frame-proof_start)*dt>12:proof_done=True
            raw.update(sim_s=now,tick=tick,controller_state=ctrl.state,controller_claims=ctrl.claims.copy(),reported_image=asdict(reported) if reported else None,
                command=cmd,proof_force_N=applied,proof_displacement_m=dz,proof_lid=proof_lid,
                actual_lid_masses_kg=cap.lids.get_masses().numpy().astype(float).reshape(-1).tolist() if cap.lids else [],
                actual_body_mass_kg=float(cap.bodies.get_masses().numpy()[0,0]))
            stream.write(json.dumps(raw,allow_nan=False)+'\n');last_force=applied
            if frame%round(1/dt)==0:
                stream.flush();write('progress.json',{'sim_s':now,'state':ctrl.state,'claims':ctrl.claims,'lid_positions':{k:v['p'] for k,v in raw['lids'].items()},
                    'head_force_N':raw['head_force_N'],'retainers':cap.law.records,'proof_force_N':applied,'proof_dz_m':dz,'dry_receipts':len(cap._arrived)})
            if ctrl.state=='FAULT' or proof_done or now>=plan['maximum_simulation_s']:break
            if a.case=='empty_lid_supply' and empty_since is not None and frame-empty_since>=round(plan['empty_stock_hold_s']/dt):break
        strong_hold=held_frames==hold_frames and hold_max<=plan['proof_max_displacement_m']
        if a.case=='nominal':
            expected=plan['fastener_break_N']+package['lid_tare_kg']*9.81
            met=strong_hold and rupture_force is not None and abs(rupture_force-expected)<plan['break_bracket_tolerance_N']
        elif a.case=='empty_lid_supply':met=ctrl.state=='WAIT_LID' and not ctrl.claims and not cap.lid_ids
        else:met=(first_separation is not None and max_separation>plan['failure_min_displacement_m']) or (ctrl.state in ('WAIT_LID','FAULT') and not ctrl.claims)
        result.update(case_expectation_met=met,final_sim_s=now,frames=frame,controller_state=ctrl.state,controller_claims=ctrl.claims,
          physical_retainers=cap.law.records,proof_held_s=held_frames*dt,first_separation=first_separation,max_separation_m=max_separation,
          proof_hold_good_samples=held_frames,proof_hold_scheduled_samples=hold_frames,proof_hold_max_displacement_m=hold_max,
          rupture_applied_force_N=rupture_force,closed_frame=closed_frame,initial_lid_count=len(cap.lid_ids),final_lid_count=len(raw['lids']),
          actual_lid_masses_kg=raw['actual_lid_masses_kg'],actual_body_mass_kg=raw['actual_body_mass_kg'],forced_feedback_scans=forced_scans,
          physical_seated_at_end={k:v['seated'] for k,v in raw['geometries'].items()})
        timeline.pause();stage.GetRootLayer().Export(str(a.output/'capper.usda'))
        try:
            from omni.kit.viewport.utility import capture_viewport_to_file,get_active_viewport
            for _ in range(15):app.update()
            capture=capture_viewport_to_file(get_active_viewport(),str(a.output/'capper.png'));app.run_coroutine(capture.wait_for_result(completion_frames=5))
        except Exception as exc:result['capture_error']=repr(exc)
    except Exception as exc:
        result['error']=repr(exc);(a.output/'traceback.txt').write_text(traceback.format_exc())
    finally:
        if stream:stream.close()
        if cap:write('retainer_events.json',cap.law.events);write('dry_part_events.json',cap._dry_events)
        if ctrl:write('controller_events.json',ctrl.events)
        write('feedback_replacement_events.json',faults);write('result.json',result)
        timeline.stop();print(json.dumps(result),flush=True);app.close(exit_code=0 if result['case_expectation_met'] else 1)


if __name__=='__main__':main()

"""Native PhysX resting-creep probe (S0-1N v2 finding), a component experiment, not a plant demo.

S0-1N acceptance v2 stalled because bodies standing still on stopped decks crept sideways (+y, up to
~28 um/s) until B002 left the 2 mm pick tolerance. This probe rebuilds only the parts that touch a
resting body - the line's kinematic surface-velocity decks, its hollow body, its contact material,
offsets, sleep threshold, CCD and step - and measures how far resting bodies move with every deck
stopped. Variants change one setting each, so the cause can be named before any line revision.

Nothing is assigned to a body after physics starts; deck surface velocity is re-set to zero every
frame, as the line does.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from sim.materialflow.filling import body_properties

VARIANTS={
    'baseline':'the line settings: kinematic decks with PhysxSurfaceVelocityAPI (world, zero, re-set every frame), CCD on, sleep threshold 0, contact offset 0.2 mm, rest offset 0',
    'no_reset':'baseline, but the zero surface velocity is written once, not every frame',
    'no_surface_api':'baseline without PhysxSurfaceVelocityAPI on the decks',
    'static_deck':'decks are static colliders (no rigid body, no surface-velocity API)',
    'ccd_off':'baseline with CCD disabled in the scene',
    'sleep_default':'baseline without the sleep-threshold-0 override on bodies',
    'stabilization':'baseline with PhysX scene stabilization enabled',
    'default_offsets':'baseline without the contact/rest offset overrides',
    'pgs':'baseline with the PGS solver instead of the default',
    # Added after the v1 sweep (sweep finding: TGS + surface-velocity API + never-sleeping bodies). Candidate fix.
    'disabled_at_rest':'baseline, but physxSurfaceVelocity:surfaceVelocityEnabled is switched from True to False at run time after the first frame',
    'disabled_then_restart':'disabled_at_rest, then the API is re-enabled at -0.05 m/s (world x) for 1 s after the rest window: the deck must still carry',
}
RESTART_SPEED=.05;RESTART_S=1.
parser=argparse.ArgumentParser()
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--variant',choices=sorted(VARIANTS),required=True)
parser.add_argument('--sim-s',type=float,default=120.)
parser.add_argument('--max-wall-seconds',type=float,default=900)
args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
design_path=ROOT/'configs/design/material_chain_v2.json';plan_path=ROOT/'configs/design/robot_packaging_commissioning_v2.json'
design=json.loads(design_path.read_text());plan=json.loads(plan_path.read_text())
cap_plan=json.loads((ROOT/plan['capper_plan']).read_text());transfer=json.loads((ROOT/plan['robot_transfer_profile']).read_text())
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE')
dt=plan['physics_dt_s'];wall=plan['body_wall_m'];size=design['package']['body_size_m']
# The acceptance-v2 manifest records the reference body tare actually used by the line.
tare=json.loads((ROOT/'outputs/s01n_20261201/acceptance_v2/manifest.json').read_text())['body_tare_kg'] if (ROOT/'outputs/s01n_20261201/acceptance_v2/manifest.json').exists() else design['package']['body_tare_kg']
# Deck kinds as in the line: STAGE/ACC lane zones (0.24 m wide) and the narrow pickup deck.
DECKS=[('STAGE',.40,.24),('ACC',.35,.24),('PICK',.80,transfer['pickup_deck_width_m'])]
CELLS=[(kind,length,width,lane_y,contents) for kind,length,width in DECKS for lane_y in (-.35,-.75) for contents in (0.,1.)]


def write(name,value):
    (args.output/name).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


manifest={'variant':args.variant,'variant_meaning':VARIANTS[args.variant],'scope':'native resting-creep component probe; not a plant or acceptance run',
    'physics_dt_s':dt,'sim_s':args.sim_s,'body_size_m':size,'body_wall_m':wall,'body_tare_kg':tare,
    'contact_offset_m':cap_plan['contact_offset_m'],'rest_offset_m':cap_plan['rest_offset_m'],'friction':{'static':.6,'dynamic':.5},
    'cells':[{'deck':k,'length_m':l,'width_m':w,'lane_y_m':y,'contents_kg':c} for k,l,w,y,c in CELLS],
    'source_sha256':{p:sha(ROOT/p) for p in ('sim/materialflow/native_rest_creep_probe.py','configs/design/material_chain_v2.json','configs/design/robot_packaging_commissioning_v2.json')},
    'post_start_payload_pose_velocity_assignments':0}
write('manifest.json',manifest)
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':640,'height':360,'enable_crashreporter':False,'fast_shutdown':True})
import numpy as np
import omni.timeline
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from pxr import Gf,UsdGeom,UsdPhysics,UsdLux,UsdShade,PhysxSchema


def main():
    v=args.variant;timeline=omni.timeline.get_timeline_interface();result={'variant':v,'completed':False}
    try:
        stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1)
        UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
        UsdLux.DomeLight.Define(stage,'/World/Light').CreateIntensityAttr(700)
        mat=UsdShade.Material.Define(stage,'/World/ContactMaterial')
        api=UsdPhysics.MaterialAPI.Apply(mat.GetPrim());api.CreateStaticFrictionAttr(.6);api.CreateDynamicFrictionAttr(.5);api.CreateRestitutionAttr(0)
        def box(path,center,scale):
            g=UsdGeom.Cube.Define(stage,path);g.CreateSizeAttr(1)
            g.AddTranslateOp().Set(Gf.Vec3d(*map(float,center)));g.AddScaleOp().Set(Gf.Vec3d(*map(float,scale)))
            UsdPhysics.CollisionAPI.Apply(g.GetPrim())
            UsdShade.MaterialBindingAPI.Apply(g.GetPrim()).Bind(mat,UsdShade.Tokens.weakerThanDescendants,'physics')
            if v!='default_offsets':
                ca=PhysxSchema.PhysxCollisionAPI.Apply(g.GetPrim());ca.CreateContactOffsetAttr(cap_plan['contact_offset_m']);ca.CreateRestOffsetAttr(cap_plan['rest_offset_m'])
            return g.GetPrim()
        offset=np.array(design['frame']['world_translation_m'],float);deck_z=design['frame']['deck_z_m'];root_z=design['frame']['package_root_z_m']
        box('/World/Floor',plan['factory_floor_center_m'],plan['factory_floor_size_m'])
        attrs=[];enabled=[];deck_paths=[];body_paths=[];sx,sy,sz=size
        for n,(kind,length,width,lane_y,contents) in enumerate(CELLS):
            x=n*1.0;path=f'/World/Decks/D{n:02d}_{kind}';deck_paths.append(path)
            prim=box(path,np.array([x,lane_y,deck_z-.025])+offset,[length,width,.05])
            if v!='static_deck':
                UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
                if v!='no_surface_api':
                    s=PhysxSchema.PhysxSurfaceVelocityAPI.Apply(prim);s.CreateSurfaceVelocityLocalSpaceAttr(False)
                    attrs.append(s.CreateSurfaceVelocityAttr(Gf.Vec3f(0,0,0)));enabled.append(s.CreateSurfaceVelocityEnabledAttr(True))
            bpath=f'/World/Bodies/B{n:02d}';body_paths.append(bpath)
            root=UsdGeom.Xform.Define(stage,bpath);root.AddTranslateOp().Set(Gf.Vec3d(*map(float,np.array([x,lane_y,root_z])+offset)))
            UsdPhysics.RigidBodyAPI.Apply(root.GetPrim())
            m,com,inertia=body_properties(size,wall,tare,contents)
            ma=UsdPhysics.MassAPI.Apply(root.GetPrim());ma.CreateMassAttr(m);ma.CreateCenterOfMassAttr(Gf.Vec3f(*com))
            ma.CreateDiagonalInertiaAttr(Gf.Vec3f(inertia[0],inertia[4],inertia[8]))
            PhysxSchema.PhysxContactReportAPI.Apply(root.GetPrim()).CreateThresholdAttr(0.)
            if v!='sleep_default':PhysxSchema.PhysxRigidBodyAPI.Apply(root.GetPrim()).CreateSleepThresholdAttr(0.)
            box(bpath+'/Floor',[0,0,-sz/2+wall/2],[sx,sy,wall])
            for sign in (-1,1):
                tag='Minus' if sign<0 else 'Plus'
                box(bpath+'/SideX'+tag,[sign*(sx/2-wall/2),0,wall/2],[wall,sy,sz-wall])
                box(bpath+'/SideY'+tag,[0,sign*(sy/2-wall/2),wall/2],[sx-2*wall,wall,sz-wall])
        bodies=RigidPrim(body_paths,contact_filter_paths=deck_paths,max_contact_count=1024)
        SimulationManager.setup_simulation(dt=dt,device='cpu')
        for prim in stage.Traverse():
            if prim.IsA(UsdPhysics.Scene):
                sa=PhysxSchema.PhysxSceneAPI.Apply(prim);sa.CreateEnableCCDAttr(v!='ccd_off');sa.CreateTimeStepsPerSecondAttr(round(1/dt))
                if v=='stabilization':sa.CreateEnableStabilizationAttr(True)
                if v=='pgs':sa.CreateSolverTypeAttr('PGS')
                result['scene_solver']=str(sa.GetSolverTypeAttr().Get());result['scene_stabilization']=bool(sa.GetEnableStabilizationAttr().Get())
        if SimulationManager.get_active_physics_engine()!='physx':raise ValueError('PhysX required')
        timeline.play()
        for _ in range(8):app.update()
        origin=SimulationManager.get_simulation_time();deadline=time.monotonic()+args.max_wall_seconds;samples=[];frames=0
        while app.is_running() and time.monotonic()<deadline:
            if v!='no_reset' or frames==0:
                for a in attrs:a.Set(Gf.Vec3f(-0.,0,0))
            if v in ('disabled_at_rest','disabled_then_restart') and frames==1:
                for a in enabled:a.Set(False)
            SimulationManager.step();app.update();frames+=1
            now=SimulationManager.get_simulation_time()-origin
            if frames%12==0:
                pos,quat=bodies.get_world_poses();lin,ang=bodies.get_velocities()
                samples.append({'sim_s':now,'position_m':pos.numpy().astype(float).tolist(),'orientation_wxyz':quat.numpy().astype(float).tolist(),
                    'linear_m_s':lin.numpy().astype(float).tolist(),'angular_rad_s':ang.numpy().astype(float).tolist()})
                if len(samples)%100==0:write('progress.json',{'sim_s':now,'frames':frames})
            if now>=args.sim_s:break
        t=np.array([s['sim_s'] for s in samples]);P=np.array([s['position_m'] for s in samples])
        settle=t>=5.;rows=[]
        for n,(kind,length,width,lane_y,contents) in enumerate(CELLS):
            y=P[settle,n,1];x=P[settle,n,0];ts=t[settle]
            rows.append({'deck':kind,'lane_y_m':lane_y,'contents_kg':contents,
                'dy_m':float(y[-1]-y[0]),'dx_m':float(x[-1]-x[0]),'dz_m':float(P[settle,n,2][-1]-P[settle,n,2][0]),
                'y_rate_um_s':float(np.polyfit(ts,y,1)[0]*1e6),'x_rate_um_s':float(np.polyfit(ts,x,1)[0]*1e6),
                'final_offset_y_m':float(P[-1,n,1]-lane_y),'final_z_m':float(P[-1,n,2])})
        result.update(completed=bool(t[-1]>=args.sim_s-1e-6),simulated_s=float(t[-1]),frames=frames,cells=rows,
            max_abs_y_rate_um_s=max(abs(r['y_rate_um_s']) for r in rows),max_abs_dy_m=max(abs(r['dy_m']) for r in rows))
        if v=='disabled_then_restart':
            start,_=bodies.get_world_poses();start=start.numpy().astype(float);t0=SimulationManager.get_simulation_time()
            for a in enabled:a.Set(True)
            while SimulationManager.get_simulation_time()-t0<RESTART_S-1e-9:
                for a in attrs:a.Set(Gf.Vec3f(-RESTART_SPEED,0,0))
                SimulationManager.step();app.update();frames+=1
            end,_=bodies.get_world_poses();end=end.numpy().astype(float)
            moved=[float(end[n,0]-start[n,0]) for n in range(len(CELLS))]
            result['restart']={'speed_m_s':RESTART_SPEED,'duration_s':RESTART_S,'expected_dx_m':-RESTART_SPEED*RESTART_S,'dx_m':moved,
                'minimum_carried_fraction':min(-d/(RESTART_SPEED*RESTART_S) for d in moved)}
        with open(args.output/'samples.json','w',encoding='utf-8') as f:json.dump(samples,f)
    except Exception:
        result['error']=traceback.format_exc()
    finally:
        write('result.json',result);timeline.stop();app.close()


main()

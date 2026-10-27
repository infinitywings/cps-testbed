"""Actual dual-lane contact transport with online instrument-driven reservations.

This is EMPTY-container commissioning. It does not fill, cap, weigh product,
operate a robot/PLC/ROS2, or qualify normal factory production.
"""
import argparse
from dataclasses import asdict
import gzip
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from sim.materialflow.dry_chain import BeltDrive,DryChainController,ZoneReading,topology
from sim.materialflow.transfers import PhysicalCustody

parser=argparse.ArgumentParser()
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--case',choices=['nominal','late_receipt','receiver_block'],required=True)
args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
design_path=ROOT/'configs/design/material_chain_v2.json';plan_path=ROOT/'configs/design/dry_chain_commissioning_v1.json'
design=json.loads(design_path.read_text());plan=json.loads(plan_path.read_text())
zones,initial,paths=topology(design,plan['bodies_per_lane'],tuple(plan['lanes']))
by_name={z.id:z for z in zones};zone_index={z.id:i for i,z in enumerate(zones)}
dt=plan['physics_dt_s'];scan_frames=round(plan['control_period_s']/dt)
if abs(scan_frames*dt-plan['control_period_s'])>1e-10:raise ValueError('Fixed scan must align with physics')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
sources=[Path(__file__),ROOT/'sim/materialflow/dry_chain.py',ROOT/'sim/materialflow/transfers.py',design_path,plan_path]
manifest={'case':args.case,'scope':plan['scope'],'source_sha256':{p.relative_to(ROOT).as_posix():sha(p) for p in sources},
    'plan':plan,'zones':[asdict(z) for z in zones],'lane_paths':paths,'initial_locations':initial,
    'body_tare_kg':design['package']['body_tare_kg'],'body_size_m':design['package']['body_size_m'],
    'physics':'PhysX CPU','surface_velocity_frame':'world, explicitly localSpace=false',
    'controller_sensor_profile':'ideal geometric zone/marker/tag scanners, support instrument and belt encoder; no camera-perception claim',
    'source_inventory':'all bodies placed on declared external staging supports at reset',
    'functional_fill_cap_or_production_performed':False,'whole_testbed_qualified':False,
    'post_start_payload_pose_velocity_mass_assignments':0}


def write(name,value):
    (args.output/name).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')


write('manifest.json',manifest)
for p in sources:
    target=args.output/'source'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE')
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':1280,'height':720,
                  'enable_crashreporter':False,'fast_shutdown':True})
import numpy as np
import omni.timeline
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from pxr import Gf,UsdGeom,UsdPhysics,UsdLux,UsdShade,PhysxSchema


class CommissioningFault:
    """Named public I/O/message changes, without physics or custody handles."""
    def __init__(self,case):self.case=case;self.delayed=False
    def available(self,zone,tick):
        return not(self.case=='receiver_block' and zone=='CAP_A' and tick<90*600)
    def delay(self,row,tick):
        if self.case=='late_receipt' and not self.delayed and row['sender']=='IN_A' and row['receiver']=='FILL_A':
            self.delayed=True;return 5*600
        return 0


def main():
    timeline=omni.timeline.get_timeline_interface();result={'component_expectation_met':False,'case':args.case,'whole_testbed_qualified':False}
    observer=None;controller=None;stream=None
    try:
        stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1)
        UsdLux.DomeLight.Define(stage,'/World/Light').CreateIntensityAttr(700)
        mat=UsdShade.Material.Define(stage,'/World/ContactMaterial')
        api=UsdPhysics.MaterialAPI.Apply(mat.GetPrim());api.CreateStaticFrictionAttr(.6);api.CreateDynamicFrictionAttr(.5);api.CreateRestitutionAttr(0)
        def box(path,center,size,color):
            g=UsdGeom.Cube.Define(stage,path);g.CreateSizeAttr(1)
            g.AddTranslateOp().Set(Gf.Vec3d(*map(float,center)));g.AddScaleOp().Set(Gf.Vec3d(*map(float,size)))
            g.CreateDisplayColorAttr([Gf.Vec3f(*color)]);UsdPhysics.CollisionAPI.Apply(g.GetPrim())
            UsdShade.MaterialBindingAPI.Apply(g.GetPrim()).Bind(mat,UsdShade.Tokens.weakerThanDescendants,'physics')
            return g.GetPrim()
        offset=np.array(design['frame']['world_translation_m'],float)
        box('/World/Floor',[3.95,-.55,-.05],[9.,1.8,.1],[.20,.23,.27])
        attrs={};drives={};belt_paths=[]
        for z in zones:
            path='/World/Belts/'+z.id;belt_paths.append(path)
            center=np.array([(z.inlet_x+z.outlet_x)/2,z.y,z.deck_z-.025])+offset
            color=[.15,.40,.55] if z.lane=='B' else [.60,.40,.15]
            prim=box(path,center,[z.inlet_x-z.outlet_x,z.width,.05],color)
            UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
            surface=PhysxSchema.PhysxSurfaceVelocityAPI.Apply(prim);surface.CreateSurfaceVelocityLocalSpaceAttr(False)
            attrs[z.id]=surface.CreateSurfaceVelocityAttr(Gf.Vec3f(0,0,0))
            drives[z.id]=BeltDrive(design['mechanical_rules']['acceleration_limit_m_s2'])
        for L in plan['lanes']:
            lane=next(l for l in design['lanes'] if l['id']==L)
            for name,plane in [('Index',lane['pickup']['index_stopper_x_m']),('Retainer',lane['pickup']['independent_retainer_x_m'])]:
                center=np.array([plane-.005,lane['y_m'],design['frame']['deck_z_m']+.02])+offset
                box('/World/'+name+'_'+L,center,[.01,.20,.04],[.65,.15,.15])
        item_ids=list(initial);body_paths=[];mass=design['package']['body_tare_kg']
        sx,sy,sz=design['package']['body_size_m'];thickness=.002
        for item in item_ids:
            z=by_name[initial[item]];path='/World/Bodies/'+item;body_paths.append(path)
            root=UsdGeom.Xform.Define(stage,path)
            root.AddTranslateOp().Set(Gf.Vec3d(*map(float,np.array([z.stop_x,z.y,design['frame']['package_root_z_m']])+offset)))
            UsdPhysics.RigidBodyAPI.Apply(root.GetPrim());UsdPhysics.MassAPI.Apply(root.GetPrim()).CreateMassAttr(mass)
            PhysxSchema.PhysxContactReportAPI.Apply(root.GetPrim()).CreateThresholdAttr(0.)
            PhysxSchema.PhysxRigidBodyAPI.Apply(root.GetPrim()).CreateSleepThresholdAttr(0.)
            box(path+'/Floor',[0,0,-sz/2+thickness/2],[sx,sy,thickness],[.85,.65,.20])
            for sign in (-1,1):
                name='Minus' if sign<0 else 'Plus'
                box(path+'/SideX'+name,[sign*(sx/2-thickness/2),0,thickness/2],[thickness,sy,sz-thickness],[.85,.65,.20])
                box(path+'/SideY'+name,[0,sign*(sy/2-thickness/2),thickness/2],[sx-2*thickness,thickness,sz-thickness],[.85,.65,.20])
        bodies=RigidPrim(body_paths,contact_filter_paths=belt_paths,max_contact_count=8192)
        SimulationManager.setup_simulation(dt=dt,device='cpu')
        if SimulationManager.get_active_physics_engine()!='physx':raise ValueError('PhysX required')
        fault=CommissioningFault(args.case)
        controller=DryChainController(zones,paths,receipt_delay=fault.delay,body_length=sx,
            acceleration=design['mechanical_rules']['acceleration_limit_m_s2'],scan_s=plan['control_period_s'],
            anchor_distance=plan['encoder_anchor_distance_m'])
        observer=PhysicalCustody(set(initial.values()),{'native.pose_contact'})
        for item,path in zip(item_ids,body_paths):observer.admit(item,path,initial[item],now=0)
        corners=np.array(list(itertools.product(*[(-s/2,s/2) for s in (sx,sy,sz)])))
        timeline.play()
        for _ in range(8):app.update()
        origin=SimulationManager.get_simulation_time();deadline=time.monotonic()+plan['maximum_wall_s']
        targets={z.id:0. for z in zones};pending_observations={};registered=set();entered=set()
        first_pick={};full_since=None;frames=0;samples=0;falls=[];overlaps=[]
        stream=gzip.open(args.output/'trace.jsonl.gz','wt',encoding='utf-8')
        def snapshot():
            pos,quat=bodies.get_world_poses();linear,angular=bodies.get_velocities()
            positions=pos.numpy();quats=quat.numpy();vel=np.concatenate([linear.numpy(),angular.numpy()],axis=1)
            contacts=bodies.get_contact_force_matrix(dt=dt).numpy();items={}
            for i,item in enumerate(item_ids):
                q=quats[i].astype(float);p=positions[i].astype(float)
                rotation=np.array(Gf.Matrix3d(Gf.Quatd(float(q[0]),Gf.Vec3d(*q[1:]))))
                points=corners@rotation+p
                lo,hi=points.min(axis=0),points.max(axis=0)
                items[item]={'body_path':body_paths[i],'position_world_m':p.tolist(),'orientation_wxyz':q.tolist(),
                    'velocity':vel[i].astype(float).tolist(),'aabb_min_world_m':lo.tolist(),'aabb_max_world_m':hi.tolist(),
                    'aabb_min_cell_m':(lo-offset).tolist(),'aabb_max_cell_m':(hi-offset).tolist(),
                    'position_cell_m':(p-offset).tolist(),
                    'support_forces_N':{z.id:contacts[i,j].astype(float).tolist() for j,z in enumerate(zones) if np.linalg.norm(contacts[i,j])>1e-8}}
            return items
        def instrument_image(items,tick):
            image={}
            for z in zones:
                present=[];full=[];approach=[];seated=[];stopped=[]
                for item,row in items.items():
                    lo,hi=row['aabb_min_cell_m'],row['aabb_max_cell_m'];p=row['position_cell_m']
                    force=row['support_forces_N'].get(z.id,[0,0,0])[2]
                    in_lane=lo[1]>=z.y-z.width/2 and hi[1]<=z.y+z.width/2
                    on_deck=abs(lo[2]-z.deck_z)<.01
                    if not in_lane or not on_deck:continue
                    if hi[0]>z.outlet_x and lo[0]<z.inlet_x:present.append(item)
                    margin=plan['full_receipt_boundary_margin_m']
                    if hi[0]<z.inlet_x-margin and lo[0]>z.outlet_x+margin and force>.25*mass*9.81:full.append(item)
                    if abs(p[0]-(z.stop_x+plan['approach_beam_distance_m']))<=plan['approach_beam_half_width_m']:approach.append(item)
                    if item in full and abs(p[0]-z.stop_x)<=plan['nest_sensor_tolerance_m']:seated.append(item)
                    if math.sqrt(sum(v*v for v in row['velocity'][:3]))<plan['body_stopped_tolerance_m_s']:stopped.append(item)
                image[z.id]=ZoneReading(tuple(sorted(present)),tuple(sorted(full)),tuple(sorted(approach)),
                    tuple(sorted(seated)),tuple(sorted(stopped)),drives[z.id].encoder,drives[z.id].speed,fault.available(z.id,tick))
            return image
        def witness(row,zone,kind,tick,checks):
            return {'observer':'native.pose_contact','tick':tick,'body_path':row['body_path'],'zone':zone,'kind':kind,
                'checks':checks,'position_world_m':row['position_world_m'],'orientation_wxyz':row['orientation_wxyz'],
                'aabb_min_world_m':row['aabb_min_world_m'],'aabb_max_world_m':row['aabb_max_world_m'],
                'support_forces_N':row['support_forces_N']}
        while app.is_running() and time.monotonic()<deadline:
            for name,drive in drives.items():
                speed=drive.step(targets[name],dt);attrs[name].Set(Gf.Vec3f(-speed,0,0))
            app.update();frames+=1;now=SimulationManager.get_simulation_time()-origin;tick=round(now*600)
            items=snapshot()
            for tid,tx in list(pending_observations.items()):
                row=items[tx['item_id']];sender=by_name[tx['sender']];receiver=by_name[tx['receiver']]
                lo,hi=row['aabb_min_cell_m'],row['aabb_max_cell_m']
                if tid not in observer.transfers:
                    if observer.items[tx['item_id']]['owner']==sender.id and lo[0]<sender.outlet_x:
                        observer.observe_departure(tid,tx['item_id'],sender.id,receiver.id,
                            witness(row,sender.id,'departure',tick,{'crossed_source_boundary':True}),now=tick)
                if tid in observer.transfers and observer.transfers[tid]['received_tick'] is None:
                    force=row['support_forces_N'].get(receiver.id,[0,0,0])[2]
                    if hi[0]<receiver.inlet_x and lo[0]>receiver.outlet_x and abs(lo[2]-receiver.deck_z)<.005 and force>.25*mass*9.81:
                        observer.observe_arrival(tid,witness(row,receiver.id,'arrival',tick,{'fully_inside':True,'supported':True,'released':True}),now=tick)
                if tid in observer.transfers and observer.transfers[tid]['received_tick'] is not None:
                    if receiver.id.startswith('PICK_') and receiver.lane not in first_pick:first_pick[receiver.lane]=now
                    pending_observations.pop(tid)
            for item,row in items.items():
                if row['aabb_max_cell_m'][0]<4.4 and item not in entered:
                    entered.add(item)
                if row['position_cell_m'][2]<design['frame']['deck_z_m']-.04 and item not in falls:falls.append(item)
            if frames%scan_frames:continue
            image=instrument_image(items,tick);targets=controller.step(tick,image)
            for tid,tx in controller.declarations.items():
                if tid not in registered:registered.add(tid);pending_observations[tid]=copy_tx=dict(tx)
            for i,left in enumerate(item_ids):
                for right in item_ids[i+1:]:
                    a,b=items[left],items[right]
                    depth=[min(a['aabb_max_world_m'][k],b['aabb_max_world_m'][k])-max(a['aabb_min_world_m'][k],b['aabb_min_world_m'][k]) for k in range(3)]
                    if min(depth)>.005 and [left,right] not in overlaps:overlaps.append([left,right])
            main=[z.id for z in zones if not z.external_source]
            full=all(len(image[n].seated)==1 and image[n].seated[0] in image[n].stopped
                and observer.items[image[n].seated[0]]['owner']==n and controller.locations.get(image[n].seated[0])==n for n in main)
            complete=full and not controller.active and not pending_observations
            full_since=(now if full_since is None else full_since) if complete else None
            stream.write(json.dumps({'tick':tick,'sim_s':now,'items':items,'instrument_image':{n:asdict(v) for n,v in image.items()},
                'commands_m_s':targets,'drive_speed_m_s':{n:v.speed for n,v in drives.items()},
                'controller_locations':controller.locations,'active_transfers':controller.active,
                'reservation_states':{tid:controller.book.records[tid].state for tid in controller.active},
                'physical_owners':{i:r['owner'] for i,r in observer.items.items()},'all_main_positions_full':full},allow_nan=False)+'\n')
            samples+=1
            if samples%10==0:
                stream.flush();write('progress.json',{'sim_s':now,'samples':samples,'first_pick_s':first_pick,
                    'main_parked':sum(len(image[n].seated)==1 and image[n].seated[0] in image[n].stopped for n in main),
                    'active_transfers':len(controller.active),'falls':falls,'overlaps':overlaps})
            if falls or overlaps:break
            if full_since is not None and now-full_since>=plan['main_line_full_stability_s']:
                result['component_expectation_met']=True;break
            if now>=plan['maximum_simulation_s']:break
        result.update(final_sim_s=now,samples=samples,first_pick_s=first_pick,body_count=len(item_ids),
            factory_ingress_ids=sorted(entered),falls=falls,overlaps=overlaps,
            actual_body_masses_kg=bodies.get_masses().numpy().astype(float).reshape(-1).tolist(),
            all_main_positions_full=full,full_stability_s=now-full_since if full_since is not None else 0.,
            controller=controller.summary(),physical_items=observer.items,scope=plan['scope'])
        timeline.pause();stage.GetRootLayer().Export(str(args.output/'dry_chain.usda'))
        try:
            from isaacsim.core.utils.viewports import set_camera_view
            from omni.kit.viewport.utility import capture_viewport_to_file,get_active_viewport
            set_camera_view(eye=np.array([3.0,-4.,4.1]),target=np.array([3.8,-.55,.7]))
            app.update();viewport=get_active_viewport()
            if viewport is not None:app.run_coroutine(capture_viewport_to_file(viewport,str(args.output/'dry_chain.png')).wait_for_result(completion_frames=5))
        except Exception as exc:result['capture_error']=repr(exc)
        write('result.json',result)
    except Exception as exc:
        result['error']=repr(exc);write('failure.json',result)
        (args.output/'failure_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
    finally:
        if stream:stream.close()
        if controller:
            write('controller_events.json',controller.events);write('reservation_events.json',controller.book.events)
            write('controller_checkpoint.json',controller.summary())
        if observer:
            write('physical_events.json',observer.events);write('physical_transfers.json',observer.transfers)
        timeline.stop()
        for _ in range(3):app.update()
        print(json.dumps({k:v for k,v in result.items() if k not in ('controller','physical_items')},allow_nan=False),flush=True)
        app.close(exit_code=0 if result['component_expectation_met'] else 1)


if __name__=='__main__':main()

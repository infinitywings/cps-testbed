"""Diagnostic only: finite prescribed load on supported, predeclared bodies.

The tensor-mass-only case is a counterfactual, never a production coupling.
No case assigns a payload pose/velocity after physics starts.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from sim.materialflow.filling import body_properties
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
p.add_argument('--friction-type',choices=['patch','twoDirectional'],default='patch')
p.add_argument('--friction-correlation',type=float)
p.add_argument('--friction-offset',type=float)
a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
(a.output/'source.py').write_bytes(Path(__file__).read_bytes())
cases=['tensor_free','tensor_clamped','usd_clamped','tensor_clamped_small_offsets','tensor_mass_only_clamped','tensor_roller_clamped']
manifest={'scope':'diagnose live mass/COM/inertia and fixture contact, not filling/production qualification',
 'cases':cases,'friction_type':a.friction_type,'friction_correlation_m':a.friction_correlation,'friction_offset_m':a.friction_offset,
 'input':'each reset fixture body receives prescribed finite0.24kg load at0.02kg/s fromt2..14, then hold to16s',
 'pose_velocity_assignments_after_start':0,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(a.output/'manifest.json').write_text(json.dumps(manifest,indent=2));os.environ['OMNI_KIT_ACCEPT_EULA']='YES'
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':640,'height':480,'fast_shutdown':True,'enable_crashreporter':False})
import numpy as np
import omni.timeline
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from pxr import Gf,UsdGeom,UsdPhysics,UsdShade,PhysxSchema


def main():
    timeline=omni.timeline.get_timeline_interface();rows=[];result={'valid_diagnostic':False,'whole_testbed_qualified':False}
    try:
        stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1)
        mat=UsdShade.Material.Define(stage,'/World/Material');ma=UsdPhysics.MaterialAPI.Apply(mat.GetPrim())
        ma.CreateStaticFrictionAttr(.6);ma.CreateDynamicFrictionAttr(.5);ma.CreateRestitutionAttr(0)
        def box(path,pos,size,small=False):
            q=UsdGeom.Cube.Define(stage,path);q.CreateSizeAttr(1);q.AddTranslateOp().Set(Gf.Vec3d(*map(float,pos)));q.AddScaleOp().Set(Gf.Vec3d(*map(float,size)))
            UsdPhysics.CollisionAPI.Apply(q.GetPrim());UsdShade.MaterialBindingAPI.Apply(q.GetPrim()).Bind(mat,UsdShade.Tokens.weakerThanDescendants,'physics')
            if small:
                c=PhysxSchema.PhysxCollisionAPI.Apply(q.GetPrim());c.CreateContactOffsetAttr(.0005);c.CreateRestOffsetAttr(0.)
            return q.GetPrim()
        paths=[];filters=[];drives={};refs={};mass_apis={}
        for j,name in enumerate(cases):
            y=j*.5;small=name.endswith('small_offsets');prefix='/World/'+name
            filters.append(prefix+'/Plate');box(filters[-1],[0,y,.775],[.7,.28,.05],small)
            path=prefix+'/Body';paths.append(path);root=UsdGeom.Xform.Define(stage,path);root.AddTranslateOp().Set(Gf.Vec3d(0,y,.84))
            UsdPhysics.RigidBodyAPI.Apply(root.GetPrim());m=UsdPhysics.MassAPI.Apply(root.GetPrim());mass_apis[name]=m
            _,com,I=body_properties([.16,.12,.08],.002,.09,0);m.CreateMassAttr(.09);m.CreateCenterOfMassAttr(Gf.Vec3f(*com));m.CreateDiagonalInertiaAttr(Gf.Vec3f(I[0],I[4],I[8]))
            PhysxSchema.PhysxContactReportAPI.Apply(root.GetPrim()).CreateThresholdAttr(0.);PhysxSchema.PhysxRigidBodyAPI.Apply(root.GetPrim()).CreateSleepThresholdAttr(0.)
            box(path+'/Floor',[0,0,-.039],[.16,.12,.002],small)
            for sign in (-1,1):
                n='M' if sign<0 else 'P';box(path+'/X'+n,[sign*.079,0,.001],[.002,.12,.078],small);box(path+'/Y'+n,[0,sign*.059,.001],[.156,.002,.078],small)
            if name=='tensor_free':continue
            for sign in (-1,1):
                roller_case=name=='tensor_roller_clamped'
                key=name+('M' if sign<0 else 'P');jaw=prefix+'/Jaw'+('M' if sign<0 else 'P');center=[0,y+sign*(.115 if roller_case else .11),.83]
                if roller_case:
                    holder=UsdGeom.Xform.Define(stage,jaw);holder.AddTranslateOp().Set(Gf.Vec3d(*center));prim=holder.GetPrim()
                    roller_path=jaw+'Roller';shape=UsdGeom.Cylinder.Define(stage,roller_path);shape.CreateAxisAttr('X');shape.CreateRadiusAttr(.01);shape.CreateHeightAttr(.08)
                    shape.AddTranslateOp().Set(Gf.Vec3d(*center));rp=shape.GetPrim();UsdPhysics.CollisionAPI.Apply(rp);UsdPhysics.RigidBodyAPI.Apply(rp);UsdPhysics.MassAPI.Apply(rp).CreateMassAttr(.02)
                    UsdShade.MaterialBindingAPI.Apply(rp).Bind(mat,UsdShade.Tokens.weakerThanDescendants,'physics');filters.append(roller_path)
                    hinge=UsdPhysics.RevoluteJoint.Define(stage,prefix+'/RollerBearing'+str(sign+1))
                    hinge.CreateBody0Rel().SetTargets([jaw]);hinge.CreateBody1Rel().SetTargets([roller_path]);hinge.CreateAxisAttr('X')
                    hinge.CreateLocalPos0Attr(Gf.Vec3f(0,0,0));hinge.CreateLocalPos1Attr(Gf.Vec3f(0,0,0))
                else:prim=box(jaw,center,[.08,.01,.04],small);filters.append(jaw)
                UsdPhysics.RigidBodyAPI.Apply(prim);UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(.2)
                jt=UsdPhysics.PrismaticJoint.Define(stage,prefix+'/Joint'+str(sign+1));jt.CreateBody1Rel().SetTargets([jaw]);jt.CreateAxisAttr('Y')
                jt.CreateLocalPos0Attr(Gf.Vec3f(*center));jt.CreateLocalPos1Attr(Gf.Vec3f(0,0,0));jt.CreateLowerLimitAttr(-.047 if sign>0 else 0);jt.CreateUpperLimitAttr(.047 if sign<0 else 0)
                d=UsdPhysics.DriveAPI.Apply(jt.GetPrim(),'linear');d.CreateTypeAttr('force');d.CreateStiffnessAttr(5000);d.CreateDampingAttr(100);d.CreateMaxForceAttr(15)
                drives[key]=(d.CreateTargetPositionAttr(0.),sign);refs[key]=jaw
        bodies=RigidPrim(paths,contact_filter_paths=filters,max_contact_count=8192)
        SimulationManager.setup_simulation(dt=1/60,device='cpu')
        for prim in stage.Traverse():
            if prim.IsA(UsdPhysics.Scene):
                api=PhysxSchema.PhysxSceneAPI.Apply(prim)
                allowed=api.GetFrictionTypeAttr().GetMetadata('allowedTokens')
                if allowed and a.friction_type not in allowed:raise ValueError('Requested friction type unsupported by installed schema: '+str(allowed))
                api.CreateFrictionTypeAttr(a.friction_type)
                if a.friction_correlation is not None:api.CreateFrictionCorrelationDistanceAttr(a.friction_correlation)
                if a.friction_offset is not None:api.CreateFrictionOffsetThresholdAttr(a.friction_offset)
                manifest['scene_settings']={'path':str(prim.GetPath()),'allowed_friction_types':list(allowed or []),
                    'friction_type':str(api.GetFrictionTypeAttr().Get()),'correlation_m':float(api.GetFrictionCorrelationDistanceAttr().Get()),
                    'offset_m':float(api.GetFrictionOffsetThresholdAttr().Get())}
        (a.output/'manifest.json').write_text(json.dumps(manifest,indent=2))
        timeline.play()
        for _ in range(8):app.update()
        origin=SimulationManager.get_simulation_time();last_mass=-1
        for frame in range(1,16*60+1):
            now=(frame-1)/60
            for attr,sign in drives.values():attr.Set(-sign*min(.047,max(0.,now-.5)*.09))
            if (frame-1)%6==0:
                load=.02*min(12.,max(0.,now-2))
                if load!=last_mass:
                    for j,name in enumerate(cases):
                        m,com,I=body_properties([.16,.12,.08],.002,.09,load,995.7656)
                        if name=='usd_clamped':
                            ma=mass_apis[name];ma.GetMassAttr().Set(m);ma.GetCenterOfMassAttr().Set(Gf.Vec3f(*com));ma.GetDiagonalInertiaAttr().Set(Gf.Vec3f(I[0],I[4],I[8]))
                        else:
                            bodies.set_masses([[m]],indices=[j])
                            if name!='tensor_mass_only_clamped':bodies.set_coms([com],indices=[j]);bodies.set_inertias([I],indices=[j])
                    last_mass=load
            app.update()
            if frame%6:continue
            pos,q=bodies.get_world_poses();lv,av=bodies.get_velocities();com,cq=bodies.get_coms();normal=bodies.get_contact_force_matrix(dt=1/60).numpy()
            ff,_,counts,starts=bodies.get_friction_data(dt=1/60);ff=ff.numpy();counts=counts.numpy();starts=starts.numpy();friction=np.zeros_like(normal)
            for i in range(len(cases)):
                for k in range(len(filters)):
                    st=int(starts[i,k]);n=int(counts[i,k]);friction[i,k]=ff[st:st+n].sum(axis=0) if n else 0.
            rows.append({'sim_s':SimulationManager.get_simulation_time()-origin,'prescribed_contents_kg':last_mass,
              'cases':{name:{'position':pos.numpy()[j].astype(float).tolist(),'q':q.numpy()[j].astype(float).tolist(),
               'v_com':lv.numpy()[j].astype(float).tolist(),'omega':av.numpy()[j].astype(float).tolist(),
               'mass':float(bodies.get_masses().numpy()[j,0]),'com':com.numpy()[j].astype(float).tolist(),
               'normal_force_N':normal[j].sum(axis=0).astype(float).tolist(),
               'friction_force_N':friction[j].sum(axis=0).astype(float).tolist()} for j,name in enumerate(cases)}})
        result.update(valid_diagnostic=True,summary={name:{'minimum_root_z':min(r['cases'][name]['position'][2] for r in rows),
            'maximum_root_z':max(r['cases'][name]['position'][2] for r in rows),'final':rows[-1]['cases'][name]} for name in cases})
    except Exception as exc:
        result['error']=repr(exc);(a.output/'traceback.txt').write_text(traceback.format_exc())
    finally:
        (a.output/'trace.json').write_text(json.dumps(rows,allow_nan=False));(a.output/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False))
        timeline.stop();print(json.dumps(result),flush=True);app.close(exit_code=0 if result['valid_diagnostic'] else 1)


if __name__=='__main__':main()

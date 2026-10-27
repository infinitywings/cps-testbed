"""Actual UR10 + physical body-tool mount/frame calibration, no payload credit."""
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
from sim.robotcell.kinematics import URDFKinematics,transform
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--dt',type=float);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
plan_path=ROOT/'configs/design/robot_handling_v3.json';plan=json.loads(plan_path.read_text());spec_path=ROOT/plan['robot_spec'];spec=json.loads(spec_path.read_text())
grip_path=ROOT/plan['gripper_plan'];grip_plan=json.loads(grip_path.read_text());dt=a.dt or plan['physics_dt_s'];robot_path=plan['robot_prim']
if min(abs(dt-v) for v in (plan['physics_dt_s'],plan['reference_physics_dt_s']))>1e-12:raise ValueError('Unsupported arm physics step')
sources=[Path(__file__),plan_path,spec_path,grip_path,ROOT/'sim/materialflow/native_body_gripper.py',ROOT/'sim/robotcell/kinematics.py']
sha=lambda v:hashlib.sha256(v.read_bytes()).hexdigest()
def write(name,value):(a.output/name).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')
write('manifest.json',{'scope':'Actual six-axis body-tool mounting, measured flange/URDF frames and unloaded hover moves only; no payload/ROS2/production or collision-free-cell qualification',
    'plan':plan,'actual_physics_dt_s':dt,'gripper_plan':grip_plan,'source_sha256':{s.relative_to(ROOT).as_posix():sha(s) for s in sources},'whole_testbed_qualified':False})
for s in sources:
    target=a.output/'source'/s.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(s.read_bytes())
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE',ROS_DISTRO='jazzy',RMW_IMPLEMENTATION='rmw_zenoh_cpp')
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':1280,'height':720,'fast_shutdown':True,'enable_crashreporter':False})
import numpy as np
import carb.settings
import omni.timeline
import isaacsim.core.experimental.utils.app as app_utils
import isaacsim.core.experimental.utils.stage as stage_utils
from isaacsim.core.experimental.prims import Articulation,RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from isaacsim.core.rendering_manager import ViewportManager
from isaacsim.storage.native import get_assets_root_path_async
from scipy.spatial.transform import Rotation
from pxr import Gf,Usd,UsdGeom,UsdPhysics,UsdLux,PhysxSchema
from sim.materialflow.native_body_gripper import BodyGripper


def quat(T):
    x,y,z,w=Rotation.from_matrix(T[:3,:3]).as_quat();return [float(w),float(x),float(y),float(z)]


def main():
    timeline=omni.timeline.get_timeline_interface();stream=None;result={'mount_probe_passed':False,'whole_testbed_qualified':False};frame=0
    try:
        app_utils.enable_extension('isaacsim.ros2.control');app.update()
        from isaacsim.ros2.control.urdf_synth import build_full_urdf
        stage=stage_utils.create_new_stage();stage_utils.set_stage_units(meters_per_unit=1);UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z);UsdPhysics.SetStageKilogramsPerUnit(stage,1.)
        mount=UsdGeom.Xform.Define(stage,'/World/RobotMount');mount.AddTranslateOp().Set(Gf.Vec3d(*plan['base_translation_m']))
        asset=app.run_coroutine(get_assets_root_path_async())+plan['asset_relative_path'];stage_utils.add_reference_to_stage(usd_path=asset,path=robot_path)
        for _ in range(15):app.update()
        robot_prim=stage.GetPrimAtPath(robot_path);variants={n:robot_prim.GetVariantSets().GetVariantSet(n).GetVariantNames() for n in robot_prim.GetVariantSets().GetNames()}
        write('asset_inventory.json',{'asset':asset,'variants':variants,'layers':[{'identifier':l.identifier,'sha256':hashlib.sha256(l.ExportToString().encode()).hexdigest()} for l in stage.GetUsedLayers()]})
        if any('SurfaceGripper' in str(p.GetPath()) for p in stage.Traverse()):raise ValueError('Bare robot asset required; existing adhesion tool cannot remain active')
        flange_path=robot_path+'/'+plan['flange_link'];base_path=robot_path+'/'+plan['base_link']
        if not stage.GetPrimAtPath(flange_path) or not stage.GetPrimAtPath(base_path):raise ValueError('Declared flange/base missing')
        authored_base=np.array(UsdGeom.Xformable(stage.GetPrimAtPath(base_path)).ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
        xml=build_full_urdf(stage,robot_path);(a.output/'robot.urdf').write_text(xml,encoding='utf-8')
        fk=URDFKinematics(xml,spec['joints'],plan['flange_link']);base_fk=URDFKinematics(xml,[],plan['base_link'])
        # Author a tool consistent with the asset's current reset transform.
        T_WF=np.array(UsdGeom.Xformable(stage.GetPrimAtPath(flange_path)).ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
        angle=grip_plan['robot_mount_candidate']['grasp_rotation_about_flange_Y_rad'];T_FG=transform(grip_plan['robot_mount_candidate']['flange_local_translation_m'],[math.cos(angle/2),0,math.sin(angle/2),0]);T_WG=T_WF@T_FG
        tool=BodyGripper(stage,grip_plan,position=T_WG[:3,3],orientation=quat(T_WG),parent=flange_path,parent_local_position=T_FG[:3,3],parent_local_rotation=quat(T_FG))
        if plan['include_fixed_tool_in_articulation']:
            UsdPhysics.FixedJoint(stage.GetPrimAtPath(tool.root+'/Joints/FlangeMount')).CreateExcludeFromArticulationAttr(False)
        tool.box('/World/Floor',[0,0,-.05],[5,5,.1],[.2,.23,.27]);tool.box('/World/Pedestal',[0,0,.34],[.35,.35,.68],[.25,.3,.35])
        for i,(name,center) in enumerate(plan['station_body_centers_m'].items()):tool.box('/World/Fixtures/'+name,[center[0],center[1],center[2]-.065],[.4,.06,.05],[.55,.4,.2] if i<2 else [.2,.4,.55])
        UsdLux.DomeLight.Define(stage,'/World/Light').CreateIntensityAttr(700.)
        solver_settings=[]
        for prim in stage.Traverse():
            if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                api=PhysxSchema.PhysxRigidBodyAPI.Apply(prim);api.CreateSolverPositionIterationCountAttr(plan['solver_position_iterations']);api.CreateSolverVelocityIterationCountAttr(plan['solver_velocity_iterations'])
                solver_settings.append({'path':str(prim.GetPath()),'kind':'rigid','position':api.GetSolverPositionIterationCountAttr().Get(),'velocity':api.GetSolverVelocityIterationCountAttr().Get()})
            if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
                api=PhysxSchema.PhysxArticulationAPI.Apply(prim);api.CreateSolverPositionIterationCountAttr(plan['solver_position_iterations']);api.CreateSolverVelocityIterationCountAttr(plan['solver_velocity_iterations'])
                solver_settings.append({'path':str(prim.GetPath()),'kind':'articulation','position':api.GetSolverPositionIterationCountAttr().Get(),'velocity':api.GetSolverVelocityIterationCountAttr().Get()})
        write('solver_settings.json',solver_settings)
        flange=RigidPrim([flange_path]);base=RigidPrim([base_path]);SimulationManager.setup_simulation(dt=dt,device='cpu')
        if SimulationManager.get_active_physics_engine()!='physx':raise ValueError('PhysX required')
        for prim in stage.Traverse():
            if prim.IsA(UsdPhysics.Scene):
                api=PhysxSchema.PhysxSceneAPI.Apply(prim);api.CreateTimeStepsPerSecondAttr(round(1/dt));api.CreateEnableCCDAttr(True)
        ViewportManager.set_camera_view('/OmniverseKit_Persp',eye=[2.7,-2.7,2.4],target=[.25,0,1.0]);timeline.play()
        for _ in range(8):app.update()
        carb.settings.get_settings().set_bool('/app/player/playSimulations',False);robot=Articulation(robot_path)
        names=list(robot.dof_names)
        if set(names)!=set(spec['joints']):raise ValueError('Tool altered arm DOF contract: '+str(names))
        idx=[names.index(n) for n in spec['joints']]
        clock=[]
        for _ in range(3):
            t0=SimulationManager.get_simulation_time();n0=SimulationManager.get_num_physics_steps();SimulationManager.step();t1=SimulationManager.get_simulation_time();n1=SimulationManager.get_num_physics_steps();app.update();n2=SimulationManager.get_num_physics_steps();clock.append({'manual_dt_s':t1-t0,'manual_steps':n1-n0,'render_extra_steps':n2-n1})
        write('clock_driver_checks.json',clock)
        if any(abs(c['manual_dt_s']-dt)>1e-8 or c['manual_steps']!=1 or c['render_extra_steps']!=0 for c in clock):raise ValueError('Clock mismatch')
        origin=SimulationManager.get_simulation_time();deadline=time.monotonic()+plan['maximum_wall_s'];stream=gzip.open(a.output/'trace.jsonl.gz','wt',encoding='utf-8');records=[];world_root=None;maximum_mount=[0.,0.];maximum_fk=[0.,0.]
        def sample(target,phase):
            nonlocal frame
            if time.monotonic()>deadline:raise TimeoutError('Native mount calibration wall limit')
            full=robot.get_dof_positions().numpy().copy();full[0,idx]=target;robot.set_dof_position_targets(full);tool.command(close=False);tool.before_physics(dt)
            SimulationManager.step();app.update();frame+=1;now=SimulationManager.get_simulation_time()-origin
            if abs(now-frame*dt)>1e-7:raise ValueError('Physical clock discontinuity')
            q=robot.get_dof_positions().numpy()[0,idx].astype(float);F=BodyGripper.states(flange)[0];B=BodyGripper.states(base)[0];G=tool.read()['carrier']
            Tf=transform(F['p'],F['q']);Tg=transform(G['p'],G['q']);expected=Tf@T_FG
            mount_error=[float(np.linalg.norm(Tg[:3,3]-expected[:3,3])),float(np.linalg.norm(Rotation.from_matrix(Tg[:3,:3]@expected[:3,:3].T).as_rotvec()))]
            if frame>round(plan['home_motion_s']/dt):maximum_mount[:]=[max(a,b) for a,b in zip(maximum_mount,mount_error)]
            row={'frame':frame,'sim_s':now,'phase':phase,'joints':q.tolist(),'target':list(target),'flange':F,'base':B,'grasp':G,'tool':tool.read(),'mount_error_m_rad':mount_error}
            if world_root is not None:
                predicted=world_root@fk.forward(q);error=[float(np.linalg.norm(predicted[:3,3]-Tg[:3,3])),float(np.linalg.norm(Rotation.from_matrix(predicted[:3,:3]@Tg[:3,:3].T).as_rotvec()))]
                maximum_fk[:]=[max(a,b) for a,b in zip(maximum_fk,error)];row['predicted_grasp_world']=predicted.tolist();row['fk_error_m_rad']=error
            stream.write(json.dumps(row,allow_nan=False)+'\n');return q,Tf,transform(B['p'],B['q']),Tg
        def move(goal,duration,phase):
            start=robot.get_dof_positions().numpy()[0,idx].astype(float);count=round(duration/dt);latest=None
            for i in range(1,count+1):
                u=i/count;h=10*u**3-15*u**4+6*u**5;latest=sample(start+(np.array(goal)-start)*h,phase)
            for _ in range(round(plan['joint_settle_s']/dt)):latest=sample(np.array(goal),phase+'_settle')
            error=float(np.max(np.abs(latest[0]-goal)))
            if error>plan['joint_tolerance_rad']:raise ValueError('Actual joint target not reached: '+phase+':'+str(error))
            return latest,error
        latest,_=move(plan['home_joints_rad'],plan['home_motion_s'],'home')
        q,Tf,Tb,Tg=latest
        base_error=float(np.linalg.norm(Tb[:3,3]-authored_base[:3,3]));write('base_mount_readback.json',{'authored':authored_base.tolist(),'actual':Tb.tolist(),'position_error_m':base_error})
        if base_error>plan['mount_position_tolerance_m']:raise ValueError('Robot base did not retain its declared pedestal mounting')
        world_root=Tb@np.linalg.inv(base_fk.forward([]));correction=np.linalg.inv(fk.forward(q))@np.linalg.inv(world_root)@Tf;fk.tip=correction@T_FG
        write('frame_calibration.json',{'world_root':world_root.tolist(),'urdf_to_native_flange':correction.tolist(),'flange_to_grasp':T_FG.tolist(),'calibration_joints':q.tolist(),'measured_base_world':Tb.tolist(),'measured_grasp_world':Tg.tolist()})
        for name,center in plan['station_body_centers_m'].items():
            target=np.eye(4);target[:3,3]=np.array(center)+[0,0,plan['hover_above_body_center_m']]
            goal,errors=fk.solve(np.linalg.inv(world_root)@target,q);latest,joint_error=move(goal,plan['joint_move_minimum_s'],name+'_hover');q=latest[0]
            records.append({'station':name,'joints':goal.tolist(),'solver_errors':errors,'actual_joint_error_rad':joint_error,'actual_grasp':latest[3].tolist(),'target_grasp':target.tolist()})
        write('waypoints.json',records)
        result.update(mount_probe_passed=maximum_mount[0]<plan['mount_position_tolerance_m'] and maximum_mount[1]<plan['mount_rotation_tolerance_rad'] and maximum_fk[0]<plan['fk_position_tolerance_m'] and maximum_fk[1]<plan['fk_rotation_tolerance_rad'],
            frames=frame,maximum_mount_error_m_rad=maximum_mount,maximum_fk_error_m_rad=maximum_fk,waypoint_count=len(records),payload_count=0,actual_ROS2_control=False)
        timeline.pause();stage.GetRootLayer().Export(str(a.output/'arm_mount.usda'))
        from omni.kit.viewport.utility import get_active_viewport,capture_viewport_to_file
        view=get_active_viewport()
        if view is not None:app.run_coroutine(capture_viewport_to_file(view,str(a.output/'arm_mount.png')).wait_for_result(completion_frames=5))
        write('result.json',result)
    except Exception as exc:
        result['error']=repr(exc);write('failure.json',result);(a.output/'failure_traceback.txt').write_text(traceback.format_exc())
    finally:
        if stream:stream.close()
        timeline.stop()
        for _ in range(3):app.update()
        print(json.dumps(result,allow_nan=False),flush=True);app.close(exit_code=0 if result['mount_probe_passed'] else 1)


if __name__=='__main__':main()

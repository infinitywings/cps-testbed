"""Fresh saved-URDF unload IK check. No physics/contact/production credit."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from sim.robotcell.kinematics import URDFKinematics
from sim.materialflow.unloading import target_pose
from sim.materialflow.path_planning import cartesian_joint_path

ROOT=Path(__file__).resolve().parents[1]


def check(folder,unload_path):
    read=lambda path:json.loads(Path(path).read_text())
    m=read(folder/'manifest.json');cal=read(folder/'robot_frame_calibration.json');loading=read(folder/'robot_preflight_paths.json')
    transfer=m['robot_transfer_plan'];arm=read(folder/'source'/transfer['arm_profile']);spec=read(folder/'source'/arm['robot_spec']);grip=read(folder/'source'/transfer['gripper_plan'])
    unload=read(unload_path);out=read(ROOT/unload['outbound_profile']);package=m['package'];xml=(folder/'robot.urdf').read_text()
    mount=np.array(cal['flange_to_grasp']);root=np.array(cal['world_root']);correction=np.array(cal['correction'])
    fk=URDFKinematics(xml,spec['joints'],arm['flange_link'],tip_transform=correction@mount)
    paths={};max_position=max_rotation=0.
    for route in out['routes']:
        q=np.array(loading['Q_SAFE']['path'][-1]);start=np.array(loading['Q_SAFE']['target']);paths[route]={}
        for name in unload['motion_durations_s']:
            pose=target_pose(name,transfer,package,out,route);target=np.eye(4);target[:3,3]=pose['position_m'];target[:3,:3]=Rotation.from_euler('z',pose['yaw_rad']).as_matrix()
            try:path=cartesian_joint_path(fk,root,start,target,q,transfer['cartesian_path_points'])
            except Exception as error:
                paths[route][name]={'target':target.tolist(),'error':repr(error),'start':start.tolist(),'start_joints_rad':q.tolist()}
                return {'passed':False,'failed_route':route,'failed_motion':name,'error':repr(error),'paths':paths,
                        'scope':'offline_saved_URDF_cartesian_unload_kinematics_only','whole_testbed_qualified':False}
            q=path[-1]
            actual=root@fk.forward(q);pe=float(np.linalg.norm(actual[:3,3]-target[:3,3]));re=float(np.linalg.norm(Rotation.from_matrix(actual[:3,:3]@target[:3,:3].T).as_rotvec()))
            max_position=max(max_position,pe);max_rotation=max(max_rotation,re)
            paths[route][name]={'target':target.tolist(),'path':path.tolist(),'endpoint_error_m_rad':[pe,re]};start=target
    return {'passed':True,'scope':'offline_saved_URDF_cartesian_unload_kinematics_only','paths':paths,
            'maximum_endpoint_error_m_rad':[max_position,max_rotation],
            'source_sha256':{path.relative_to(ROOT).as_posix():hashlib.sha256(path.read_bytes()).hexdigest() for path in [ROOT/'sim/materialflow/unloading.py',ROOT/'sim/materialflow/path_planning.py',unload_path,ROOT/unload['outbound_profile']]},
            'URDF_sha256':hashlib.sha256((folder/'robot.urdf').read_bytes()).hexdigest(),'physics_or_payload_qualified':False,'whole_testbed_qualified':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--unload-plan',type=Path,default=ROOT/'configs/design/robot_unloading_v2.json');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    try:r=check(a.folder.resolve(),a.unload_plan.resolve())
    except Exception as e:r={'passed':False,'error':repr(e),'scope':'offline_kinematics_only','whole_testbed_qualified':False}
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8');print(json.dumps({key:value for key,value in r.items() if key!='paths'},indent=2));raise SystemExit(0 if r['passed'] else 1)


if __name__=='__main__':main()

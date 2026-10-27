"""Independent URDF/pose reconstruction of the actual unloaded arm mount probe."""
import argparse
import gzip
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from scipy.spatial.transform import Rotation
from setup.audit_capping import load,sha,matrix


def pose(part):
    q=np.array(part['q'],float);q/=np.linalg.norm(q);T=np.eye(4);T[:3,:3]=matrix(q);T[:3,3]=part['p'];return T


def turn(axis,angle):
    a=np.array(axis,float);a/=np.linalg.norm(a);x,y,z=a;K=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    return np.eye(3)+math.sin(angle)*K+(1-math.cos(angle))*(K@K)


def urdf_records(xml):
    records={}
    for j in ET.fromstring(xml).findall('joint'):
        origin=j.find('origin');xyz=[float(v) for v in origin.get('xyz','0 0 0').split()] if origin is not None else [0]*3
        rpy=[float(v) for v in origin.get('rpy','0 0 0').split()] if origin is not None else [0]*3
        T=np.eye(4);T[:3,3]=xyz;T[:3,:3]=turn([0,0,1],rpy[2])@turn([0,1,0],rpy[1])@turn([1,0,0],rpy[0])
        axis=j.find('axis');axis=[float(v) for v in axis.get('xyz','1 0 0').split()] if axis is not None else [1,0,0]
        records[j.find('child').get('link')]={'parent':j.find('parent').get('link'),'name':j.get('name'),'kind':j.get('type'),'T':T,'axis':axis}
    return records


def forward(records,tip,joints):
    chain=[]
    while tip in records:chain.append(records[tip]);tip=records[tip]['parent']
    T=np.eye(4)
    for j in reversed(chain):
        T=T@j['T'];M=np.eye(4)
        if j['kind'] in ('revolute','continuous'):M[:3,:3]=turn(j['axis'],joints[j['name']])
        elif j['kind']=='prismatic':M[:3,3]=np.array(j['axis'])*joints[j['name']]
        T=T@M
    return T


def difference(a,b):return [float(np.linalg.norm(a[:3,3]-b[:3,3])),float(np.linalg.norm(Rotation.from_matrix(a[:3,:3]@b[:3,:3].T).as_rotvec()))]


def audit(folder):
    m=load(folder/'manifest.json');p=m['plan'];r=load(folder/'result.json');dt=m['actual_physics_dt_s'];c=load(folder/'frame_calibration.json');spec=load(folder/'source'/p['robot_spec'])
    records=urdf_records((folder/'robot.urdf').read_text());mount=np.eye(4);mount[:3,:3]=turn([0,1,0],m['gripper_plan']['robot_mount_candidate']['grasp_rotation_about_flange_Y_rad']);mount[:3,3]=m['gripper_plan']['robot_mount_candidate']['flange_local_translation_m']
    checks={'saved_sources':all(sha(folder/'source'/n)==v for n,v in m['source_sha256'].items()),'no_native_failure':not(folder/'failure.json').exists(),
        'clock':all(abs(v['manual_dt_s']-dt)<1e-8 and v['manual_steps']==1 and v['render_extra_steps']==0 for v in load(folder/'clock_driver_checks.json')),
        'six_joint_motor_targets_reached':True,'base_mount':True,'calibration_derived_from_measured_pose':False,
        'unloaded_scope_only':r['payload_count']==0 and r['actual_ROS2_control'] is False and r['whole_testbed_qualified'] is False}
    authored=np.array(load(folder/'base_mount_readback.json')['authored']);max_mount=[0.,0.];max_fk=[0.,0.];frame=0;last_home=None;root=None;correction=None;phase_last={};saved_prediction_error=0.
    with gzip.open(folder/'trace.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);frame+=1;checks['clock'] &= row['frame']==frame and abs(row['sim_s']-frame*dt)<1e-7
            F=pose(row['flange']);G=pose(row['grasp']);B=pose(row['base']);q=dict(zip(spec['joints'],row['joints']))
            checks['base_mount'] &= difference(B,authored)[0]<p['mount_position_tolerance_m']
            err=difference(G,F@mount)
            if frame>round(p['home_motion_s']/dt):max_mount=[max(a,b) for a,b in zip(max_mount,err)]
            if row['phase']=='home_settle':last_home=row
            if 'predicted_grasp_world' in row:
                if root is None:
                    home_q=dict(zip(spec['joints'],last_home['joints']));home_base=pose(last_home['base']);home_flange=pose(last_home['flange'])
                    root=home_base@np.linalg.inv(forward(records,p['base_link'],{}))
                    correction=np.linalg.inv(forward(records,p['flange_link'],home_q))@np.linalg.inv(root)@home_flange
                    checks['calibration_derived_from_measured_pose']=np.max(np.abs(root-np.array(c['world_root'])))<1e-8 and np.max(np.abs(correction-np.array(c['urdf_to_native_flange'])))<1e-8
                pred=root@forward(records,p['flange_link'],q)@correction@mount
                err=difference(pred,G);max_fk=[max(a,b) for a,b in zip(max_fk,err)];saved_prediction_error=max(saved_prediction_error,float(np.max(np.abs(pred-np.array(row['predicted_grasp_world'])))))
            phase_last[row['phase']]=row
    for phase,row in phase_last.items():
        if phase.endswith('_settle'):checks['six_joint_motor_targets_reached'] &= max(abs(a-b) for a,b in zip(row['joints'],row['target']))<p['joint_tolerance_rad']
    checks['full_declared_hover_sequence']=set(name+'_hover_settle' for name in p['station_body_centers_m'])<=set(phase_last)
    expected_time=p['home_motion_s']+p['joint_settle_s']+len(p['station_body_centers_m'])*(p['joint_move_minimum_s']+p['joint_settle_s'])
    checks['clock'] &= frame==round(expected_time/dt)==r['frames']
    checks['actual_fixed_mount_bound']=max_mount[0]<p['mount_position_tolerance_m'] and max_mount[1]<p['mount_rotation_tolerance_rad']
    checks['independent_URDF_grasp_prediction']=max_fk[0]<p['fk_position_tolerance_m'] and max_fk[1]<p['fk_rotation_tolerance_rad'] and saved_prediction_error<1e-6
    checks['producer_flag_agrees']=r['mount_probe_passed'] is True
    checks={k:bool(v) for k,v in checks.items()}
    return {'folder':str(folder),'passed':all(checks.values()),'checks':checks,'physics_dt_s':dt,'frames':frame,'maximum_mount_error_m_rad':max_mount,
        'maximum_fk_error_m_rad':max_fk,'maximum_saved_prediction_reconstruction_error':saved_prediction_error,'source_sha256':m['source_sha256'],'actual_ROS2_control':False,'payload_count':0,'whole_testbed_qualified':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('folders',type=Path,nargs='+');p.add_argument('--output',type=Path,required=True);a=p.parse_args();runs=[]
    for folder in a.folders:
        try:runs.append(audit(folder))
        except Exception as exc:runs.append({'folder':str(folder),'passed':False,'error':repr(exc)})
    same=all(r.get('source_sha256')==runs[0].get('source_sha256') for r in runs);out={'passed':same and all(r['passed'] for r in runs),'same_declared_sources':same,'runs':runs,'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2));raise SystemExit(0 if out['passed'] else 1)


if __name__=='__main__':main()

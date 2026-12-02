"""Reconstruct the short idle fixture check from actual rigid-body poses."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import math
from setup.audit_arm_mount import pose,difference
import numpy as np


def audit(folder,*,from_path=False):
    folder=Path(folder)
    manifest=json.loads((folder/'manifest.json').read_text())
    result=json.loads((folder/'result.json').read_text())
    hardware=json.loads((folder/'q502_hardware.json').read_text())
    p=manifest['q502_proof_plan'];dt=manifest['plan']['physics_dt_s']
    checks={'source_snapshots_match':True,'full_physics_horizon':True,
            'raw_encoder_reconstruction':True,'every_home_encoder_within_1mm':True,
            'fine_relative_speed_within_1mm_s':True,'only_idle_not_a_retention_proof':True,
            'zero_idle_actuator_effort':True,'contact_views_readable':True}
    if from_path and result.get('unloaded_robot_path_preflight') is not True:raise ValueError('Explicit complete unloaded path source required')
    reset=None
    if p.get('robot_reset_joints'):
        reset=json.loads((folder/'robot_home_reset.json').read_text())
        checks.update(actual_declared_home_initial_state=True,unchanged_product_reset_poses=reset['product_transforms_unchanged'] is True,
                      no_runtime_robot_pose_reset=reset['post_start_joint_pose_resets']==0,
                      metric_collision_geometry_present=bool(hardware.get('collision_bounds_sources')) and all(max(abs(a),abs(b))<2. for bound in hardware['robot_link_local_bounds'].values() for a,b in zip(bound['min'],bound['max'])),
                      no_actual_startup_robot_fixture_contact=result['maximum_robot_fixture_contact_N']<=p['maximum_unintended_robot_fixture_contact_N'])
    for name,digest in manifest['source_sha256'].items():
        checks['source_snapshots_match'] &= hashlib.sha256((folder/'source'/name).read_bytes()).hexdigest()==digest
    # S0-1N v4 reader revision: the finite lid census comes from the run's capper plan (3 -> 6 per lane), not a literal 6.
    lid_count=manifest['capper_plan']['lids_per_lane']*len(manifest['plan']['lanes'])
    count=last=0;maximum={k:0. for k in hardware['axes']};max_speed=0.
    with gzip.open(folder/'q502_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);raw=row['raw'];last+=1
            checks['full_physics_horizon'] &= row['frame']==last and abs(row['sim_s']-last*dt)<1e-7
            checks['only_idle_not_a_retention_proof'] &= row['control']['state']=='IDLE' and row['control']['verdict'] is None
            checks['zero_idle_actuator_effort'] &= raw['fine_actuator_head_force_N']==raw['fine_actuator_carrier_force_N']==0.
            checks['contact_views_readable'] &= len(raw['hook_normal_forces_N'])==2 and len(raw['clamp_normal_forces_N'])==2 and len(raw['lid_normal_forces_N'])==lid_count
            encoders={}
            for key,a in hardware['axes'].items():
                k='XYZ'.index(a['axis']);value=raw['axis_states'][key]['p'][k]-a['reference_m'][k]
                if a['parent']:
                    value-=raw['axis_states'][a['parent']]['p'][k]-hardware['axes'][a['parent']]['reference_m'][k]
                encoders[key]=value
                checks['raw_encoder_reconstruction'] &= abs(value-raw['encoders_m'][key])<1e-9
            if p['fixture_home_check_s']-p['fixture_home_stability_s']<=row['tick']/600<=p['fixture_home_check_s']:
                count+=1
                for key,value in encoders.items():maximum[key]=max(maximum[key],abs(value))
                speed=abs(raw['axis_states']['FineZ']['v'][2]-raw['axis_states']['CoarseZ']['v'][2]);max_speed=max(max_speed,speed)
                checks['fine_relative_speed_within_1mm_s'] &= speed<=p['maximum_idle_axis_speed_m_s']
            if reset and row['tick']/600<=p['fixture_home_check_s']:
                for path,b in raw['robot_bounds'].items():
                    error=difference(pose(b['pose']),np.array(reset['initial_home_world'][path]))
                    checks['actual_declared_home_initial_state'] &= error[0]<.001 and error[1]<.005
    expected_horizon=result['final_sim_s'] if from_path else p['fixture_home_check_s']
    checks['full_physics_horizon'] &= last==round(expected_horizon/dt) and count==round(p['fixture_home_stability_s']/dt)+1
    checks['every_home_encoder_within_1mm'] &= all(v<=p['axis_position_tolerance_m'] for v in maximum.values())
    checks['only_idle_not_a_retention_proof'] &= result['Q502_inspection_performed'] is False and result['actual_robot_handling_observed'] is False
    checks={k:bool(v) for k,v in checks.items()}
    return {'passed':all(checks.values()),'scope':'idle_Q502_fixture_only','checks':checks,
            'window_physics_samples':count,'maximum_home_errors_m':maximum,'maximum_relative_fine_speed_m_s':max_speed,
            'source_sha256':manifest['source_sha256'],'source_case':str(folder),'whole_testbed_qualified':False,
            'idle_window_from_complete_unloaded_path':from_path,
            'proof_qualified':False,'auditor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--from-path',action='store_true');a=p.parse_args()
    try:r=audit(a.folder,from_path=a.from_path)
    except Exception as e:r={'passed':False,'error':repr(e),'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in r.items() if k!='source_sha256'},indent=2));raise SystemExit(0 if r['passed'] else 1)


if __name__=='__main__':main()

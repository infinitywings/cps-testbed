"""Offline unloaded actual-robot/fixture path admission, not product qualification."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from setup.audit_arm_mount import pose,urdf_records,forward,difference,turn
from setup.robot_motion_readback import RobotMotionReadback


def audit(folder,*,cycle=False):
    folder=Path(folder)
    load=lambda name:json.loads((folder/name).read_text())
    m,r,h=load('manifest.json'),load('result.json'),load('q502_hardware.json')
    plan=m['q502_proof_plan'];p=m['robot_transfer_plan'];arm=load('source/'+p['arm_profile']);grip=load('source/'+p['gripper_plan']);spec=load('source/'+arm['robot_spec'])
    c=load('robot_frame_calibration.json');records=urdf_records((folder/'robot.urdf').read_text());root=np.array(c['world_root']);correction=np.array(c['correction'])
    mount=np.eye(4);mount[:3,:3]=turn([0,1,0],grip['robot_mount_candidate']['grasp_rotation_about_flange_Y_rad']);mount[:3,3]=grip['robot_mount_candidate']['flange_local_translation_m']
    events=load('robot_motion_events.json');goals={e['token']:e['path'][-1] for e in events if 'path' in e};goals['HOME:startup']=arm['home_joints_rad']
    expected={'HOME','PICK_HOVER','PICK_LOW','PICK_CONTACT','PICK_CLEAR','Q_HOVER','Q_LOW','Q_RETRACT','Q_SAFE'}
    if cycle:
        if not m.get('continuous_same_body_cycle_requested'):raise ValueError('Explicit cycle-scene manifest required')
        expected |= set(m['unload_plan']['motion_durations_s'])
    checks={'source_snapshots_match':all(hashlib.sha256((folder/'source'/n).read_bytes()).hexdigest()==v for n,v in m['source_sha256'].items()),
            'actual_motor_phase_set':{e['name'] for e in events}==expected,
            'cartesian_approach_replaces_blocked_joint_sweep':all(e.get('path_type')=='Cartesian_continuation' for e in events if e['name']=='PICK_HOVER'),
            'empty_frames_explicitly_collisionless':bool(h['excluded_non_geometry_frames']) and all(x['reason']=='empty_geometry_frame' and x['collision_shapes']==[] for x in h['excluded_non_geometry_frames'].values()),
            'all_actual_geometry_bounds_valid':all(all(math.isfinite(a) and math.isfinite(b) and a<=b for a,b in zip(x['min'],x['max'])) for x in h['robot_link_local_bounds'].values()),
            'bounds_use_actual_collision_shapes':bool(h.get('collision_bounds_sources')) and set(h['collision_bounds_sources'])==set(h['robot_link_local_bounds']),
            'canonical_full_physics_horizon':True,'no_unintended_fixture_contact':True,'actual_joint_targets_reached':True,'actual_grasp_FK':True,
            'unloaded_source_scope_only':r['unloaded_robot_path_preflight'] is True and r['Q502_inspection_performed'] is False and r['actual_robot_handling_observed'] is False,
            'actual_final_workspace_clear':False,'producer_endpoint_agrees':r['component_expectation_met'] is True and r['handling']['state']=='SWEEP_DONE'}
    last={};frame=0;max_fk=[0.,0.];maximum_contact=0.;final=None
    motion_readback=RobotMotionReadback(folder)
    with gzip.open(folder/'handling_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);frame+=1;raw=row['robot'];token=raw['motion_token'];last[token]=raw
            motion_readback.step(frame,raw)
            checks['canonical_full_physics_horizon'] &= row['frame']==frame and abs(row['sim_s']-frame*m['plan']['physics_dt_s'])<1e-7
            if frame>=c['frame']:
                predicted=root@forward(records,arm['flange_link'],dict(zip(spec['joints'],raw['joints'])))@correction@mount
                err=difference(predicted,pose(raw['tool']['carrier']));max_fk=[max(a,b) for a,b in zip(max_fk,err)]
    for token,goal in goals.items():
        checks['actual_joint_targets_reached'] &= token in last and max(abs(a-b) for a,b in zip(last[token]['joints'],goal))<arm['joint_tolerance_rad']
    with gzip.open(folder/'q502_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        qframe=0
        for line in stream:
            row=json.loads(line);qframe+=1;raw=row['raw'];final=raw
            n=np.array(raw['robot_fixture_normal_forces_N']);f=np.array(raw['robot_fixture_friction_forces_N'])
            maximum_contact=max(maximum_contact,float(np.max(np.linalg.norm(n+f,axis=2))))
            checks['canonical_full_physics_horizon'] &= row['frame']==qframe
    checks['canonical_full_physics_horizon'] &= frame==qframe==round(r['final_sim_s']/m['plan']['physics_dt_s'])
    checks['actual_grasp_FK'] &= max_fk[0]<=arm['fk_position_tolerance_m'] and max_fk[1]<=arm['fk_rotation_tolerance_rad']
    motion_report=motion_readback.summary();checks['selected_motion_instrument_and_dwell_reconstructed']=motion_report['passed']
    checks['no_unintended_fixture_contact'] &= maximum_contact<=plan['maximum_unintended_robot_fixture_contact_N'] and abs(maximum_contact-r['maximum_robot_fixture_contact_N'])<1e-7
    center=np.array(plan['robot_work_volume_center_m']);size=np.array(plan['robot_work_volume_size_m'])
    checks['actual_final_workspace_clear']=bool(final and final['robot_clear'] and all(not (np.all(np.array(b['max_m'])>center-size/2) and np.all(np.array(b['min_m'])<center+size/2)) for b in final['robot_bounds'].values()))
    if cycle:
        checks['actual_both_loading_lanes_swept']={'A','B'}<=set(e.get('lane') for e in events if e['name']=='PICK_HOVER')
        checks['actual_both_receiving_routes_swept']={'GOOD','REJECT'}<=set(e.get('route') for e in events if e['name']=='U_OUT_LOW')
        checks['all_outbound_surfaces_in_contact_admission']=set(h.get('outbound_all_geometry_contact_filters',[]))<=set(h['robot_fixture_contact_filters']) and bool(h.get('outbound_all_geometry_contact_filters'))
        if p.get('unloaded_sweep_order')=='interleaved_normal_cycles_then_reject':
            order=[(e['name'],e.get('lane'),e.get('route')) for e in events if e['name'] in ('PICK_HOVER','U_OUT_LOW')]
            checks['representative_A_good_B_good_then_reject_order']=order==[('PICK_HOVER','A','GOOD'),('U_OUT_LOW','A','GOOD'),('PICK_HOVER','B','GOOD'),('U_OUT_LOW','B','GOOD'),('U_OUT_LOW','B','REJECT')]
    checks={k:bool(v) for k,v in checks.items()}
    return {'passed':all(checks.values()),'scope':'unloaded_actual_Q502_outbound_cycle_path_only' if cycle else 'unloaded_actual_Q502_station_path_only','checks':checks,'maximum_robot_fixture_contact_N':maximum_contact,
            'maximum_actual_grasp_FK_error_m_rad':max_fk,'final_sim_s':r['final_sim_s'],'source_sha256':m['source_sha256'],
            'motion_instrument_readback':motion_report,
            'whole_testbed_qualified':False,'payload_transfer_qualified':False,'retention_proof_qualified':False,
            'auditor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--cycle',action='store_true');a=p.parse_args()
    try:r=audit(a.folder,cycle=a.cycle)
    except Exception as e:r={'passed':False,'error':repr(e),'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8');print(json.dumps({k:v for k,v in r.items() if k!='source_sha256'},indent=2));raise SystemExit(0 if r['passed'] else 1)


if __name__=='__main__':main()

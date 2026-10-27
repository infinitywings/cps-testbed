"""Independent saved-byte audit of original-body robot loading, no simulator."""
import argparse
import gzip
import json
import math
from pathlib import Path
import numpy as np
from setup.audit_native_packaging import audit as packaging_audit
from setup.audit_arm_mount import pose,turn,urdf_records,forward,difference
from setup.audit_capping import load,local,world,seated


def audit(folder,*,inspection=False):
    core=packaging_audit(folder,robot_loading=True);m=load(folder/'manifest.json');r=load(folder/'result.json');p=m['robot_transfer_plan'];dt=m['plan']['physics_dt_s'];uid=p['target_body_id']
    arm=load(folder/'source'/p['arm_profile']);grip=load(folder/'source'/p['gripper_plan']);spec=load(folder/'source'/arm['robot_spec'])
    calibration=load(folder/'robot_frame_calibration.json');records=urdf_records((folder/'robot.urdf').read_text());mount=np.eye(4)
    mount[:3,:3]=turn([0,1,0],grip['robot_mount_candidate']['grasp_rotation_about_flange_Y_rad']);mount[:3,3]=grip['robot_mount_candidate']['flange_local_translation_m']
    raw_calib_base=pose(calibration['base']);raw_calib_flange=pose(calibration['flange']);qc=dict(zip(spec['joints'],calibration['joints']))
    root=raw_calib_base@np.linalg.inv(forward(records,arm['base_link'],{}));correction=np.linalg.inv(forward(records,arm['flange_link'],qc))@np.linalg.inv(root)@raw_calib_flange
    if inspection and not m.get('q502_proof_plan'):raise ValueError('Explicit Q502 profile required for extended inspection scope')
    checks=dict(core['checks']);checks.update(per_physics_clock_and_body_census=True,independent_arm_grasp_FK=True,
        actual_flange_tool_mount=True,real_jaw_load_instrument=True,body_jaw_action_reaction=True,actual_jaw_force_command=True,
        continuous_original_body_motion=True,no_unrequested_robot_item=True,reported_receiver_and_physical_custody_both_complete=r['handling']['state']==('WAIT_PROOF' if inspection else 'HOLD_Q') and r['physical_items'][uid]['owner']=='Q502',
        no_inspection_export_or_ROS2_overclaim=r['Q502_inspection_performed'] is inspection and r['actual_ROS2_control'] is False and m['production_or_robot_export_performed'] is False and m['prescribed_payload_force_boundaries']==[])
    if inspection:
        checks['no_export_or_ROS2_overclaim']=checks.pop('no_inspection_export_or_ROS2_overclaim')
        checks['explicit_separate_Q502_proof_audit_required']=m.get('q502_proof_plan') is not None
    checks['frame_calibration_recomputed']=np.max(np.abs(root-np.array(calibration['world_root'])))<1e-8 and np.max(np.abs(correction-np.array(calibration['correction'])))<1e-8
    txs=load(folder/'physical_transfers.json');selected={tid:tx for tid,tx in txs.items() if tx['item_id']==uid and (tx['sender']=='ROBOT' or tx['receiver']=='ROBOT')}
    expected={'physical_robot_pick_'+uid:(f'PICK_{uid[0]}','ROBOT'),'physical_robot_place_'+uid:('ROBOT','Q502')}
    checks['two_real_original_body_handoffs']=set(selected)==set(expected) and all((selected[t]['sender'],selected[t]['receiver'])==route and selected[t]['received_tick'] is not None for t,route in expected.items())
    witness_ticks={}
    for tid,tx in selected.items():
        for kind,key in [('departure','departed_tick'),('arrival','received_tick')]:
            if tx[key] is not None:witness_ticks.setdefault(tx[key],[]).append((tid,kind,tx))
    max_fk=[0.,0.];max_mount=[0.,0.];max_load_error=0.;max_float64_load_difference=0.;max_reaction_error=0.;max_motion_error=0.;maximum_lift=0.;last_body=None;frame=0;previous_mode='OPEN';checked={};trace_masses={};control_reservation_rows=0
    first_robot_tick=None;final_q_tick=None;ids=list(m['initial_locations']);index=ids.index(uid)
    with gzip.open(folder/'handling_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);frame+=1;tick=round(row['sim_s']*600);raw=row['robot'];tool=raw['tool'];control=row['control']
            checks['per_physics_clock_and_body_census'] &= row['frame']==frame and abs(row['sim_s']-frame*dt)<1e-7 and row['body_ids']==ids
            for tracked,item in row['physical_owners'].items():
                owner=item['owner']
                if owner in ('ROBOT','Q502') or owner.startswith('transit:physical_robot_'):checks['no_unrequested_robot_item'] &= tracked==uid
            if frame>=calibration['frame']:
                q=dict(zip(spec['joints'],raw['joints']));pred=root@forward(records,arm['flange_link'],q)@correction@mount;G=pose(tool['carrier']);F=pose(raw['flange'])
                max_fk=[max(a,b) for a,b in zip(max_fk,difference(pred,G))];max_mount=[max(a,b) for a,b in zip(max_mount,difference(G,F@mount))]
            force=grip['jaw_open_force_limit_N'] if previous_mode=='OPEN' else (p['q502_soft_closing_force_N'] if previous_mode=='SOFT' else grip['jaw_force_limit_N'])
            checks['actual_jaw_force_command'] &= all(abs(v-force)<1e-6 for v in tool['jaw_force_limits_N'])
            if row['command'] is not None and not row['command']['fault']:previous_mode=row['command']['grip_mode']
            # The native instrument adds/reduces float32 tensor forces and
            # divides by float32 gravity (NumPy weak scalar promotion). Rebuild
            # that declared arithmetic; keep the float64 difference visible.
            n=np.array(raw['jaw_normal_forces_N'],dtype=np.float32);t=np.array(raw['jaw_friction_forces_N'],dtype=np.float32)
            sensed=float(np.float32(-np.sum((n+t)[:,:,2],dtype=np.float32))/np.float32(p['gravity_m_s2']))
            mathematical=-sum(f[2] for group in ('jaw_normal_forces_N','jaw_friction_forces_N') for jaw in raw[group] for f in jaw)/p['gravity_m_s2']
            max_float64_load_difference=max(max_float64_load_difference,abs(mathematical-raw['grip_load_kg']))
            max_load_error=max(max_load_error,abs(sensed-raw['grip_load_kg']))
            for book in ('grip_reservations','q502_reservations'):
                for res in control[book]['records']:
                    if res['departed_tick'] is not None and tick>res['ready_until_tick'] and res['claimed_received_tick'] is None:
                        control_reservation_rows+=1
                        if res['state'] not in ('IN_TRANSIT','FAULT_HELD'):checks['receiver_reservation_survives_started_TTL']=False
            if uid not in row['bodies']:continue
            b=row['bodies'][uid];trace_masses[tick]=row['body_masses_kg'][uid];weight=trace_masses[tick]*p['gravity_m_s2'];body={'p':b['position_world_m'],'q':b['orientation_wxyz']}
            floor=p['pickup_centers_m'][uid[0]][2]-m['body_size_m'][2]/2;lift=b['aabb_min_world_m'][2]-floor;maximum_lift=max(maximum_lift,lift)
            if last_body is not None:
                if row['frame']!=last_body['frame']+1:checks['continuous_original_body_motion']=False
                delta=[b['position_world_m'][k]-last_body['body']['position_world_m'][k] for k in range(3)];max_motion_error=max(max_motion_error,math.dist(delta,[v*dt for v in b['velocity'][:3]]))
            last_body={'frame':row['frame'],'body':b}
            for j,name in enumerate(('ROBOT_JAW_MINUS','ROBOT_JAW_PLUS')):
                expected_body=[-v for v in raw['jaw_normal_forces_N'][j][index]];actual=b['handling_contact_forces_N'].get(name,[0,0,0])
                max_reaction_error=max(max_reaction_error,*[abs(a-c) for a,c in zip(actual,expected_body)])
            for tid,kind,tx in witness_ticks.get(tick,[]):
                w=tx[kind+'_witness'];checks['per_physics_witness_pose_matches']=checks.get('per_physics_witness_pose_matches',True) and w['body_path']==b['body_path']=='/World/Bodies/'+uid and math.dist(w['position_world_m'],b['position_world_m'])<1e-8
                foot=sum(b['handling_contact_forces_N'].get(name,[0,0,0])[2] for name in ('ROBOT_JAW_MINUS','ROBOT_JAW_PLUS'))
                grip_z=foot+sum(b['friction_forces_N'].get(name,[0,0,0])[2] for name in ('ROBOT_JAW_MINUS','ROBOT_JAW_PLUS'))
                source=sum(v[2] for v in b['support_forces_N'].values());Q=b['handling_contact_forces_N'].get('Q502',[0,0,0])[2]+b['friction_forces_N'].get('Q502',[0,0,0])[2]
                key=tid+':'+kind;ok=True
                if tx['receiver']=='ROBOT':
                    ok=foot>=p['physical_ledge_min_weight_fraction']*weight and abs(source)<p['physical_source_support_max_weight_fraction']*weight and lift>.005
                    if kind=='arrival':
                        first_robot_tick=tick;rel=local(body['p'],tool['carrier']);errors=[]
                        for j,sign in enumerate((-1,1)):
                            pt=[0,-sign*(grip['jaw_stem_size_m'][1]/2+grip['ledge_size_m'][1]/2),grip['ledge_center_z_m']+grip['ledge_size_m'][2]/2]
                            pt=local(world(pt,tool['jaws'][j]),body);errors.append(abs(pt[2]+m['body_size_m'][2]/2))
                        ok &= lift>=p['minimum_observed_robot_lift_m'] and abs(rel[0])<.025 and abs(rel[1])<.008 and abs(rel[2]+.005)<.004 and max(errors)<.002
                else:
                    center=p['q502_body_center_m'];volume=p['q502_acceptance_volume_m'];inside=all(b['aabb_min_world_m'][k]>=center[k]-volume[k]/2 and b['aabb_max_world_m'][k]<=center[k]+volume[k]/2 for k in range(3))
                    ok=inside and Q>=p['q502_support_min_weight_fraction']*weight and abs(grip_z)<p['q502_unloaded_grip_max_weight_fraction']*weight and raw['jaws_open'] and math.sqrt(sum(v*v for v in b['velocity'][:3]))<p['stationary_speed_m_s']
                    if kind=='arrival':final_q_tick=tick
                checked[key]=bool(ok)
    checks['receiver_reservation_survives_started_TTL']=checks.get('receiver_reservation_survives_started_TTL',True) and control_reservation_rows>0
    checks['all_four_geometric_support_witnesses']=len(checked)==4 and all(checked.values())
    checks['independent_arm_grasp_FK']=max_fk[0]<arm['fk_position_tolerance_m'] and max_fk[1]<arm['fk_rotation_tolerance_rad']
    checks['actual_flange_tool_mount']=max_mount[0]<arm['mount_position_tolerance_m'] and max_mount[1]<arm['mount_rotation_tolerance_rad']
    checks['real_jaw_load_instrument']=max_load_error<1e-9;checks['body_jaw_action_reaction']=max_reaction_error<.001
    checks['continuous_original_body_motion'] &= max_motion_error<.002 and r['maximum_mass_mirror_pose_change_m']<1e-6
    checks['full_physics_horizon']=frame==round(r['final_sim_s']/dt)
    checks['minimum_actual_robot_lift']=maximum_lift>=p['minimum_observed_robot_lift_m']
    selected_lid=r['capper_claims'][uid[0]][uid]['lid_id'];record=r['physical_retainers'][uid[0]][selected_lid]
    checks['same_original_lid_retained']=record['body_id']==uid and not record['broken'] and r['original_assembly_seated_and_retained'] is True
    # Join separate primary lid and body pose streams at the actual final
    # receiving witness. The simulator's geometric success flag is not enough.
    final_lid=None
    with gzip.open(folder/'capper_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            v=json.loads(line)
            if v['lane']==uid[0] and final_q_tick is not None and round(v['sim_s']*600)==final_q_tick:final_lid=v['lid_states'][selected_lid];break
    final_body=selected.get('physical_robot_place_'+uid,{}).get('arrival_witness')
    checks['original_lid_seated_at_actual_receiver']=bool(final_lid and final_body and seated({'p':final_body['position_world_m'],'q':final_body['orientation_wxyz']},final_lid,m['package'],m['capper_plan']))
    checks={k:bool(v) for k,v in checks.items()}
    return {'passed':all(checks.values()),'checks':checks,'packaging':core,'witness_checks':checked,'maximum_body_motion_residual_m':max_motion_error,
        'maximum_robot_lift_m':maximum_lift,'maximum_FK_error_m_rad':max_fk,'maximum_mount_error_m_rad':max_mount,
        'jaw_sensor_error_kg':max_load_error,'float64_vs_native_instrument_difference_kg':max_float64_load_difference,'action_reaction_error_N':max_reaction_error,'inflight_after_TTL_rows':control_reservation_rows,
        'robot_receipt_s':first_robot_tick/600 if first_robot_tick else None,'q502_receipt_s':final_q_tick/600 if final_q_tick else None,
        'source_sha256':m['source_sha256'],'scope':m['scope'],'whole_testbed_qualified':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--inspection',action='store_true',help='Explicit post-loading Q502 scope; retention proof must be audited separately');a=p.parse_args()
    try:r=audit(a.folder,inspection=a.inspection)
    except Exception as exc:r={'passed':False,'error':repr(exc),'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False));print(json.dumps(r,indent=2));raise SystemExit(0 if r['passed'] else 1)


if __name__=='__main__':main()

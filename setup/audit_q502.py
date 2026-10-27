"""Offline Q502 raw-force/geometry audit; never imports a simulator/controller."""
import argparse
import gzip
import hashlib
import itertools
import json
import math
import struct
from pathlib import Path
from setup.audit_capping import local, world
from setup.audit_robot_loading import audit as loading_audit


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def audit(folder):
    folder = Path(folder)
    m, result = read(folder/'manifest.json'), read(folder/'result.json')
    plan = m['q502_proof_plan']
    p = m['package']
    hardware = read(folder/'q502_hardware.json')
    events = read(folder/'q502_controller_events.json')
    verdicts = [e for e in events if e.get('event') == 'proof_verdict']
    uid = m['robot_transfer_plan']['target_body_id']
    lid = result['capper_claims'][uid[0]][uid]['lid_id']
    assertions = {
        'fresh_original_body_prefix': result['body_count'] == 18 and result['contents']['items'][uid][0] > .98,
        'no_payload_actuator_target': hardware['payload_constraints'] == 0 and hardware['payload_force_targets'] == [],
        'declared_single_verdict': len(verdicts) == 1,
        'source_snapshots_match': all(hashlib.sha256((folder/'source'/name).read_bytes()).hexdigest() == expected for name,expected in m['source_sha256'].items()),
        'no_body_fall_or_overlap': not result['falls'] and not result['overlaps'],
        'canonical_full_physics_stream': True,
        'contact_action_reaction': True,
        'actual_internal_effort_reaction': True,
        'public_force_reconstructed': True,
        'conservative_robot_clear_reconstructed': True,
        'active_fixture_robot_interlock': True,
        'continuous_physics_force_hold': True,
        'actual_relative_displacement': True,
        'actual_supported_body_during_hold': True,
        'actual_under_skirt_contact': True,
    }
    verdict = verdicts[0] if len(verdicts) == 1 else {}
    tick_end = verdict.get('tick', -1)
    start = result['q502_proof'].get('qualified_since_tick')
    baseline = None
    baseline_tick = next((e['tick'] for e in events if e.get('from') == 'CLAMP' and e.get('to') == 'DOCK'), None)
    count = frame_count = 0
    max_force_error = max_reaction = max_gap = max_shift = max_motion = 0.
    force_min, force_max = math.inf, -math.inf
    dt = m['plan']['physics_dt_s']
    fine_frames = 0;previous_encoder=None;maximum_encoder_velocity_error=0.
    if plan.get('fine_velocity_sensor'):assertions['encoder_velocity_reconstructed']=True
    with gzip.open(folder/'q502_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            frame_count += 1
            raw = row['raw']
            encoder=raw['encoders_m']['FineZ'];ev=(encoder-previous_encoder)/dt if previous_encoder is not None else 0.;previous_encoder=encoder
            if plan.get('fine_velocity_sensor'):
                maximum_encoder_velocity_error=max(maximum_encoder_velocity_error,abs(ev-raw['fine_encoder_velocity_m_s']))
            tick = row['tick']
            assertions['canonical_full_physics_stream'] &= row['frame'] == frame_count and abs(row['sim_s']-frame_count*dt) < 1e-7 and tick == round(frame_count*dt*600)
            body_row = row['body']
            body = {'p': body_row['position_world_m'], 'q': body_row['orientation_wxyz']}
            ls = raw['lid_states'][lid]
            if tick == baseline_tick:
                baseline = (list(body['p']),local(ls['p'],body)[2])
            n, f = raw['hook_normal_forces_N'], raw['hook_friction_forces_N']
            ln, lf = raw['lid_normal_forces_N'], raw['lid_friction_forces_N']
            # Tensor addition is float32 before the explicit float64 reduction.
            # Preserve that source arithmetic instead of changing a tolerance.
            f32=lambda x:struct.unpack('f',struct.pack('f',x))[0]
            sensed = -sum(f32(n[i][j][2]+f[i][j][2]) for i in range(2) for j in range(len(raw['lid_states'])))
            max_force_error = max(max_force_error,abs(sensed-raw['lid_pull_N']))
            for i in range(2):
                for j in range(len(raw['lid_states'])):
                    for k in range(3):
                        max_reaction = max(max_reaction,abs(n[i][j][k]+ln[j][i][k]),abs(f[i][j][k]+lf[j][i][k]))
            effort = raw['fine_actuator_head_force_N']
            assertions['actual_internal_effort_reaction'] &= abs(effort+raw['fine_actuator_carrier_force_N']) < 1e-9
            fine_frames += effort != 0.
            clear = True
            c = plan['robot_work_volume_center_m']
            sz = plan['robot_work_volume_size_m']
            for path,b in raw['robot_bounds'].items():
                r = hardware['robot_link_local_bounds'][path]
                corners = [world(corner,b['pose']) for corner in itertools.product(*zip(r['min'],r['max']))]
                lo = [min(v[k] for v in corners) for k in range(3)]
                hi = [max(v[k] for v in corners) for k in range(3)]
                overlap = all(hi[k] > c[k]-sz[k]/2 and lo[k] < c[k]+sz[k]/2 for k in range(3))
                clear &= not overlap
                assertions['conservative_robot_clear_reconstructed'] &= overlap == b['intersects_work_volume'] and math.dist(lo,b['min_m']) < 1e-7 and math.dist(hi,b['max_m']) < 1e-7
            assertions['conservative_robot_clear_reconstructed'] &= clear == raw['robot_clear']
            if row['control']['state'] not in ('IDLE','FAULT_HELD','READY_UNLOAD'):
                assertions['active_fixture_robot_interlock'] &= clear
            if start is None or not start <= tick <= tick_end or verdict.get('verdict') != 'PASS':
                continue
            count += 1
            force_min,force_max = min(force_min,sensed),max(force_max,sensed)
            assertions['continuous_physics_force_hold'] &= abs(sensed-plan['proof_force_N']) <= plan['proof_force_tolerance_N']
            if plan.get('fine_velocity_sensor'):assertions['encoder_velocity_reconstructed'] &= abs(ev)<=.001
            if baseline is None:
                assertions['actual_relative_displacement'] = False
                continue
            relative = abs(local(ls['p'],body)[2]-baseline[1])
            gap = max(abs(local(world([a*p['body_size_m'][0]/2,b*p['body_size_m'][1]/2,p['body_size_m'][2]/2],body),ls)[2]-(p['lid_size_m'][2]/2-p['lid_membrane_m'])) for a in (-1,1) for b in (-1,1))
            shift = math.dist(body['p'],baseline[0])
            max_gap,max_motion,max_shift = max(max_gap,gap),max(max_motion,relative),max(max_shift,shift)
            assertions['actual_relative_displacement'] &= relative <= plan['maximum_relative_displacement_m'] and gap <= plan['maximum_relative_displacement_m']
            deck = sum(body_row[group].get('Q502',[0,0,0])[2] for group in ('handling_contact_forces_N','friction_forces_N'))/plan['gravity_m_s2']
            assertions['actual_supported_body_during_hold'] &= deck >= plan['minimum_deck_weight_fraction']*result['handling']['reported_gross_kg'] and shift <= plan['maximum_body_displacement_m']
            for sign,suffix in [(-1,'Minus'),(1,'Plus')]:
                hs = raw['axis_states']['Hook'+suffix]
                inward = -sign*(plan['hook_stem_size_m'][1]+plan['hook_foot_size_m'][1])/2
                pt = local(world([0,inward,plan['hook_foot_center_z_m']+plan['hook_foot_size_m'][2]/2],hs),ls)
                assertions['actual_under_skirt_contact'] &= (p['lid_size_m'][1]/2-p['lid_skirt_width_m']-.0003 <= abs(pt[1]) <= p['lid_size_m'][1]/2+.0003 and abs(pt[2]+p['lid_size_m'][2]/2) <= .0005)
    assertions['public_force_reconstructed'] = max_force_error < 1e-7
    assertions['contact_action_reaction'] = max_reaction < .001
    assertions['canonical_full_physics_stream'] &= frame_count == round(result['final_sim_s']/dt)
    assertions['actual_internal_effort_reaction'] &= fine_frames > 0
    if plan.get('fine_velocity_sensor'):assertions['encoder_velocity_reconstructed'] &= maximum_encoder_velocity_error<1e-9
    if m['case'] == 'nominal':
        prefix = loading_audit(folder,inspection=True)
        assertions['original_loading_independent_audit'] = prefix['passed']
        assertions['normal_proof_and_cleanup'] = verdict.get('verdict') == 'PASS' and result['q502_proof']['state'] == 'READY_UNLOAD'
        assertions['one_second_native_hold'] = start is not None and tick_end-start >= round(plan['proof_hold_s']*600) and count == round((tick_end-start)/600/dt)+1
    else:
        prefix = None
        # A weakened-closure trial is retained but requires its own complete
        # carry/rupture/recovery audit; never reuse nominal PASS assertions.
        assertions['weak_case_full_audit_implemented'] = False
    assertions = {k:bool(v) for k,v in assertions.items()}
    return {'passed':all(assertions.values()),'checks':assertions,'loading_audit':prefix,
            'physics_hold_samples':count,'force_range_N':[force_min,force_max] if count else None,
            'maximum_force_reconstruction_error_N':max_force_error,'maximum_contact_reaction_error_N':max_reaction,
            'maximum_rim_gap_m':max_gap,'maximum_relative_lid_motion_m':max_motion,'maximum_body_displacement_m':max_shift,
            'maximum_encoder_velocity_reconstruction_error_m_s':maximum_encoder_velocity_error,
            'actual_fine_effort_frames':fine_frames,'whole_testbed_qualified':False,
            'scope':'Actual same-body loading and contact-driven Q502 reference retention proof. No export/full-plant qualification.',
            'auditor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('folder',type=Path);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    try:r=audit(a.folder)
    except Exception as exc:r={'passed':False,'error':repr(exc),'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(r,indent=2,allow_nan=False));raise SystemExit(0 if r['passed'] else 1)


if __name__=='__main__':main()

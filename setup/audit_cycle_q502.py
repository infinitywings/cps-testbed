"""Independent per-original-body Q502 proof reconstruction for repeated jobs.

Reads primary physics bytes and each retained controller history. It neither
imports the proof controller nor rewrites a cycle into a single-body episode.
"""
import gzip
import itertools
import json
import math
import struct
import numpy as np
from pathlib import Path
from setup.audit_capping import load, local, world


def audit(folder, original_ids):
    folder=Path(folder);m=load(folder/'manifest.json');r=load(folder/'result.json')
    plan=m['q502_proof_plan'];package=m['package'];hardware=load(folder/'q502_hardware.json')
    history_path=folder/'inspection_history.json'
    if m.get('continuous_same_body_cycle_requested') and not history_path.exists():raise ValueError('Cycle inspection histories missing')
    histories=load(history_path) if history_path.exists() else {}
    current=load(folder/'q502_control_checkpoint.json');events=load(folder/'q502_controller_events.json')
    if current['item_id']:
        if current['item_id'] in histories:raise ValueError('Inspection job duplicated across retained histories')
        histories[current['item_id']]={'summary':current,'events':events}
    checks={'exact_original_body_job_set':set(histories)==set(original_ids),
            'no_payload_actuator':hardware['payload_constraints']==0 and hardware['payload_force_targets']==[],
            'canonical_complete_physics':True,'all_lid_contact_action_reaction':True,
            'actual_internal_effort_reaction':True,'public_force_reconstructed':True,
            'encoder_velocity_reconstructed':True,'robot_clearance_reconstructed':True,
            'active_fixture_robot_interlock':True,'all_jobs_have_independent_proof':True,
            'no_unintended_robot_fixture_contact':True}
    jobs={};frame=0;last_encoder=None;force_error=reaction_error=encoder_error=0.;effort_frames=0;maximum_contact=0.
    for uid,h in histories.items():
        summary=h['summary'];verdicts=[e for e in h['events'] if e.get('event')=='proof_verdict']
        baseline_ticks=[e['tick'] for e in h['events'] if e.get('from')=='CLAMP' and e.get('to')=='DOCK']
        lid=r['capper_claims'][uid[0]][uid]['lid_id']
        jobs[uid]={'lid_id':lid,'baseline_tick':baseline_ticks[0] if len(baseline_ticks)==1 else None,
                   'start_tick':summary.get('qualified_since_tick'),
                   'end_tick':verdicts[0]['tick'] if len(verdicts)==1 else None,
                   'baseline':None,'samples':0,'first_tick':None,'last_tick':None,
                   'force_min_N':math.inf,'force_max_N':-math.inf,'maximum_relative_lid_motion_m':0.,
                   'maximum_rim_gap_m':0.,'maximum_body_shift_m':0.,
                   'checks':{'single_normal_verdict_and_cleanup':len(verdicts)==1 and verdicts[0]['verdict']=='PASS'
                       and summary['verdict']=='PASS' and summary['state']=='READY_UNLOAD'
                       and summary['item_id']==uid and summary['lid_id']==lid,
                       'force_hold':True,'stable_supported_original_body':True,'under_skirt_geometry':True,
                       'continuous_hold':True,'relative_lid_motion':True,'primary_body_identity':True}}
    dt=m['plan']['physics_dt_s'];f32=lambda x:struct.unpack('f',struct.pack('f',x))[0]
    with gzip.open(folder/'q502_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);frame+=1;tick=row['tick'];raw=row['raw'];uid=row['control']['item_id']
            contact=np.array(raw['robot_fixture_normal_forces_N'])+np.array(raw['robot_fixture_friction_forces_N'])
            maximum_contact=max(maximum_contact,float(np.max(np.linalg.norm(contact,axis=2))))
            checks['canonical_complete_physics'] &= row['frame']==frame and tick==round(frame*dt*600) and abs(row['sim_s']-frame*dt)<1e-7
            encoder=raw['encoders_m']['FineZ'];velocity=(encoder-last_encoder)/dt if last_encoder is not None else 0.;last_encoder=encoder
            encoder_error=max(encoder_error,abs(velocity-raw['fine_encoder_velocity_m_s']))
            n,f=raw['hook_normal_forces_N'],raw['hook_friction_forces_N'];ln,lf=raw['lid_normal_forces_N'],raw['lid_friction_forces_N']
            sensed=-sum(f32(n[i][j][2]+f[i][j][2]) for i in range(2) for j in range(len(raw['lid_states'])))
            force_error=max(force_error,abs(sensed-raw['lid_pull_N']))
            for i in range(2):
                for j in range(len(raw['lid_states'])):
                    for k in range(3):reaction_error=max(reaction_error,abs(n[i][j][k]+ln[j][i][k]),abs(f[i][j][k]+lf[j][i][k]))
            effort=raw['fine_actuator_head_force_N'];effort_frames+=effort!=0.
            checks['actual_internal_effort_reaction'] &= abs(effort+raw['fine_actuator_carrier_force_N'])<1e-9
            clear=True;c=plan['robot_work_volume_center_m'];size=plan['robot_work_volume_size_m']
            for path,b in raw['robot_bounds'].items():
                bounds=hardware['robot_link_local_bounds'][path]
                corners=[world(v,b['pose']) for v in itertools.product(*zip(bounds['min'],bounds['max']))]
                lo=[min(v[k] for v in corners) for k in range(3)];hi=[max(v[k] for v in corners) for k in range(3)]
                overlap=all(hi[k]>c[k]-size[k]/2 and lo[k]<c[k]+size[k]/2 for k in range(3));clear &= not overlap
                checks['robot_clearance_reconstructed'] &= overlap==b['intersects_work_volume'] and math.dist(lo,b['min_m'])<1e-7 and math.dist(hi,b['max_m'])<1e-7
            checks['robot_clearance_reconstructed'] &= clear==raw['robot_clear']
            if row['control']['state'] not in ('IDLE','FAULT_HELD','READY_UNLOAD'):checks['active_fixture_robot_interlock'] &= clear
            if uid not in jobs:continue
            job=jobs[uid];body_row=row['body'];body={'p':body_row['position_world_m'],'q':body_row['orientation_wxyz']};lid=raw['lid_states'][job['lid_id']]
            if tick==job['baseline_tick']:job['baseline']=(list(body['p']),local(lid['p'],body)[2])
            start,end=job['start_tick'],job['end_tick']
            if start is None or end is None or not start<=tick<=end:continue
            jc=job['checks'];jc['primary_body_identity'] &= body_row['body_path']=='/World/Bodies/'+uid
            jc['continuous_hold'] &= job['last_tick'] is None or tick-job['last_tick']==round(dt*600)
            if job['first_tick'] is None:job['first_tick']=tick
            job['last_tick']=tick;job['samples']+=1;job['force_min_N']=min(job['force_min_N'],sensed);job['force_max_N']=max(job['force_max_N'],sensed)
            jc['force_hold'] &= abs(sensed-plan['proof_force_N'])<=plan['proof_force_tolerance_N'] and abs(velocity)<=.001
            if job['baseline'] is None:jc['relative_lid_motion']=False;continue
            relative=abs(local(lid['p'],body)[2]-job['baseline'][1]);shift=math.dist(body['p'],job['baseline'][0])
            gap=max(abs(local(world([a*package['body_size_m'][0]/2,b*package['body_size_m'][1]/2,package['body_size_m'][2]/2],body),lid)[2]-(package['lid_size_m'][2]/2-package['lid_membrane_m'])) for a in (-1,1) for b in (-1,1))
            job['maximum_relative_lid_motion_m']=max(job['maximum_relative_lid_motion_m'],relative);job['maximum_body_shift_m']=max(job['maximum_body_shift_m'],shift);job['maximum_rim_gap_m']=max(job['maximum_rim_gap_m'],gap)
            jc['relative_lid_motion'] &= relative<=plan['maximum_relative_displacement_m'] and gap<=plan['maximum_relative_displacement_m']
            deck=sum(body_row[group].get('Q502',[0,0,0])[2] for group in ('handling_contact_forces_N','friction_forces_N'))/plan['gravity_m_s2']
            gross=r['weigh_claims'][uid[0]][uid]['reported_gross_kg']
            jc['stable_supported_original_body'] &= deck>=plan['minimum_deck_weight_fraction']*gross and shift<=plan['maximum_body_displacement_m']
            for sign,suffix in ((-1,'Minus'),(1,'Plus')):
                hook=raw['axis_states']['Hook'+suffix];inward=-sign*(plan['hook_stem_size_m'][1]+plan['hook_foot_size_m'][1])/2
                point=local(world([0,inward,plan['hook_foot_center_z_m']+plan['hook_foot_size_m'][2]/2],hook),lid)
                jc['under_skirt_geometry'] &= package['lid_size_m'][1]/2-package['lid_skirt_width_m']-.0003<=abs(point[1])<=package['lid_size_m'][1]/2+.0003 and abs(point[2]+package['lid_size_m'][2]/2)<=.0005
    checks['canonical_complete_physics'] &= frame==round(r['final_sim_s']/dt)
    checks['all_lid_contact_action_reaction'] &= reaction_error<.001;checks['public_force_reconstructed'] &= force_error<1e-7
    checks['encoder_velocity_reconstructed'] &= encoder_error<1e-9;checks['actual_internal_effort_reaction'] &= effort_frames>0
    checks['no_unintended_robot_fixture_contact'] &= maximum_contact<=plan['maximum_unintended_robot_fixture_contact_N'] and abs(maximum_contact-r['maximum_robot_fixture_contact_N'])<1e-7
    for job in jobs.values():
        start,end=job['start_tick'],job['end_tick']
        job['checks']['continuous_hold'] &= start is not None and end is not None and end-start>=round(plan['proof_hold_s']*600) and job['first_tick']==start and job['last_tick']==end and job['samples']==round((end-start)/600/dt)+1
        job.pop('baseline');job['force_range_N']=[job.pop('force_min_N'),job.pop('force_max_N')] if job['samples'] else None
        if not job['samples']:job.pop('force_min_N',None);job.pop('force_max_N',None)
        job['checks']={k:bool(v) for k,v in job['checks'].items()};job['passed']=all(job['checks'].values());checks['all_jobs_have_independent_proof'] &= job['passed']
    checks={k:bool(v) for k,v in checks.items()}
    return {'passed':all(checks.values()),'checks':checks,'jobs':jobs,'physics_frames':frame,
            'maximum_force_reconstruction_error_N':force_error,'maximum_contact_reaction_error_N':reaction_error,
            'maximum_encoder_velocity_reconstruction_error_m_s':encoder_error,'actual_fine_effort_frames':effort_frames,
            'maximum_robot_fixture_contact_N':maximum_contact,
            'whole_testbed_qualified':False}

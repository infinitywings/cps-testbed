"""Independent external-reference proof/cleanup audit; never production credit."""
import argparse
import gzip
import hashlib
import itertools
import json
import math
import struct
from pathlib import Path
from setup.audit_capping import local,world


def audit(folder):
    folder=Path(folder);load=lambda name:json.loads((folder/name).read_text())
    m,r,h=load('manifest.json'),load('result.json'),load('q502_hardware.json');p=m['plan'];package=m['package']
    events=load('controller_events.json');verdicts=[x for x in events if x.get('event')=='proof_verdict']
    baseline_tick=next((x['tick'] for x in events if x.get('from')=='CLAMP' and x.get('to')=='DOCK'),None)
    start=r['control']['qualified_since_tick'];end=next((x['tick'] for x in verdicts if x['verdict']=='PASS'),None)
    checks={'explicit_reference_not_production':m['scope']=='EXTERNAL_SEALED_REFERENCE_COMPONENT_ONLY_NOT_PRODUCTION_OR_COUPLED_RESTART' and r['production_qualified'] is False,
            'saved_sources_match':all(hashlib.sha256((folder/'source'/name).read_bytes()).hexdigest()==value for name,value in m['source_sha256'].items()),
            'clock_and_full_horizon':True,'one_finite_reference_body_lid':True,'actual_internal_effort_pair':True,
            'raw_hook_lid_action_reaction':True,'force_reconstructed':True,'continuous_raw_force_hold':True,
            'relative_geometry_and_body_stability':True,'actual_deck_support':True,'physical_hook_under_skirt':True,
            'actual_joint_intact':not r['reference_joint_broken'],'measured_proof_passed':r['proof_passed'] is True,
            'required_cleanup_complete':not m.get('cleanup_required',False) or r['fixture_cleaned'] is True}
    dt=m['physics_dt_s'];count=frame=0;baseline=None;maximum_force_error=maximum_reaction=maximum_gap=maximum_shift=maximum_lid_motion=0.
    force_min=math.inf;force_max=-math.inf;all_force=[];previous_encoder=None;maximum_encoder_velocity_error=0.
    checks['encoder_velocity_reconstructed']=True
    f32=lambda x:struct.unpack('f',struct.pack('f',x))[0]
    with gzip.open(folder/'reference_physics.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);raw=row['raw'];frame+=1;tick=row['tick'];body=row['body'];lid=raw['lid_states'][m['lid_id']]
            encoder=raw['encoders_m']['FineZ'];ev=(encoder-previous_encoder)/dt if previous_encoder is not None else 0.;previous_encoder=encoder
            if p.get('fine_velocity_sensor'):
                maximum_encoder_velocity_error=max(maximum_encoder_velocity_error,abs(ev-raw['fine_encoder_velocity_m_s']))
            checks['clock_and_full_horizon'] &= row['frame']==frame and abs(row['sim_s']-frame*dt)<1e-7 and tick==round(frame*dt*600)
            checks['one_finite_reference_body_lid'] &= set(raw['lid_states'])=={m['lid_id']}
            n,f=raw['hook_normal_forces_N'],raw['hook_friction_forces_N'];ln,lf=raw['lid_normal_forces_N'],raw['lid_friction_forces_N']
            actual=-sum(f32(n[index][0][2]+f[index][0][2]) for index in range(2));maximum_force_error=max(maximum_force_error,abs(actual-raw['lid_pull_N']))
            for index in range(2):
                for k in range(3):maximum_reaction=max(maximum_reaction,abs(n[index][0][k]+ln[0][index][k]),abs(f[index][0][k]+lf[0][index][k]))
            checks['actual_internal_effort_pair'] &= abs(raw['fine_actuator_head_force_N']+raw['fine_actuator_carrier_force_N'])<1e-9
            checks['actual_joint_intact'] &= not row['broken_reference_joint']
            if tick==baseline_tick:baseline=(body['p'],local(lid['p'],body)[2])
            if raw['command'] and raw['command']['fine_mode']=='FORCE':all_force.append(actual)
            if start is None or end is None or not start<=tick<=end:continue
            count+=1;force_min=min(force_min,actual);force_max=max(force_max,actual)
            checks['continuous_raw_force_hold'] &= abs(actual-p['proof_force_N'])<=p['proof_force_tolerance_N']
            checks['encoder_velocity_reconstructed'] &= abs(ev)<=.001
            if baseline is None:checks['relative_geometry_and_body_stability']=False;continue
            motion=abs(local(lid['p'],body)[2]-baseline[1]);shift=math.dist(body['p'],baseline[0]);underside=package['lid_size_m'][2]/2-package['lid_membrane_m']
            gap=max(abs(local(world([a*package['body_size_m'][0]/2,b*package['body_size_m'][1]/2,package['body_size_m'][2]/2],body),lid)[2]-underside) for a in (-1,1) for b in (-1,1))
            maximum_lid_motion=max(maximum_lid_motion,motion);maximum_shift=max(maximum_shift,shift);maximum_gap=max(maximum_gap,gap)
            checks['relative_geometry_and_body_stability'] &= motion<=p['maximum_relative_displacement_m'] and gap<=p['maximum_relative_displacement_m'] and shift<=p['maximum_body_displacement_m']
            if 'body_contact_names' not in row:checks['actual_deck_support']=False
            else:
                index=row['body_contact_names'].index('Q502');support=sum(row[key][0][index][2] for key in ('body_normal_forces_N','body_friction_forces_N'))/p['gravity_m_s2']
                checks['actual_deck_support'] &= support>=p['minimum_deck_weight_fraction']*(m['body_mass_kg']+package['lid_tare_kg'])
            for sign,suffix in [(-1,'Minus'),(1,'Plus')]:
                inward=-sign*(p['hook_stem_size_m'][1]+p['hook_foot_size_m'][1])/2
                tip=local(world([0,inward,p['hook_foot_center_z_m']+p['hook_foot_size_m'][2]/2],raw['axis_states']['Hook'+suffix]),lid)
                checks['physical_hook_under_skirt'] &= package['lid_size_m'][1]/2-package['lid_skirt_width_m']-.0003<=abs(tip[1])<=package['lid_size_m'][1]/2+.0003 and abs(tip[2]+package['lid_size_m'][2]/2)<=.0005
    checks['clock_and_full_horizon'] &= frame==round(r['final_sim_s']/dt)
    checks['continuous_raw_force_hold'] &= start is not None and end is not None and end-start>=round(p['proof_hold_s']*600) and count==round((end-start)/600/dt)+1
    checks['raw_hook_lid_action_reaction']=maximum_reaction<.001;checks['force_reconstructed']=maximum_force_error<1e-7
    checks['encoder_velocity_reconstructed'] &= maximum_encoder_velocity_error<1e-9
    checks={key:bool(value) for key,value in checks.items()}
    return {'passed':all(checks.values()),'scope':m['scope'],'checks':checks,'raw_hold_samples':count,
            'force_range_N':[force_min,force_max] if count else None,'maximum_force_reconstruction_error_N':maximum_force_error,
            'maximum_action_reaction_error_N':maximum_reaction,'maximum_relative_lid_motion_m':maximum_lid_motion,
            'maximum_encoder_velocity_reconstruction_error_m_s':maximum_encoder_velocity_error,
            'maximum_rim_gap_m':maximum_gap,'maximum_body_shift_m':maximum_shift,
            'all_force_mode_range_N':[min(all_force),sum(all_force)/len(all_force),max(all_force)] if all_force else None,
            'whole_testbed_qualified':False,'production_qualified':False,'full_factory_proof_qualified':False,
            'auditor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    try:r=audit(a.folder)
    except Exception as e:r={'passed':False,'error':repr(e),'production_qualified':False,'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8');print(json.dumps(r,indent=2,allow_nan=False));raise SystemExit(0 if r['passed'] else 1)


if __name__=='__main__':main()

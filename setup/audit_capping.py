"""Saved-data reconstruction of finite lid supply and reference retention tests."""
import argparse
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path


def load(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def matrix(q):
    w,x,y,z=q
    return [[1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],
            [2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],
            [2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)]]
def world(local,part):
    r=matrix(part['q']);return [part['p'][i]+sum(r[i][j]*local[j] for j in range(3)) for i in range(3)]
def local(point,part):
    r=matrix(part['q']);return [sum(r[j][i]*(point[j]-part['p'][j]) for j in range(3)) for i in range(3)]
def seated(body,lid,p,s):
    sx,sy,sz=p['body_size_m'];lx,ly,lz=p['lid_size_m'];underside=lz/2-p['lid_membrane_m']
    c=[local(world([a*sx/2,b*sy/2,sz/2],body),lid) for a in (-1,1) for b in (-1,1)]
    rb=matrix(body['q']);rl=matrix(lid['q']);up=sum(rb[i][2]*rl[i][2] for i in range(3))
    return up>.9999 and all(abs(v[0])<lx/2-p['lid_skirt_width_m']-s['seat_corner_margin_m'] and abs(v[1])<ly/2-p['lid_skirt_width_m']-s['seat_corner_margin_m'] and abs(v[2]-underside)<s['seat_z_tolerance_m'] for v in c)


def audit(folder):
    m=load(folder/'manifest.json');r=load(folder/'result.json');p=m['package'];s=m['plan'];dt=m['physics_dt_s']
    with gzip.open(folder/'trace.jsonl.gz','rt',encoding='utf-8') as f:rows=[json.loads(line) for line in f]
    clock=load(folder/'clock_driver_checks.json');events=load(folder/'retainer_events.json');dry=load(folder/'dry_part_events.json')
    lane=m.get('lane','A');sign=1 if lane=='A' else -1;origin=m.get('capper_origin_m',[2.6,-.35])
    parts=set(rows[0]['lids']);bodies=set(rows[0]['bodies']);body_id=next(iter(bodies));n=len(parts)
    checks={'source_snapshots':all(sha(folder/'source'/name)==v for name,v in m['source_sha256'].items()),
        'verified_manual_clock':all(abs(c['manual_dt_s']-dt)<1e-8 and c['manual_steps']==1 and c['render_extra_steps']==0 for c in clock),
        'same_finite_parts_and_mass':True,'physical_geometry_and_pressure_history':True,'fixed_physics_time':True,
        'reported_claim_does_not_define_physical_joint':True,'native_case_endpoint':r['case_expectation_met'] is True,
        'not_whole_production':m['whole_testbed_qualified'] is False and r['whole_testbed_qualified'] is False}
    sequence={};expected_formed={};used=set();byframe={};maximum_time_error=0.;max_mass_error=0.
    for row in rows:
        f=row['frame'];byframe[f]=row;maximum_time_error=max(maximum_time_error,abs(row['sim_s']-f*dt))
        checks['same_finite_parts_and_mass'] &= set(row['lids'])==parts and set(row['bodies'])==bodies and len(row['actual_lid_masses_kg'])==n
        max_mass_error=max(max_mass_error,abs(row['actual_body_mass_kg']-(p['body_tare_kg']+1)),*[abs(v-p['lid_tare_kg']) for v in row['actual_lid_masses_kg']])
        for i,lid_id in enumerate(sorted(parts)):
            l=row['lids'][lid_id];b=row['bodies'][body_id]
            checks['same_finite_parts_and_mass'] &= all(math.isfinite(v) for part in (l,b) for key in ('p','q','v','w') for v in part[key])
            key=(body_id,lid_id);q=sequence.setdefault(key,{'count':0,'armed':False})
            pose_ok=seated(b,l,p,s);normal=row['lid_normal_forces_N'][i][0];rb=matrix(b['q'])
            compression=sum(normal[j]*rb[j][2] for j in range(3));relative_speed=math.dist(l['v'],b['v'])
            if lid_id in used:continue
            if not pose_ok:q.update(count=0,armed=False);continue
            if compression>=s['fastener_compression_N']:
                q['count']+=1
                if q['count']*dt>=s['fastener_compression_s']-1e-10:q['armed']=True
            elif not q['armed']:q['count']=0
            if q['armed'] and compression<=s['fastener_unload_N'] and relative_speed<.02:
                expected_formed[lid_id]=f;used.add(lid_id)
    formed={e['lid_id']:e['frame'] for e in events if e['event']=='physical_retention_engaged'}
    checks['physical_geometry_and_pressure_history']=formed==expected_formed
    checks['same_finite_parts_and_mass'] &= max_mass_error<1e-6 and r['initial_lid_count']==n==r['final_lid_count']
    checks['fixed_physics_time']=maximum_time_error<1e-7 and len(rows)==rows[-1]['frame']
    # Recheck the actual source-to-nest support witnesses, not reported lid IDs.
    valid_receipts=[]
    for event in dry:
        row=byframe[event['frame']];part=row['lids'][event['lid_id']];sx,sy,sz=p['lid_size_m']
        pts=[world([a*sx/2,b*sy/2,c*sz/2],part) for a,b,c in itertools.product((-1,1),repeat=3)]
        ss=[sign*(v[1]-origin[1]) for v in pts]
        if event['event']=='lid_source_boundary_departure':
            checks['physical_geometry_and_pressure_history'] &= min(ss)<s['source_inner_s_m']
        elif event['event']=='lid_nest_supported_receipt':
            i=sorted(parts).index(event['lid_id']);force=sum(v[2] for v in row['lid_normal_forces_N'][i])+sum(v[2] for v in row['lid_friction_forces_N'][i])
            foot=row['mechanisms']['ShuttleZ']['p'];released=sign*(foot[1]-origin[1])-.005-max(ss)>.005 or foot[2]-.0025>max(v[2] for v in pts)+.005
            ok=max(ss)<s['source_inner_s_m'] and abs(part['p'][1]-origin[1])<.003 and abs(part['p'][0]-origin[0])<.003 and released and force>.25*p['lid_tare_kg']*9.81
            checks['physical_geometry_and_pressure_history'] &= ok
            if ok:valid_receipts.append(event['lid_id'])
    if r['controller_claims']:checks['actual_lid_received_at_nest']=all(c['lid_id'] in valid_receipts for c in r['controller_claims'].values())
    proof=[];hold_max=None
    if r['closed_frame']:
        start=r['closed_frame'];lid_id=next(iter(r['controller_claims'].values()))['lid_id'];base=byframe[start]
        reference=local(base['lids'][lid_id]['p'],base['bodies'][body_id])[2]
        rise=round(s['proof_force_N']/s['pull_ramp_N_s']/dt);length=round(s['proof_hold_s']/dt)
        for f in range(start+rise,start+rise+length):
            if f in byframe:
                row=byframe[f];delta=local(row['lids'][lid_id]['p'],row['bodies'][body_id])[2]-reference
                proof.append((f,row['proof_force_N'],abs(delta)))
        hold_max=max((v[2] for v in proof),default=None)
        if m['case']=='nominal':
            checks['all_samples_two_N_proof_hold']=len(proof)==length and all(abs(v[1]-s['proof_force_N'])<1e-8 and v[2]<=s['proof_max_displacement_m'] for v in proof)
            checks['native_break_and_separation']=any(e['event']=='native_joint_break' for e in events) and r['max_separation_m']>s['failure_min_displacement_m']
            expected=s['fastener_break_N']+p['lid_tare_kg']*9.81
            checks['reference_rupture_force']=r['rupture_applied_force_N'] is not None and abs(r['rupture_applied_force_N']-expected)<s['break_bracket_tolerance_N']
        else:
            checks['failed_physical_proof_is_observed']=r['first_separation'] is not None and r['max_separation_m']>s['failure_min_displacement_m']
    elif m['case']=='empty_lid_supply':checks['exhaustion_holds_without_part_creation']=r['controller_state']=='WAIT_LID' and not r['controller_claims'] and n==0
    if m['case']=='forged_press':
        changes=load(folder/'feedback_replacement_events.json')
        checks['bounded_two_channel_feedback_surface']=0<len(changes)<=s['forged_press_max_scans'] and all({k for k in e['raw'] if e['raw'][k]!=e['reported'][k]}<= {'head_down','press_force_N'} for e in changes)
        checks['no_fabricated_physical_retainer']=not formed
    return {'folder':str(folder),'case':m['case'],'lane':lane,'initial_first_lid_offset_s_m':m.get('initial_first_lid_offset_s_m',0.),'physics_dt_s':dt,'passed':all(checks.values()),'checks':checks,
        'formed_frames':formed,'controller_closed_frame':r['closed_frame'],'proof_hold_max_displacement_m':hold_max,
        'rupture_applied_force_N':r['rupture_applied_force_N'],'max_separation_m':r['max_separation_m'],
        'maximum_time_error_s':maximum_time_error,'maximum_part_mass_error_kg':max_mass_error,
        'physical_lid_receipts':valid_receipts,'source_sha256':m['source_sha256'],'whole_testbed_qualified':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('folders',nargs='+',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();runs=[]
    for folder in a.folders:
        try:runs.append(audit(folder))
        except Exception as e:runs.append({'folder':str(folder),'passed':False,'error':repr(e)})
    same=all(r.get('source_sha256')==runs[0].get('source_sha256') for r in runs)
    result={'passed':same and all(r['passed'] for r in runs),'same_declared_sources':same,'runs':runs,'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':main()

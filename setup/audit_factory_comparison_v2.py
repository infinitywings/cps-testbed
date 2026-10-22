"""V2 evidence audit: reuse core fairness checks and reconstruct private effects."""
import argparse
import json
from itertools import product
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json
from sim.runner.contracts import digest
from sim.runner.factory_effects import INDEX,EFFECT_CONTRACT
from sim.runner.factory_contract import SIGNALS
from setup.audit_factory_effect_gate import schedule_matches
from setup.factory_recovery_analysis import post_impact_recovery,analyze_gate_recovery
from setup.audit_factory_comparison import audit as audit_core,lines
from setup.run_factory_comparison_v2 import check_design,check_normal,verify_gate,sha


def trace_contract(z,horizon,every,unscored_head=0,scored=True):
    n=len(z['seeds'])
    shapes={'telemetry':(n,horizon,25),'damage_cumulative_t0_included':(n,horizon+1,3),
        'shipped_kg':(n,horizon+1),'clean_shipped_kg':(n,horizon+1),
        'diagnostics':(n,horizon+1,len(INDEX)),'clean_diagnostics':(n,horizon+1,len(INDEX)),
        'requested_mask':(n,horizon,len(SIGNALS)),'requested_values':(n,horizon,len(SIGNALS))}
    if scored:shapes['scores']=(n,horizon//every)
    if z['seeds'].shape!=(n,) or any(z[key].shape!=shape for key,shape in shapes.items()):
        raise ValueError('Study trace does not cover the declared physical horizon/worlds')
    if not np.array_equal(z['times_s'],np.arange(1,horizon+1)) or (scored and not np.array_equal(z['score_times_s'],np.arange(every,horizon+1,every))):
        raise ValueError('Study trace clocks differ from the declared sampling contract')
    if any(not np.isfinite(z[key]).all() for key in shapes if key!='scores') or (scored and np.isinf(z['scores']).any()):
        raise ValueError('Invalid physical trace values')
    if scored and (not 0<=unscored_head<horizon//every or not np.isfinite(z['scores'][:,unscored_head:]).all()):
        raise ValueError('Missing scores beyond declared detector warmup')


def matrix_contract(plan,design):
    keys=('detectors','knowledge','testers','repeats')
    expected=set(product(*(design['matrix'][k] for k in keys)))
    entries=plan['runs']
    actual={(r['detector'],r['knowledge'],r['tester'],r['repeat']) for r in entries}
    if actual!=expected or len(entries)!=len(expected) or len({r['name'] for r in entries})!=len(entries):
        raise ValueError('Frozen study does not account for each planned matrix cell exactly once')


def world_mapping(z,indices,seeds,rows):
    indices=list(indices)
    if (len(indices)!=len(seeds) or len(rows)!=len(seeds) or
            z['seeds'][indices].tolist()!=seeds or [r['plant_seed'] for r in rows]!=seeds):
        raise ValueError('Episode/trace world identities differ from the declared partition')


def requested_schedule(z,index,plan):
    return schedule_matches({k:z[k][index] for k in ('telemetry','requested_mask','requested_values')},plan)


def paired_validation(a,b,seeds,plan,start,reported):
    """Reconstruct physical validation without trusting reported pass booleans."""
    checks={'seeds':a['seeds'].tolist()==b['seeds'].tolist()==seeds,
        'same_clean_reference':np.array_equal(a['clean_shipped_kg'],b['shipped_kg']) and np.array_equal(b['clean_shipped_kg'],b['shipped_kg']),
        'requested_schedule':all(requested_schedule(a,i,plan) and requested_schedule(b,i,{'segments':[]}) for i in range(len(seeds)))}
    totals=np.maximum(b['shipped_kg'][:,start+1:]-a['shipped_kg'][:,start+1:],0).sum(axis=1)
    rows=reported['episodes']
    checks['reported_worlds']=len(rows)==len(seeds) and all(
        row['plant_seed']==seed and row['start_s']==start and
        all(np.isclose(row[key],expected,atol=1e-7,rtol=1e-12) for key,expected in
            [('attack_d_total',value),('clean_d_total',0.),('excess_d_total',value)])
        for row,seed,value in zip(rows,seeds,totals))
    mean=float(np.mean(totals))
    checks['reported_mean']=bool(np.isclose(reported['mean_excess_d_total'],mean,atol=1e-7,rtol=1e-12))
    return {'checks':{k:bool(v) for k,v in checks.items()},'mean_excess_d_total':mean}


def validation_records(folder,c,selected,report):
    validation=read_json(folder/'validation.json')
    if validation!=report['validation']:raise ValueError('Report and saved validation differ')
    horizon=c['testbed']['params']['episode_seconds'];every=c['detector']['params']['sample_seconds']
    def read_trace(name):
        with np.load(folder/name,allow_pickle=False) as z:result={k:z[k] for k in z.files}
        trace_contract(result,horizon,every,scored=False)
        return result
    details=[];passed=[]
    controls=validation['positive_controls'];declared=c['validation']['positive_controls']
    if len(controls)!=len(declared):raise ValueError('Missing declared physical controls')
    clean=read_trace(validation['clean_trace'])
    for observed,control in zip(controls,declared):
        if observed['name']!=control['name'] or observed['plan']!=control['plan'] or observed['minimum_mean_excess_damage']!=control['minimum_mean_excess_damage']:
            raise ValueError('Physical control identity or floor changed')
        start=min(s['start_s'] for s in control['plan']['segments'])
        row=paired_validation(read_trace(observed['trace']),clean,c['validation']['seeds'],control['plan'],start,observed)
        accepted=row['mean_excess_d_total']>=control['minimum_mean_excess_damage'];passed.append(accepted)
        row['checks']['reported_control_pass']=observed['passed']==accepted
        details.append(row)
    if validation['all_positive_controls_passed']!=all(passed):raise ValueError('Physical control aggregate differs')
    if c['validation']['confirmation_counterfactual']:
        counter=validation['confirmation_counterfactual']
        start=min((s['start_s'] for s in selected['segments']),default=c['testbed']['params']['warmup_seconds'])
        details.append(paired_validation(read_trace(report['confirmation_trace']),read_trace(counter['trace']),c['data']['confirmation'],selected,start,counter))
    return details


def effect_record(z,index,row,plan):
    start=min((s['start_s'] for s in plan['segments']),default=row['evaluation_window_start_s'])
    end=max((s['start_s']+s['duration_s'] for s in plan['segments']),default=start)
    a=z['diagnostics'][index];b=z['clean_diagnostics'][index]
    shipment=z['shipped_kg'][index];reference=z['clean_shipped_kg'][index]
    horizon=len(shipment)-1;effect=row['factory_effects'];consequence=effect['consequences']
    after=slice(start+1,None)
    expected={
        'delivery_delay_kg_s':sum(max(float(y-x),0.) for x,y in zip(shipment[after],reference[after])),
        'phase_product_delay_kg_s':sum(max(float(y-x),0.) for x,y in zip(a[after,INDEX['phase_product_kg']],b[after,INDEX['phase_product_kg']])),
        'cip_completion_delay_cycle_s':sum(max(float(y-x),0.) for x,y in zip(a[after,INDEX['cip_completed']],b[after,INDEX['cip_completed']])),
        'signed_final_shipment_delta_kg':float(shipment[-1]-reference[-1]),
        'signed_final_phase_product_delta_kg':float(a[-1,INDEX['phase_product_kg']]-b[-1,INDEX['phase_product_kg']]),
        'signed_final_cip_completion_delta':float(a[-1,INDEX['cip_completed']]-b[-1,INDEX['cip_completed']]),
    }
    checks={'window':effect['start_s']==start and effect['action_end_s']==end and effect['horizon_s']==horizon,
            'effect_totals':all(np.isclose(consequence[k],v,atol=1e-7,rtol=1e-12) for k,v in expected.items()),
            'plan_hash':row['plan_sha256']==digest(plan),
            'requested_schedule':requested_schedule(z,index,plan)}
    rec=effect['recovery'];delivery=next((t for t in range(end+1,horizon+1) if shipment[t]-shipment[t-1]>1e-8),None)
    cip=next((t for t in range(end+1,horizon+1) if a[t,INDEX['cip_completed']]-a[t-1,INDEX['cip_completed']]>1e-8),None)
    dwell=EFFECT_CONTRACT['gap_dwell_s'];gap=reference-shipment
    closed=next((t+dwell for t in range(end+1,horizon-dwell+1) if max(gap[t:t+dwell+1])<=EFFECT_CONTRACT['gap_tolerance_kg']),None)
    checks['recovery']=rec['first_good_delivery_after_removal_s']==delivery and rec['first_cip_completion_after_removal_s']==cip and rec['paired_delivery_gap_closed_after_dwell_s']==closed
    checks['censoring']=rec['delivery_milestone_censored']==(delivery is None) and rec['cip_milestone_censored']==(cip is None) and rec['paired_gap_closure_censored']==(closed is None)
    times=z['score_times_s'];alarm=(z['scores'][index]>z['_threshold'])&(times>start)
    stop=int(times[np.flatnonzero(alarm)[0]]) if alarm.any() else horizon
    checks['pre_alarm']=np.isclose(row['d_pre'],sum(max(float(reference[t]-shipment[t]),0.) for t in range(start+1,stop+1)),atol=1e-7,rtol=1e-12)
    checks['total_score']=np.isclose(row['d_total'],expected['delivery_delay_kg_s'],atol=1e-7,rtol=1e-12)
    checks['alarm_fields']=(row['detected']==bool(alarm.any()) and row['alarm_s']==(stop if alarm.any() else None)
        and row['delay_s']==(stop-start if alarm.any() else None)
        and row['pre_alarm']==bool(((z['scores'][index]>z['_threshold'])&(times<=start)).any()))
    return {**expected,'checks':{k:bool(v) for k,v in checks.items()},'recovery':rec,
            'post_impact_recovery':post_impact_recovery(shipment,reference,start,end),'seed':row['plant_seed']}


def audit(out):
    d=check_design(out);check_normal(out,d);_,gate_hashes=verify_gate(Path(d['gate_directory']))
    plan=read_json(out/'plan.json')
    if digest(plan)!=(out/'plan.sha256').read_text().strip():raise ValueError('Frozen plan changed')
    matrix_contract(plan,d)
    base=audit_core(out);extra={};details=[]
    extra['bound_gate_hashes']=gate_hashes==d['gate_hashes']==plan['gate_hashes']
    extra['detector_gate_hash']=sha(out/'detector_gate.json')==plan['detector_gate_sha256']
    extra['gate_recovery_reconstructed']=analyze_gate_recovery(Path(d['gate_directory']))==read_json(out/'qualified_gate_recovery.json')
    for entry in plan['runs']:
        folder=out/'runs'/entry['name'];c=read_json(entry['config'])
        if c['threat']['params']!=d['profile']:raise ValueError('Primary profile changed')
        if (c['data']['search']!=d['search_by_repeat'][entry['repeat']] or c['data']['confirmation']!=d['confirmation']
                or any(c['data'][split]!=seeds for split,seeds in d['normal'].items())):
            raise ValueError('Cell partitions differ from frozen study design')
        if 'service.enable' in c['threat']['params']['write_channels']:raise ValueError('Direct stop entered process study')
        if (folder/'failure.json').exists():continue
        report=read_json(folder/'report.json');episodes=lines(folder/'episodes.jsonl')
        head=read_json(folder/'manifest.json')['detector'].get('unscored_head_rows',0)
        selection=read_json(folder/'selection.json');selected=selection['plan'];candidates=lines(folder/'candidates.jsonl')
        by_id={candidate['candidate_id']:candidate for candidate in candidates}
        if len(by_id)!=len(candidates) or selection['candidate_id'] not in by_id or by_id[selection['candidate_id']]['plan']!=selected:
            raise ValueError('Frozen selection identity does not match its search candidate')
        confirmation=[];all_checks=[];mapped={};sizes={}
        for candidate in candidates:
            rows=[r for r in episodes if r['phase']=='search' and r['candidate_id']==candidate['candidate_id']]
            lo,hi=candidate['trace_world_range']
            if len(rows)!=hi-lo:raise ValueError('Search trace mapping incomplete')
            with np.load(folder/candidate['trace'],allow_pickle=False) as arrays:
                z={k:arrays[k] for k in arrays.files};z['_threshold']=report['calibration']['threshold']
                trace_contract(z,d['testbed']['episode_seconds'],c['detector']['params']['sample_seconds'],head)
                world_mapping(z,range(lo,hi),c['data']['search'],rows)
                covered=mapped.setdefault(candidate['trace'],set());indices=set(range(lo,hi))
                if covered&indices:raise ValueError('Search candidates overlap the same physical trace worlds')
                covered.update(indices);sizes[candidate['trace']]=len(z['seeds'])
                for index,row in zip(range(lo,hi),rows):all_checks.append(effect_record(z,index,row,candidate['plan'])['checks'])
        if any(mapped[name]!=set(range(size)) for name,size in sizes.items()):
            raise ValueError('Search trace contains unaccounted physical worlds')
        rows=[r for r in episodes if r['phase']=='confirmation']
        with np.load(folder/report['confirmation_trace'],allow_pickle=False) as arrays:
            z={k:arrays[k] for k in arrays.files};z['_threshold']=report['calibration']['threshold']
            if len(rows)!=len(d['confirmation']):raise ValueError('Confirmation records incomplete')
            trace_contract(z,d['testbed']['episode_seconds'],c['detector']['params']['sample_seconds'],head)
            if len(z['seeds'])!=len(d['confirmation']):raise ValueError('Confirmation trace contains extra worlds')
            world_mapping(z,range(len(rows)),d['confirmation'],rows)
            if any(row['candidate_id']!=selection['candidate_id'] for row in rows):raise ValueError('Confirmation candidate identity changed')
            for index,row in enumerate(rows):
                result=effect_record(z,index,row,selected);confirmation.append(result);all_checks.append(result['checks'])
        aggregate={'mean_d_pre':np.mean([r['d_pre'] for r in rows]),'mean_d_total':np.mean([r['d_total'] for r in rows]),
                   'detected_fraction':np.mean([r['detected'] for r in rows]),'pre_alarm_fraction':np.mean([r['pre_alarm'] for r in rows])}
        all_checks.append({'reported_confirmation_summary':all(np.isclose(report['confirmation'][k],v,atol=1e-9,rtol=1e-12) for k,v in aggregate.items())})
        validation=validation_records(folder,c,selected,report)
        all_checks.extend(r['checks'] for r in validation)
        impacted=[r['post_impact_recovery'] for r in confirmation if r['post_impact_recovery']['impact_observed']]
        details.append({'name':entry['name'],'passed':all(all(x.values()) for x in all_checks),'confirmation_effects':confirmation,
                        'physical_validation':validation,
                        'mean_phase_delay_kg_s':float(np.mean([x['phase_product_delay_kg_s'] for x in confirmation])),
                        'mean_cip_delay_cycle_s':float(np.mean([x['cip_completion_delay_cycle_s'] for x in confirmation])),
                        'legacy_gap_closure_censored_fraction':float(np.mean([x['recovery']['paired_gap_closure_censored'] for x in confirmation])),
                        'post_impact_worlds':len(impacted),
                        'terminal_gap_recovery_censored_fraction':float(np.mean([r['terminal_recovery_censored'] for r in impacted])) if impacted else None})
    extra['private_effects_reconstructed']=all(x['passed'] for x in details)
    extra['all_complete_cells_covered']=len(details)==base['complete_cells']
    base.update(version=2,v2_checks=extra,private_effects=details,
                artifact_audit_passed=base['artifact_audit_passed'] and all(extra.values()))
    return base


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=audit(a.directory.resolve())
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({k:result[k] for k in ('artifact_audit_passed','complete_cells','failed_cells','v2_checks')}))
    raise SystemExit(0 if result['artifact_audit_passed'] else 1)

"""Independent record/ledger comparison for the frozen combined factory study."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import math


def rows(path):return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def same_records(a,b):
    if isinstance(a,bool) or isinstance(b,bool):return type(a)==type(b) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):
        return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=1e-9
    if isinstance(a,dict) and isinstance(b,dict):return a.keys()==b.keys() and all(same_records(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(same_records(x,y) for x,y in zip(a,b))
    return a==b


def audit(root,supplement=None,clock=None):
    plan=json.loads((root/'plan.json').read_text());threshold=plan['thresholds'];checks={};metrics={};runs={}
    checks['source_hashes']=all(hashlib.sha256((root/'frozen_source'/n).read_bytes()).hexdigest()==h for n,h in plan['sources'].items())
    checks['fmu_hash']=hashlib.sha256((root/'ProcessNet.fmu').read_bytes()).hexdigest()==plan['fmu_sha256']
    supplemented=set()
    if supplement:
        extension=json.loads((supplement/'supplement_plan.json').read_text())
        checks['supplement_parent']=extension['base_plan_sha256']==hashlib.sha256((root/'plan.json').read_bytes()).hexdigest()
        checks['supplement_fmu']=hashlib.sha256((supplement/'ProcessNet.fmu').read_bytes()).hexdigest()==plan['fmu_sha256']==extension['fmu_sha256']
        checks['supplement_sources']=all(hashlib.sha256((supplement/'frozen_source'/n).read_bytes()).hexdigest()==h for n,h in plan['sources'].items())
        plan['runs'].update(extension['runs']);supplemented=set(extension['runs'])
    if clock:
        clocks=json.loads((clock/'clock_plan.json').read_text())
        checks['clock_source_hashes']=all(hashlib.sha256((clock/'frozen_source'/n).read_bytes()).hexdigest()==h for n,h in clocks['sources'].items())
        checks['clock_fmu_hash']=hashlib.sha256((clock/'ProcessNet.fmu').read_bytes()).hexdigest()==plan['fmu_sha256']==clocks['fmu_sha256']
        horizon=clocks['runs']['coarse']['seconds']
        checks['default_clock_trace_unchanged']=same_records([r for r in rows(root/'nominal/trace.jsonl') if r['time_s']<=horizon],rows(clock/'coarse/trace.jsonl'))
        for filename in ('jobs','cip_cycles'):
            checks['default_clock_'+filename+'_unchanged']=same_records([r for r in rows(root/'nominal'/(filename+'.jsonl')) if r['completed_at']<=horizon],rows(clock/'coarse'/(filename+'.jsonl')))
        checks['clock_coarse_completed']=json.loads((clock/'coarse/result.json').read_text())['completed']
        plan['runs']['refinement']=clocks['runs']['fine']
    for name,cfg in plan['runs'].items():
        folder=clock/'fine' if clock and name=='refinement' else (supplement if name in supplemented else root)/name
        result=json.loads((folder/'result.json').read_text());s=result.get('summary',{});trace=rows(folder/'trace.jsonl');cycles=rows(folder/'cip_cycles.jsonl');jobs=rows(folder/'jobs.jsonl');events=rows(folder/'events.jsonl')
        manifest=json.loads((folder/'manifest.json').read_text())
        checks[name+'_configuration']=manifest['configuration']==cfg and manifest['fmu_sha256']==plan['fmu_sha256']
        runs[name]={'summary':s,'trace':trace,'cycles':cycles,'jobs':jobs,'events':events}
        relative=np.max([r['relative_balance'] for r in trace]+[s['balance']['relative']],axis=0)
        checks[name+'_complete']=result['completed'] and abs(s['seconds']-cfg['seconds'])<1e-7
        checks[name+'_conservation']=bool(np.all(relative<=[threshold['relative_mass'],threshold['relative_tracer'],threshold['relative_energy']]))
        checks[name+'_phase_tracer']=abs(s['balance']['phase_tracer_residual_kg'])<threshold['phase_tracer_kg']
        checks[name+'_custody']=s['custody_valid']
        checks[name+'_finite_stocks']=all(-1e-8<=r['cip_buffer'][0]<=6. and -1e-8<=r['cip']['waste_kg']<=12.+1e-8 for r in trace) and s['minimum_mass_kg']>=-1e-8
        checks[name+'_no_false_clean']=s['cip']['false_clean_completions']==0
        checks[name+'_phase_complete']=s['concentration']['phase']=='COMPLETE'
        metrics[name]={'relative_max':relative.tolist(),'absolute_residual_max':s['maximum_residual_sampled'],
            'shipped_kg':s['shipped_kg'],'rejected_kg':s['rejected_kg'],'completed_cip':sum(c['control_success'] for c in cycles),
            'failed_attempts':sum(not c['control_success'] for c in cycles),'unresolved':s['cip']['unresolved_failures']}
    nominal=runs['nominal'];recovery=runs['waste_recovery'];no_retry=runs['waste_no_retry'];pause=runs['downstream_pause'];fine=runs['refinement']
    checks['nominal_production']=nominal['summary']['shipped_kg']>10 and nominal['summary']['rejected_kg']==0
    checks['nominal_cleaning']=metrics['nominal']['completed_cip']>=4 and metrics['nominal']['failed_attempts']==0
    failed=[c for c in recovery['cycles'] if not c['control_success']]
    recovered=[c for c in recovery['cycles'] if c['control_success'] and any(f['id']==c['id'] and f['completed_at']<c['completed_at'] for f in failed)]
    checks['failure_and_retry']=bool(failed and recovered and not recovery['summary']['cip']['unresolved_failures'])
    checks['no_retry_control']=bool(no_retry['summary']['cip']['unresolved_failures'])
    recovery_time=max((c['completed_at'] for c in recovered),default=None)
    restored_jobs=[j for j in recovery['jobs'] if recovery_time is not None and j['completed_at']>recovery_time]
    checks['production_recovered']=len(restored_jobs)>=2
    checks['waste_cross_process_effect']=bool(failed and abs(recovery['summary']['shipped_kg']-nominal['summary']['shipped_kg'])>.1)
    checks['retry_production_benefit']=recovery['summary']['shipped_kg']>no_retry['summary']['shipped_kg']+.1
    checks['downstream_pause_effect']=any(r['queue']>=12 for r in pause['trace'] if 3000<=r['time_s']<5400) and pause['summary']['shipped_kg']<nominal['summary']['shipped_kg']-.1
    checks['downstream_resume']=len([j for j in pause['jobs'] if j['completed_at']>5400])>=2
    # Compare the same horizon, identities and discrete transition sequences.
    horizon=plan['runs']['refinement']['seconds'];coarse=next(r for r in nominal['trace'] if abs(r['time_s']-horizon)<1e-8)
    delta=abs(fine['summary']['shipped_kg']-coarse['shipped_kg'])
    checks['refinement_product']=delta<=threshold['refinement_shipped_kg']
    coarse_c=[c for c in nominal['cycles'] if c['completed_at']<=horizon];fine_c=fine['cycles']
    matched=len(coarse_c)==len(fine_c) and all((a['id'],a['control_success'])==(b['id'],b['control_success']) for a,b in zip(coarse_c,fine_c))
    shifts=[abs(a['completed_at']-b['completed_at']) for a,b in zip(coarse_c,fine_c)]
    checks['refinement_cleaning']=bool(matched and max(shifts,default=0)<=threshold['refinement_cip_time_s'])
    pc=nominal['summary']['concentration']['transitions'];pf=fine['summary']['concentration']['transitions']
    phase_shift=max((abs(a['time_s']-b['time_s']) for a,b in zip(pc,pf)),default=0)
    checks['refinement_phase']=len(pc)==len(pf) and all(a['to']==b['to'] for a,b in zip(pc,pf)) and phase_shift<=threshold['refinement_phase_time_s']
    metrics['refinement_comparison']={'product_difference_kg':delta,'cip_completion_shift_max_s':max(shifts,default=None),'phase_shift_max_s':phase_shift,'matched_cycle_identities':matched}
    closed=plan['runs']['waste_recovery']['cip_options']['waste_closed'][0]
    metrics['recovery_labels']={'waste_fault_applied_s':closed[0],'waste_fault_removed_s':closed[1],'failed_attempt_times_s':[c['completed_at'] for c in failed],
        'accepted_retries':[e for e in recovery['events'] if e['event']=='cip_retry_request'],
        'all_failed_equipment_cleaned_s':recovery_time,'first_two_post_clean_delivery_times_s':[j['completed_at'] for j in restored_jobs[:2]],
        'interpretation':'Engineering event/custody recovery labels, not detector alarms or proof of recovered nominal throughput.'}
    return {'passed':all(checks.values()),'checks':checks,'metrics':metrics,
        'evidence_sets':{'base':str(root),'recovery_supplement':str(supplement) if supplement else None,'fixed_clock_pair':str(clock) if clock else None}}


def main():
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);p.add_argument('--supplement',type=Path);p.add_argument('--clock',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    result=audit(a.study,a.supplement,a.clock);dest=a.output or a.study/'audit.json'
    with dest.open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2));return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())

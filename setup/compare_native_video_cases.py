"""Matched-run physical effect readback for demonstration, not attack search."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

def rows(path):return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def load(run, window):
    server=run/'server';config=json.loads((server/'coupling_config.json').read_text())
    audit=json.loads((run/'independent_native_audit.json').read_text())
    if not audit['passed']:raise ValueError('Unqualified actual run '+str(run))
    prefix=json.loads((server/'warmup_boundary.json').read_text());epoch=prefix['plant_time_s']
    traces=rows(server/'material_trace.jsonl')
    if traces[-1]['local_time_s']<window:raise ValueError('Common comparison horizon not recorded')
    events=rows(server/'interface_events.jsonl');jobs=rows(server/'plant_final/jobs.jsonl')
    plc=rows(server/'plc_transactions.jsonl')
    seconds=np.arange(0,window+1e-8,.1)
    delivered=np.array([sum(j['completed_at']<=epoch+t+1e-8 for j in jobs) for t in seconds])
    trace_times=[r['local_time_s'] for r in traces]
    queue=np.array([len(traces[max(0,int(np.searchsorted(trace_times,t,side='right'))-1)]['queue']) for t in seconds])
    blocked={}
    for line in ('A','B'):
        blocked[line]=0.
        for i,p in enumerate(plc[:-1]):
            start=p['input']['sim_tick']*.1;end=plc[i+1]['input']['sim_tick']*.1
            if not p['output']['fill_'+line]:blocked[line]+=max(0.,min(window,end)-min(window,start))
    dropped=[]
    for row in traces:
        if row['local_time_s']>window:break
        for identity,actor in row['actors'].items():
            p=actor['position_m']
            if actor['status']=='infeed' and p[2]<.08 and identity not in [r['item_id'] for r in dropped]:
                dropped.append({'item_id':identity,'line':actor['line'],'observed_at_s':row['local_time_s'],'position_m':p})
    normalized={k:v for k,v in config.items() if k not in ('threat_model','attack_rules','expected_failure')}
    return {'run':str(run.resolve()),'configuration':normalized,'configuration_sha256':hashlib.sha256(json.dumps(normalized,sort_keys=True).encode()).hexdigest(),
            'manifest':json.loads((run/'manifest.json').read_text()),'epoch':epoch,
            'seconds':seconds,'deliveries':delivered,'queue':queue,'release_blocked_s':blocked,'plc':plc,
            'changed_events':[e for e in events if e['changed'] and e['sim_time_s']<=window],
            'stranded_infeed_actors':dropped,'completion_times_s':[j['completed_at']-epoch for j in jobs if j['completed_at']<=epoch+window],
            'audit_sha256':hashlib.sha256((run/'independent_native_audit.json').read_bytes()).hexdigest()}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--clean',type=Path,required=True)
    parser.add_argument('--attack',type=Path,action='append',required=True);parser.add_argument('--window',type=float,default=360)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False);clean=load(args.clean,args.window);results=[]
    for path in args.attack:
        attack=load(path,args.window)
        if attack['configuration']!=clean['configuration'] or attack['epoch']!=clean['epoch'] or attack['manifest']['source_hashes']!=clean['manifest']['source_hashes']:
            raise ValueError('Native controls/geometry/process/source/handoff are not matched')
        deficit=np.maximum(0,clean['deliveries']-attack['deliveries'])
        # The finite-task delivery counter remains a valid completion target
        # after the clean task finishes. Its deficit uses the common window.
        # Only upstream backpressure needs censoring at clean completion,
        # because the healthy supervisor deliberately stops scheduling there.
        limit=min(args.window,clean['completion_times_s'][-1]) if clean['completion_times_s'] else args.window
        times=clean['seconds'];values=deficit
        integral=float(np.sum((values[:-1]+values[1:])*np.diff(times)/2))
        def blocked_until(data):
            return {line:sum(max(0.,min(limit,b['input']['sim_tick']*.1)-min(limit,a['input']['sim_tick']*.1))
                for a,b in zip(data['plc'],data['plc'][1:]) if not a['output']['fill_'+line]) for line in ('A','B')}
        results.append({'run':attack['run'],'window_s':args.window,'upstream_comparison_censor_s':limit,'matched_configuration_sha256':attack['configuration_sha256'],
            'first_changed_event':attack['changed_events'][0] if attack['changed_events'] else None,
            'changed_event_count':len(attack['changed_events']),'clean_delivery_times_s':clean['completion_times_s'],
            'attack_delivery_times_s':attack['completion_times_s'],'delivery_deficit_integral_item_s':integral,
            'clean_release_blocked_s':clean['release_blocked_s'],'attack_release_blocked_s':attack['release_blocked_s'],
            'clean_release_blocked_s_until_clean_completion':blocked_until(clean),
            'attack_release_blocked_s_until_clean_completion':blocked_until(attack),
            'stranded_infeed_actors':attack['stranded_infeed_actors'],'audit_sha256':attack['audit_sha256']})
    result={'cases':results,'clean_run':clean['run'],'clean_audit_sha256':clean['audit_sha256'],
        'interpretation':'Matched single-run finite-task demonstrations; robotic timing variability is retained. Delivery deficit is integrated over the common observation window against the finite completion target. Upstream backpressure comparisons are censored at clean task completion; full-window release-blocked totals are descriptive and include deliberate post-task scheduling caps. No statistical effect-size, deterministic replay or equal-budget search superiority claim.'}
    (args.output/'comparison.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))

if __name__=='__main__':main()

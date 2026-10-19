"""View-specific observability and separate resource/lease/product recovery labels."""
import argparse
import json
from pathlib import Path


def rows(path):return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def label(run,baseline,removed):
    trace=rows(run/'trace.jsonl');reference={r['time_s']:r for r in rows(baseline/'trace.jsonl')}
    cycles=rows(run/'cip_cycles.jsonl');events=rows(run/'events.jsonl');items=rows(run/'items.jsonl')
    first_default=first_augmented=first_capacity=None;resource_since=resource_recovered=None
    for r in trace:
        t=r['time_s'];b=reference[t]
        visible=abs(r['hot_c']-b['hot_c'])>.5 or abs(r['cold_c']-b['cold_c'])>.5 or abs(r['physical']['waterP']-b['physical']['waterP'])>1000.
        if visible and first_default is None:first_default=t
        if (visible or abs(r['cip']['waste_kg']-b['cip']['waste_kg'])>.5) and first_augmented is None:first_augmented=t
        if r['cip']['waste_kg']>=12.-1e-8 and first_capacity is None:first_capacity=t
        if t>=removed:
            safe=r['cip']['waste_kg']<=10. and r['physical']['waterLevel']>.2 and r['hot_c']>50.
            resource_since=(t if resource_since is None else resource_since) if safe else None
            if not safe:resource_recovered=None
            elif t-resource_since>=60 and resource_recovered is None:resource_recovered=t
    failed=[c for c in cycles if not c['control_success']];recovery=[]
    for failure in failed:
        success=next((c for c in cycles if c['id']==failure['id'] and c['control_success'] and c['completed_at']>failure['completed_at']),None)
        line,machine,batch=failure['id'].split(':');batch=int(batch)
        entry={'cycle':failure['id'],'failed_at_s':failure['completed_at'],'clean_recovered_at_s':success['completed_at'] if success else None}
        transitions=json.loads((run/(line+'_transitions.json')).read_text())
        productive=next((t['time_s'] for t in transitions if success and t['time_s']>=success['completed_at']-1e-8 and t['machine']==machine and t['to'] in ('DOSE','RECEIVE','HEAT')),None)
        next_batch=f'{line}-{batch+1:06d}'
        product=next((i['queued_at'] for i in items if success and i['line']==line and i['queued_at']>success['completed_at'] and i['batch_lineage_kg'].get(next_batch,0.)>.01),None)
        entry.update(equipment_production_resumed_s=productive,next_batch_product_observed_s=product,next_batch_product_censored=product is None)
        recovery.append(entry)
    return {'fault_removed_s':removed,'observation_thresholds':{'temperature_k':.5,'water_pressure_pa':1000.,'waste_kg':.5},
        'first_observable_default_view_s':first_default,'first_observable_cip_augmented_view_s':first_augmented,
        'waste_capacity_reached_s':first_capacity,'resource_recovered_after_60s_dwell_s':resource_recovered,
        'accepted_retry_events':[e for e in events if e['event']=='cip_retry_request' and e['accepted']],
        'failed_attempt_recovery':recovery,'all_failed_equipment_resumed':bool(recovery) and all(r['equipment_production_resumed_s'] is not None for r in recovery),
        'scope':'Visibility thresholds are evaluator definitions, not detector alarms. Waste capacity is a binding constraint, not an overflow. Equipment resume, later-batch product and steady capacity are distinct; absent product is censored.'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--removed',type=float,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=label(a.run,a.baseline,a.removed)
    with a.output.open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()

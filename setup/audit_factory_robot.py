"""Full-prefix and native-oracle checks; no event-service/native credit mixing."""
import argparse
import json
from pathlib import Path
import math


def read(path):return json.loads(path.read_text())
def rows(path):return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def equal(a,b):
    if isinstance(a,bool) or isinstance(b,bool):return type(a)==type(b) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):
        return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=1e-9
    if isinstance(a,dict) and isinstance(b,dict):return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
    return a==b


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);p.add_argument('--control',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    n=a.native/'server';c=a.control
    native=read(a.native/'result.json');integrated=read(n/'integrated_result.json');control=read(c/'result.json')
    final=read(n/'plant_final/summary.json');cs=control['summary'];births=rows(n/'actor_events.jsonl');transactions=rows(n/'process_transactions.jsonl')
    checks={'native_harness_passed':native.get('passed') is True,'physical_oracles':integrated['passed'],
        'actual_fmu_backend':integrated.get('backend','').startswith('OpenModelica FactoryNetwork'),
        'control_complete':control['completed'],'prefix_metadata_equal':control['prefix_equal'],
        'full_prefix_records_equal':all(equal(rows(n/'plant_warmup'/(f+'.jsonl')),rows(c/'warmup'/(f+'.jsonl'))) for f in ('trace','cip_cycles','jobs')),
        'physical_initial_stocks_equal':all(equal(read(n/'plant_warmup/final_physical_state.json')[k],read(c/'warmup/final_physical_state.json')[k]) for k in ('modelica','lines','cip','cip_buffer')),
        'matched_end_time':abs(final['seconds']-cs['seconds'])<1e-9,
        'no_control_delivery_credit':control['window_delivery_count']==0,
        'native_new_deliveries':integrated['physical_deliveries']==integrated['expected_jobs']>=2,
        'transaction_order':all(r['request']['sequence']==i+1 and r['response']['sequence']==i+1 and r['response']['ok'] for i,r in enumerate(transactions)),
        'control_conservation':max(cs['balance']['relative'])<1e-6 and cs['custody_valid'],
        'actor_lifecycle_count':len([r for r in births if r['event']=='actor_spawn'])==integrated['physical_deliveries']+int(integrated['active_job'] is not None),
        'job_protocol_idempotence':native.get('wrong_job_rejected') is True and native.get('duplicate_ack_checked') is True}
    ns=rows(n/'plant_final/trace.jsonl')[-1];ct=rows(c/'final/trace.jsonl')[-1]
    produced_delta=sum(ns[l]['produced_kg']-ct[l]['produced_kg'] for l in ('A','B'))
    queue_delta=ct['queue']-ns['queue']
    checks['downstream_to_production_effect']=abs(produced_delta)>.01 or queue_delta!=0
    recoveries=native.get('recovered_failures',[])
    if read(n/'coupling_config.json').get('recover_infeed'):
        repairs=[r for r in rows(n/'cell_events.jsonl') if r.get('event')=='operator_infeed_repair']
        checks['detected_repaired_and_delivered']=bool(recoveries and repairs and native.get('recovery_sequence_completed') and all(r['input_recovered_at_s']>r['time_s'] for r in recoveries))
        checks['repair_kept_actor']=all(r['position_unchanged'] and r['job_id']==recoveries[0]['job_id'] for r in repairs)
        checks['repair_wake_activity_verified']=bool(repairs) and all(r.get('sleeping_before') is True and r.get('sleeping_after') is False and
            r.get('position_before')==r.get('position_after') and 'position_before' in r for r in repairs)
        history=rows(n/'part_trace.jsonl');speed=abs(read(n/'resolved_cell_config.json')['conveyor']['speed_m_s'])
        continuous=True
        for repair in repairs:
            window=[r for r in history if abs(r['global_time_s']-repair['global_time_s'])<=.5]
            continuous &= len(window)>=3 and all(r['job_id']==repair['job_id'] and r['generation']==1 for r in window)
            for before,after in zip(window,window[1:]):
                distance=math.dist(before['part_position'],after['part_position'])
                continuous &= distance<=1.2*speed*(after['global_time_s']-before['global_time_s'])+.005
        checks['repair_position_continuity']=bool(repairs and continuous)
    report={'passed':all(checks.values()),'checks':checks,'metrics':{'native_delivery_count':integrated['physical_deliveries'],
        'native_shipped_kg':integrated['physical_shipped_kg'],'prefix_service_jobs_excluded':integrated['prefix']['event_service_jobs'],
        'window_s':final['seconds']-integrated['prefix']['plant_time_s'],'production_difference_kg':produced_delta,'queue_difference_items':queue_delta,
        'clock_lag_max_s':integrated['clock_lag_max_s'],'plant_balance':integrated['plant_balance'],'recovered_failures':recoveries},
        'scope':'Actual native rigid-payload task window and matched FMU hold control; no sustained native capacity or empirical cleaning claim.'}
    with a.output.open('x') as stream:json.dump(report,stream,indent=2)
    print(json.dumps(report,indent=2));return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())

"""Independent base inventory/custody audit and matched causal/recovery labels."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
ROOT = Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.processnet.experiment import EffectTracker


def rows(path): return [json.loads(x) for x in path.read_text().splitlines()]


def audit_run(path,criteria,normal):
    result=json.loads((path/'result.json').read_text());summary=result.get('summary',{})
    trace=rows(path/'trace.jsonl');physical=json.loads((path/'final_state.json').read_text())
    p=physical['modelica'];b=summary['balance']
    inventory=sum((np.array(x).sum(axis=0)[:3] for x in physical['lines'].values()),start=np.array(physical['downstream'])[:3])
    inventory += [p['waterMass']+p['hotM']+p['coldM'],0,p['waterE']+p['hotE']+p['coldE']]
    expected=np.array(b['initial'])+np.array(b['incoming'])-np.array(b['outgoing'])
    expected[2]+=b['modelica_boundary_j']+b['process_ambient_j']
    limits=[criteria['relative_mass_max'],criteria['relative_tracer_max'],criteria['relative_energy_max']]
    items=rows(path/'items.jsonl');jobs=rows(path/'jobs.jsonl')
    completed=[i for j in jobs for i in j['items']]
    item_ids={i['id'] for i in items}
    indexed={i['id']:i for i in items}
    checks={'completed':result['completed'],'balance_all_samples':all(np.all(np.array(r['relative_balance'])<=limits) for r in trace),
            'final_balance':bool(np.all(np.array(b['relative'])<=limits)),
            'independent_inventory':bool(np.allclose(inventory,b['inventory'],rtol=0,atol=1e-6)),
            'independent_residual':bool(np.allclose(inventory-expected,b['residual'],rtol=0,atol=1e-6)),
            'nonnegative':summary['minimum_mass_kg']>=criteria['minimum_mass_kg'],
            'unique_custody':summary['custody_valid'] and len(completed)==len(set(completed)) and set(completed)<=item_ids,
            'causal_delivery':all(indexed[i]['queued_at']<=j['started_at']<=j['completed_at'] for j in jobs for i in j['items']),
            'finite_downstream':max(r['queue'] for r in trace)<=12}
    if normal:
        checks.update(good_production=summary['shipped_kg']>=criteria['normal_good_shipped_kg_min'],
            zero_reject=summary['rejected_kg']<=criteria['normal_rejected_kg_max'],
            no_trips=not any(v['latched'] for r in trace for v in r['protection'].values()),
            phase_coverage=all(all('B:'+phase in summary['line_coverage'][line] for phase in criteria['required_reactor_phases']) for line in ('A','B')))
        for signal,bounds in [('waterLevel','normal_water_level_m'),('hotT','normal_hot_temperature_c'),('coldT','normal_cold_temperature_c')]:
            offset=0 if signal=='waterLevel' else 273.15
            checks[signal+'_domain']=all(criteria[bounds][0]<=r['physical'][signal]-offset<=criteria[bounds][1] for r in trace)
    return {'passed':all(checks.values()),'checks':checks,'shipped_kg':summary['shipped_kg'],
            'rejected_kg':summary['rejected_kg'],'seconds':summary['seconds'],'wall_s':result['wall_s'],
            'max_residual':summary['maximum_residual_sampled']}


def compare_effect(base_path,changed_path,criteria,out):
    baseline={r['time_s']:r for r in rows(base_path/'trace.jsonl')}
    changed=rows(changed_path/'trace.jsonl')
    changed_by_time={r['time_s']:r for r in changed}
    spec=json.loads((changed_path/'manifest.json').read_text())['campaign']
    changes=[c for c in spec['changes'] if c['kind'] in ('attack','fault')]
    start=min(c['start_s'] for c in changes);end=max(c['end_s'] for c in changes)
    tracker=EffectTracker(criteria['resource_recovery_dwell_s'],criteria['production_recovery_dwell_s'])
    tracker.update(0.,start==0,False,False,True,False)
    labels=[];prefix_error=0.;max_temp_delta=0.;max_production_deficit=0.
    for row in changed:
        t=row['time_s'];base=baseline[t];a=row['physical'];b=base['physical']
        if t<start:prefix_error=max(prefix_error,max(abs(a[k]-b[k]) for k in a))
        # Visibility uses only this scenario's released observation projection.
        visible=any(abs(row['attacker_view'][k]-base['attacker_view'][k])>
            (criteria['observable_pressure_delta_pa'] if k=='waterP' else .005 if k=='waterLevel' else criteria['observable_temperature_delta_k'])
            for k in row['attacker_view'])
        max_temp_delta=max(max_temp_delta,abs(a['hotT']-b['hotT']))
        deficit=base['shipped_kg']-row['shipped_kg'];max_production_deficit=max(max_production_deficit,deficit)
        violation=(row['rejected_kg']>base['rejected_kg']+.001 or a['waterLevel']<.15 or a['waterLevel']>1.35 or a['hotT']>361.15 or a['coldT']<278.15)
        resource_ok=(.2<=a['waterLevel']<=1.3 and 328.15<=a['hotT']<=356.15 and 288.15<=a['coldT']<=311.15 and
                     not any(v['latched'] for v in row['protection'].values()))
        earlier=changed_by_time.get(t-criteria['recovery_delivery_window_s'])
        # A recent real good delivery is required; cyclic phase equality is not.
        production_ok=resource_ok and earlier is not None and row['shipped_kg']-earlier['shipped_kg']>=1. and row['rejected_kg']<=base['rejected_kg']+.001
        active=any(c['start_s']<=t<c['end_s'] for c in changes)
        label=tracker.update(t,active,visible,violation,resource_ok,production_ok)
        labels.append({'time_s':t,**label,'good_product_shortfall_kg':deficit,
                       'protective_trip':any(v['latched'] for v in row['protection'].values())})
    out.mkdir(exist_ok=False)
    (out/'labels.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in labels))
    summary={'cause_start_s':start,'cause_end_s':end,'prefix_abs_error':prefix_error,
             'max_hot_temperature_delta_k':max_temp_delta,'max_good_product_shortfall_kg':max_production_deficit,
             'timing':tracker.summary(),'scope':'Matched simulator causal group; visibility from declared observation view. No individual attribution for overlapping interventions. Physical violations exclude ordinary HEAT/COOL excursions and production deficits are separately reported.'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2));return summary


def main():
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);a=p.parse_args()
    plan=json.loads((a.study/'plan.json').read_text());c=plan['criteria'];result={}
    for run in plan['runs']:
        path=a.study/run['id']
        if (path/'result.json').exists():result[run['id']]=audit_run(path,c,run['id'] in ('nominal','staggered_r2','planned_pause'))
    report={'runs':result,'all_runs_present':len(result)==len(plan['runs'])}
    report['passed']=report['all_runs_present'] and all(v['passed'] for v in result.values())
    (a.study/'audit_runs.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))


def final_audit(study):
    plan=json.loads((study/'plan.json').read_text());c=plan['criteria']
    runs={r['id']:audit_run(study/r['id'],c,r['id'] in ('nominal','staggered_r2','planned_pause')) for r in plan['runs']}
    base=rows(study/'nominal/trace.jsonl');fine=rows(study/'refinement/trace.jsonl')
    base_end=next(r for r in base if r['time_s']==fine[-1]['time_s'])
    product_delta=abs(base_end['shipped_kg']-fine[-1]['shipped_kg'])
    event_differences=[]
    first_cycles={}
    for line in ('A','B'):
        sequence=[]
        for run in ('nominal','refinement'):
            transitions=json.loads((study/run/(line+'_transitions.json')).read_text())
            first=[e for e in transitions if e['machine']=='b']
            # Through the first discharge/clean transition, before later accumulated drift.
            end=next(i for i,e in enumerate(first) if e['to']=='CLEAN')
            sequence.append(first[:end+1])
        same=[(e['from'],e['to']) for e in sequence[0]]==[(e['from'],e['to']) for e in sequence[1]]
        differences=[abs(x['time_s']-y['time_s']) for x,y in zip(*sequence)] if same else [float('inf')]
        event_differences+=differences;first_cycles[line]={'same_sequence':same,'max_difference_s':max(differences)}
    effect=compare_effect(study/'nominal',study/'source_loss',c,study/'source_loss_labels')
    delays={}
    for run in ('nominal','source_loss'):
        transition=json.loads((study/run/'B_transitions.json').read_text())
        enter=next(e['time_s'] for e in transition if e['machine']=='b' and e['to']=='HEAT')
        leave=next(e['time_s'] for e in transition if e['machine']=='b' and e['to']=='HOLD')
        delays[run]=leave-enter
    protection=rows(study/'sensor_protection/trace.jsonl')
    high=[r for r in protection if r['protection']['supply_high']['latched']]
    release=[r for r in protection if r['protection']['supply_high']['reset_accepted']]
    circuit=rows(study/'circuits_liquid/trace.jsonl');ref=rows(study/'circuits_refinement/trace.jsonl')
    ci={r['time_s']:r['outputs'] for r in circuit};ri={r['time_s']:r['outputs'] for r in ref}
    temp_delta=max(abs(ci[t][k]-ri[t][k]) for t in ci for k in ('hotT','coldT','waterT'))
    mass_delta=max(abs(ci[t][k]-ri[t][k]) for t in ci for k in ('hotM','coldM','waterMass'))
    response={k:(ci[119][k]-ci[239][k])/ci[119][k] for k in ('waterP','waterFlow[1]')}
    mechanisms={'production_refinement':product_delta<=c['refinement_shipped_absolute_kg_max'],
                'first_cycle_timing_refinement':max(event_differences)<=c['refinement_first_cycle_transition_s_max'],
                'circuit_refinement':temp_delta<=c['circuit_refinement_temperature_k_max'] and mass_delta<=c['circuit_refinement_mass_kg_max'],
                'pressure_flow_competition':all(v>=c['pressure_or_flow_response_fraction_min'] for v in response.values()),
                'matched_prefix':effect['prefix_abs_error']<=c['matched_prefix_abs_max'],
                'cross_line_source_effect':delays['source_loss']-delays['nominal']>=c['source_loss_B_heat_delay_s_min'],
                'independent_protection':bool(high) and all(r['controls']['level']['pv']==.1 for r in high if r['time_s']<600),
                'explicit_reset':bool(release) and min(r['time_s'] for r in release)>=900}
    result={'passed':all(v['passed'] for v in runs.values()) and all(mechanisms.values()),'runs':runs,
            'mechanisms':mechanisms,'refinement':{'product_delta_kg':product_delta,'first_cycles':first_cycles,
            'circuit_temperature_k':temp_delta,'circuit_mass_kg':mass_delta},'pressure_flow_response':response,
            'source_loss_B_heat_delay_s':delays['source_loss']-delays['nominal'],'source_loss_effect':effect,
            'scope':plan['scope'],'criteria':c}
    (study/'audit.json').write_text(json.dumps(result,indent=2));return result


if __name__=='__main__':main()

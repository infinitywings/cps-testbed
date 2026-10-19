"""Frozen CIP stage: independent inventory, custody and cleaning-control audit."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib,json,subprocess,sys
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]

def rows(path):return [json.loads(line) for line in path.read_text().splitlines()]

def audit(path,criteria):
    summary=json.loads((path/'summary.json').read_text());physical=json.loads((path/'final_physical_state.json').read_text());manifest=json.loads((path/'manifest.json').read_text())
    items={r['id']:r for r in rows(path/'items.jsonl')};jobs=rows(path/'jobs.jsonl');cycles=rows(path/'cip_cycles.jsonl');trace=rows(path/'trace.jsonl')
    active=physical['active_job']['items'] if physical['active_job'] else [];queued=physical['queue_ids'];completed=[i for j in jobs for i in j['items']]
    inventory=sum((np.array(v['inventory']).sum(axis=0)[:3] for v in physical['lines'].values()),start=np.zeros(3))
    inventory += [physical['hot_mass_kg']+physical['cold_mass_kg']+physical['water_kg'],physical['cip']['hot_tracer_kg']+physical['cip']['cold_tracer_kg'],physical['hot_energy_j']+physical['cold_energy_j']+physical['water_kg']*physical['cp']*physical['water_c']]
    inventory += sum((np.array(items[i]['packet'])[:3] for i in active+queued),start=np.array(physical['cip']['waste'])[:3].copy())
    inventory += sum((np.array(v)[:3] for v in physical['cip']['films'].values()),start=np.zeros(3))
    b=summary['balance'];expected=np.array(b['initial'])+b['incoming']-np.array(b['outgoing'])
    expected[2]+=b['heater_j']+b['chiller_electric_j']-b['rejected_heat_j']+b['ambient_j']
    limits=np.array([criteria['relative_mass_max'],criteria['relative_tracer_max'],criteria['relative_energy_max']])
    lineage=max((abs(sum(i['batch_lineage_kg'].values())-i['packet'][0]) for i in items.values()),default=0)
    production_window=[j for j in jobs if 14400<j['completed_at']<=28800]
    rate=sum(len(j['items']) for j in production_window)/4 if summary['seconds']>=28800 else None
    terminal_orders=sum(trace[-1][name]['orders'] for name in ('A','B'))
    concurrency=sum(bool(r['cip']['active_cycle']) and any(r[n]['phases'][1] in ('HEAT','HOLD','COOL') for n in ('A','B')) for r in trace)
    checks={
        'physical_balance':bool(np.all(np.array(b['relative'])<=limits)) and all(np.all(np.array(r['relative_balance'])<=limits) for r in trace),
        'independent_inventory':bool(np.allclose(inventory,b['inventory'],rtol=0,atol=1e-6)),
        'independent_residual':bool(np.allclose(inventory-expected,b['residual'],rtol=0,atol=1e-6)),
        'unique_custody':len(queued+active+completed)==len(set(queued+active+completed)) and set(queued+active+completed)==set(items),
        'causal_item_timing':all(all(items[i]['queued_at']<=j['started_at']<=j['completed_at'] for i in j['items']) for j in jobs),
        'lineage':lineage<=criteria['lineage_error_kg_max'],
        'finite_waste':all(-1e-8<=r['cip']['waste_kg']<=manifest['resolved_cip']['waste_capacity_kg']+1e-8 for r in trace),
        'unique_clean_cycles':len({c['id'] for c in cycles})==len(cycles),
        'exclusive_cleaning':all(b['started_at']>=a['completed_at'] for a,b in zip(cycles,cycles[1:])),
        'finite_and_nonnegative':bool(np.isfinite(inventory).all()) and summary['minimum_mass_kg']>=-1e-9,
        'good_production':summary['shipped_kg']>0 and summary['rejected_kg']<1e-8
    }
    case=manifest['case'];c=summary['cip']
    if case=='nominal':
        checks.update(normal_cleaning=c['failed']==0 and c['false_clean_completions']==0 and c['completed']>=criteria['nominal_clean_completions_min'],
                      sustained_demand=rate>=criteria['nominal_containers_per_h_min'],bounded_orders=terminal_orders<=criteria['nominal_terminal_orders_max'],
                      physical_resources=c['water_in_kg']>0 and c['heat_j']>0,concurrent_production=concurrency>0)
    elif case=='short_clean':checks['residue_negative_control']=c['false_clean_completions']>0 and any(x['control_success'] and not x['true_clean'] for x in cycles)
    elif case=='waste_closed':checks['effluent_negative_control']=c['failed']>0 and c['waste_full_s']>0
    elif case=='cip_heat_off':checks['heat_negative_control']=c['failed']>0 and c['heat_j']==0
    first=cycles[0]['completed_at']-cycles[0]['started_at'] if cycles else None
    return {'passed':all(checks.values()),'checks':checks,'shipped_kg':summary['shipped_kg'],'relative_balance':b['relative'],'lineage_max_error_kg':lineage,
            'containers_per_h_hours4to8':rate,'terminal_orders':terminal_orders,'clean_completions':c['completed'],'clean_failures':c['failed'],'proxy_false_clean_completions':c['false_clean_completions'],
            'first_cycle_s':first,'water_in_kg':c['water_in_kg'],'heat_j':c['heat_j'],'recovered_kg':c['recovered_kg'],'concurrent_samples':concurrency}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--audit-only',action='store_true');args=parser.parse_args();out=args.output.resolve()
    if not args.audit_only:
        out.mkdir(parents=True,exist_ok=False)
        plan=json.loads((ROOT/'configs/scenarios/plantwide_cip_qualification_v1.json').read_text())
        files=list((ROOT/'sim/plantwide').glob('*.py'))+list((ROOT/'sim/batchline').glob('*.py'))+[ROOT/'configs/scenarios'/n for n in ('batchline_v1.json','plantwide_runtime_v1.json','plantwide_cip_v1.json')]+[Path(__file__)]
        plan['source_hashes']={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files};plan['frozen_at']=datetime.now(timezone.utc).isoformat()
        (out/'plan.json').write_text(json.dumps(plan,indent=2))
        def execute(run):
            assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest for name,digest in plan['source_hashes'].items()),'Frozen source changed'
            cmd=[sys.executable,'-m','sim.plantwide.cip_run','--output',str(out/run['id']),'--hours',str(run['hours']),'--seed',str(run['seed']),'--case',run['case']]
            with (out/(run['id']+'.log')).open('w') as stream:r=subprocess.run(cmd,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
            if r.returncode:raise RuntimeError(f"CIP run failed: {run['id']}")
            return run['id'],audit(out/run['id'],plan['criteria'])
        with ThreadPoolExecutor(max_workers=2) as pool:
            for future in as_completed([pool.submit(execute,r) for r in plan['runs']]):
                name,result=future.result();print(json.dumps({'run':name,'audit':result}),flush=True)
    plan=json.loads((out/'plan.json').read_text());findings={r['id']:audit(out/r['id'],plan['criteria']) for r in plan['runs']}
    baseline=findings['nominal_200']['first_cycle_s'];effects={}
    for case in ('heat_half_200','water_low_200'):
        result=findings[case];delta=result['first_cycle_s']-baseline if result['first_cycle_s'] is not None else None
        effects[case]={'first_cycle_delay_s':delta,'passed':result['clean_failures']>0 or delta is not None and delta>=plan['criteria']['resource_first_cycle_delay_s_min']}
    result={'passed':all(v['passed'] for v in findings.values()) and all(v['passed'] for v in effects.values()),'runs':findings,'resource_effects':effects,'physical_validation_claim':False}
    (out/'audit.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='runs'},indent=2));return 0 if result['passed'] else 1

if __name__=='__main__':sys.exit(main())

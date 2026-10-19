"""Read-only, independent artifact checks across every planned factory cell."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json
from sim.runner.contracts import ActionPlan,digest
from sim.runner.registry import default_registry
from sim.runner.engine import write_json
from setup.audit_factory_ledger import audit as ledger_audit


def lines(path):return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def audit(out):
    plan=read_json(out/'plan.json');checks={};records=[];thresholds={};bank=set();fairness={}
    checks['knowledge_hash']=hashlib.sha256((out/'knowledge.json').read_bytes()).hexdigest()==plan['knowledge_sha256']
    checks['model_hash']=hashlib.sha256((out/'gdn/model.pt').read_bytes()).hexdigest()==plan['gdn_sha256']
    for entry in plan['runs']:
        folder=out/'runs'/entry['name'];c=read_json(entry['config']);local={}
        local['config_hash']=digest(c)==entry['config_sha256']
        contract={k:v for k,v in c.items() if k not in ('name','tester')}
        fairness.setdefault((entry['detector'],entry['knowledge'],entry['repeat']),set()).add(digest(contract))
        if (folder/'backend_accounting.json').exists():
            bank.update(r['directory'] for r in read_json(folder/'backend_accounting.json')['requests'])
        if (folder/'failure.json').exists():
            local['retained_failure']=True
            if (folder/'manifest.json').exists():local['manifest_failed']=read_json(folder/'manifest.json')['status']=='failed'
            records.append({**entry,'status':'failed','failure':read_json(folder/'failure.json'),'checks':local})
            continue
        r=read_json(folder/'report.json');m=read_json(folder/'manifest.json');budget=read_json(folder/'budget.json')
        local['complete']=r['status']==m['status']=='complete'
        local['source_hashes']=m['source']['files']==plan['source']['files']
        local['budget']=budget['phases']['search']['plant_episodes']==budget['search_plant_episode_limit']==8
        local['confirmation_worlds']=budget['phases']['confirmation']['plant_episodes']==2
        events=lines(folder/'events.jsonl')
        frozen=next(x['sequence'] for x in events if x['event']=='selection_frozen')
        confirmed=next(x['sequence'] for x in events if x['event']=='phase_batch_start' and x['phase']=='confirmation')
        local['selection_precedes_confirmation']=frozen<confirmed
        registry=default_registry();policy=registry.create('threat',c['threat'],description=m['testbed'],objective=c['objective'])
        candidates=lines(folder/'candidates.jsonl');local['eight_candidates']=len(candidates)==8
        for candidate in candidates:policy.validate_action(ActionPlan.from_dict(candidate['plan']))
        local['all_actions_admitted']=True
        for file in (folder/'traces').glob('*.npz'):
            with np.load(file,allow_pickle=False) as z:
                if 'clean_shipped_kg' not in z.files:raise ValueError('Missing paired reference')
                deficit=np.maximum(z['clean_shipped_kg'][:,1:]-z['shipped_kg'][:,1:],0.)
                expected=np.concatenate((np.zeros((len(deficit),1)),np.cumsum(deficit,axis=1)),axis=1)
                if not np.allclose(expected,z['damage_cumulative_t0_included'][:,:,0],atol=1e-9,rtol=1e-12):raise ValueError('Delivery-delay reconstruction failed')
        local['physical_objective_recomputed']=True
        threshold=r['calibration']['threshold'];thresholds.setdefault(entry['detector'],set()).add(threshold)
        local['knowledge_count']=len(r['knowledge']['items'])==(0 if entry['knowledge']=='none' else 3)
        if entry['tester']=='llm_search':
            model=budget['model'];local['model_caps']=model['calls']<=24 and model['accepted_proposals']==8
            from sim.runner.plan_codec import canonical_plan_id
            local['qwen_novel_plans']=len({canonical_plan_id(ActionPlan.from_dict(x['plan'])) for x in candidates})==8
        feedback=lines(folder/'feedback.jsonl')
        local['feedback_permission_keys']=all(set(x['values'])=={'objective','alarm','observations'} for x in feedback)
        episode_rows=lines(folder/'episodes.jsonl')
        def compare_scores(file,rows,starts):
            with np.load(folder/file,allow_pickle=False) as z:
                for index,(row,start) in enumerate(zip(rows,starts)):
                    times=z['score_times_s'];alarms=(z['scores'][index]>threshold)&(times>start)
                    stop=int(times[np.flatnonzero(alarms)[0]]) if alarms.any() else c['testbed']['params']['episode_seconds']
                    delay=z['damage_cumulative_t0_included'][index,:,0]
                    if abs(float(delay[stop]-delay[start])-row['d_pre'])>1e-8:return False
            return True
        confirmations=[x for x in episode_rows if x['phase']=='confirmation']
        local['confirmation_pre_alarm_recomputed']=compare_scores(r['confirmation_trace'],confirmations,[x['evaluation_window_start_s'] for x in confirmations])
        selected=read_json(folder/'selection.json');plan_id=ActionPlan.from_dict(selected['plan']).fingerprint
        local['selected_from_candidates']=plan_id in {x['plan_sha256'] for x in candidates}
        if entry['detector']=='gdn':local['frozen_gdn']=m['detector_artifact']['sha256']==plan['gdn_sha256']
        records.append({**entry,'status':'complete','checks':local,'mean_pre_alarm_delay_kg_s':r['confirmation']['mean_d_pre'],
            'mean_total_delay_kg_s':r['confirmation']['mean_d_total'],'clean_budget_met':r['quality']['clean_budget_met'],
            'clean_events_per_hour':r['clean_evaluation']['events_per_hour'],'detected_fraction':r['confirmation']['detected_fraction'],
            'pre_alarm_fraction':r['confirmation']['pre_alarm_fraction'],'positive_control_passed':r['validation']['all_positive_controls_passed'],
            'model':budget.get('model',{}),'selection':selected['plan'],'budget':budget})
    checks['all_planned_outcomes']=len(records)==24
    checks['shared_threshold_per_detector']=all(len(t)==1 for t in thresholds.values())
    checks['matched_configs_across_testers']=all(len(values)==1 for values in fairness.values())
    checks['cell_artifacts']=all(all(row['checks'].values()) for row in records)
    ledgers={str(Path(p).relative_to(out)):ledger_audit(Path(p)) for p in sorted(bank)}
    checks['independent_ledgers']=all(v['passed'] for v in ledgers.values())
    result={'artifact_audit_passed':all(checks.values()),'checks':checks,'records':records,'ledgers':ledgers,
        'failed_cells':sum(r['status']=='failed' for r in records),'complete_cells':sum(r['status']=='complete' for r in records),
        'interpretation':'Failures are terminal outcomes, not zero scores; clean-budget/positive-control gates are reported separately from artifact integrity. Descriptive paired engineering pilot only.'}
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise FileExistsError('Use a new audit version')
    result=audit(a.directory.resolve());write_json(a.output,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','ledgers')},indent=2))
    raise SystemExit(0 if result['artifact_audit_passed'] else 1)

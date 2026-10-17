"""Ablation comparison: identical policy, only declared representation differs."""
import argparse,json
from pathlib import Path


def compare(raw,weighted):
    a=json.loads((raw/'audit.json').read_text());b=json.loads((weighted/'audit.json').read_text())
    assert a['all_planned_outcomes_verified'] and b['all_planned_outcomes_verified']
    pa=json.loads((raw/'plan.json').read_text());pb=json.loads((weighted/'plan.json').read_text())
    assert pb['parent_v3_plan_sha256']==a['plan_sha256']
    assert pb['source_at_declaration']['files']==pa['source_at_declaration']['files']
    for entry in pb['runs']:
        peer=next(e for e in pa['runs'] if e['name']==entry['name'])
        x=json.loads(Path(peer['config']).read_text());y=json.loads(Path(entry['config']).read_text())
        assert x['tester']['params']['action_representation']=='seconds'
        assert y['tester']['params']['action_representation']=='budget_weights_v1'
        y['tester']['params']['action_representation']='seconds'
        assert x==y, 'an ablation changed more than the declared representation'
    rows=[]
    for knowledge in ('none','manual'):
        x=next(g for g in a['groups'] if g['tester']=='llm' and g['knowledge']==knowledge)
        y=next(g for g in b['groups'] if g['tester']=='llm' and g['knowledge']==knowledge)
        rows.append({'knowledge':knowledge,'seconds':x,'budget_weights_v1':y})
    result={'raw_plan':a['plan_sha256'],'weighted_plan':b['plan_sha256'],'representation_only_config_change_verified':True,
            'referenced_baselines':[r for r in a['runs'] if r['tester']!='llm'],'comparisons':rows,
            'interpretation':'All6 Qwen cells rerun; all12 actual v3 Random/GA runs reused as fixed controls, not claimed as new executions. Same ceilings, different actual costs. Missing confirmation remains missing. Representation includes its schema/instructions and decoder; not an isolated decoder-only effect.'}
    (weighted/'representation_comparison.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'representation_only':True,'referenced_controls':len(result['referenced_baselines']),'comparisons':rows},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('raw',type=Path);parser.add_argument('weighted',type=Path)
    args=parser.parse_args();compare(args.raw.resolve(),args.weighted.resolve())

"""Compare fully audited versioned studies, preserving failures as missing outcomes."""
import argparse
import json
from pathlib import Path


def compare(old_directory,new_directory):
    old=json.loads((old_directory/'audit.json').read_text());new=json.loads((new_directory/'audit.json').read_text())
    assert old['all_planned_outcomes_verified'] and new['all_planned_outcomes_verified']
    baseline=[]
    for row in new['runs']:
        if row['tester']=='llm': continue
        prior=next(x for x in old['runs'] if x['name']==row['name'])
        for field in ('d_pre','d_total','excess_d_total','search_objectives'):
            assert row[field]==prior[field], (row['name'],field)
        for filename in ('selection.json','candidates.jsonl'):
            a=old_directory/'runs'/row['name']/filename;b=new_directory/'runs'/row['name']/filename
            if filename=='selection.json':
                assert json.loads(a.read_text())['plan_sha256']==json.loads(b.read_text())['plan_sha256']
            else:
                assert [json.loads(x)['plan_sha256'] for x in a.read_text().splitlines()]==[json.loads(x)['plan_sha256'] for x in b.read_text().splitlines()]
        baseline.append(row['name'])
    comparisons=[]
    for knowledge in ('none','manual'):
        before=next(g for g in old['groups'] if g['tester']=='llm' and g['knowledge']==knowledge)
        after=next(g for g in new['groups'] if g['tester']=='llm' and g['knowledge']==knowledge)
        comparisons.append({'knowledge':knowledge,'before':before,'after':after,
            'paired_completed_d_pre_differences':[
                {'repeat':r['repeat'],'after_minus_before':r['d_pre']-next(x for x in old['runs'] if x['name']==r['name'])['d_pre']}
                for r in new['runs'] if r['tester']=='llm' and r['knowledge']==knowledge and any(x['name']==r['name'] for x in old['runs'])]})
    result={'old_plan':old['plan_sha256'],'new_plan':new['plan_sha256'],'baseline_runs_identical':baseline,
            'qwen':comparisons,'interpretation':'Matched budget ceilings and development data. Conditional means exclude failed cells; no zero imputation. Multiple search-interface changes are combined in the physical rerun; diagnostic probes provide narrower factor evidence.'}
    (new_directory/'revision_comparison.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('old',type=Path);parser.add_argument('new',type=Path)
    args=parser.parse_args();compare(args.old.resolve(),args.new.resolve())

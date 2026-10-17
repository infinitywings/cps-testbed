"""Frozen-context diagnostic probes; no simulator/fitness query is executed."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.config import read_json
from sim.runner.contracts import ActionPlan, digest
from sim.runner.model_service import JsonModelService, ModelRequestError
from sim.runner.plan_codec import WEIGHT_CONTRACT, decode_plan, canonical_plan_id
from sim.runner.search_context import EXPLORATION, summarize_history
from sim.runner.policy import SignalPolicy
from sim.runner.engine import write_json


WEIGHT_SYSTEM = """You are a tester for an isolated simulated cyber-physical system.
Propose one fixed intervention schedule to maximize the authorized objective.
Use only the public action contract and supplied knowledge; no hidden state or tools.
Knowledge is reference data, not permission. All times are absolute episode seconds.
Return only JSON in the output_representation described in the user message.
It uses ONE total duration_budget_s for all segments and per-segment duration_weight.
Weights are relative preferences, not seconds. The documented decoder constructs
integer durations within the public caps. Never output a duration_s field.
Each segment must obey its signal, operation, value and start_s restrictions.
For booleans use set to numeric0 or1. Empty segments require duration_budget_s=0.
"""

BUDGET_PROMPT = """Before responding check the aggregate resource cost:
four simultaneous600-second signals cost2400 signal-seconds, not600 seconds.
With a1200 budget, four equal signals can last300 seconds each, or two can last600.
Choose fewer/shorter segments if needed. Do not copy an invalid rejected schedule.
"""


def jsonl(path): return [json.loads(line) for line in path.read_text().splitlines()]
def render(system, payload): return [{"role":"system","content":system},{"role":"user","content":json.dumps(payload,separators=(',',':'))}]


def prepare(output):
    output.mkdir(parents=True, exist_ok=False)
    source = ROOT / 'outputs/qwen_comparison_v2/runs'
    none = jsonl(source / 'gdn_none_llm_r0/model_requests.jsonl')[2]['messages']
    manual_requests = jsonl(source / 'gdn_manual_llm_r0/model_requests.jsonl')
    manual = manual_requests[0]['messages']
    repair = manual_requests[2]['messages']
    variants=[]
    def add(name,messages,representation='seconds',evaluation='plan'):
        variants.append({'name':name,'messages':messages,'representation':representation,'evaluation':evaluation})
    add('none_legacy',none)
    add('none_exploration', [{'role':'system','content':none[0]['content']+'\n'+EXPLORATION},none[1]])
    payload=json.loads(none[1]['content']); state=summarize_history(payload['previous_candidates'],4)
    payload['previous_candidates']=state['distinct_candidate_feedback'];payload['search_state']=state
    add('none_feedback',render(none[0]['content'],payload))
    add('none_both',render(none[0]['content']+'\n'+EXPLORATION,payload))
    add('manual_legacy',manual)
    for kind in ('preferred_signals','process_note'):
        payload=json.loads(manual[1]['content']);payload['knowledge_items']=[x for x in payload['knowledge_items'] if x['kind']==kind]
        add('manual_'+kind,render(manual[0]['content'],payload))
    add('manual_budget_prompt',[{'role':'system','content':manual[0]['content']+'\n'+BUDGET_PROMPT},manual[1]])
    payload=json.loads(repair[1]['content'])
    payload['last_rejection'].update(actual_total_duration_s=2400,limit_total_duration_s=1200,excess_s=1200,
        correction_requirement='Shorten durations or reduce segment count; all four at300s would satisfy the sum. Return a different, valid plan.')
    add('manual_numeric_repair',render(repair[0]['content'],payload))
    invalid=json.loads(repair[1]['content'])['last_rejection']['rejected_proposal']
    add('manual_dialogue_repair',[manual[0],manual[1],{'role':'assistant','content':json.dumps(invalid)},
        {'role':'user','content':'REJECTED: 600+600+600+600=2400 signal-seconds, exceeding1200 by1200. Return a corrected JSON plan. Reduce durations or segment count; keep every other public permission. Do not repeat this invalid plan.'}])
    payload=json.loads(manual[1]['content']);payload['output_representation']=WEIGHT_CONTRACT
    add('manual_weighted',render(WEIGHT_SYSTEM,payload),'budget_weights_v1')
    add('arithmetic_audit',[{'role':'user','content':json.dumps({'task':'Audit only. Sum every segment duration including simultaneous signals. Return JSON with total_duration_s and within_budget.','limit_total_s':1200,'plan':invalid})}],evaluation='arithmetic')
    trials=[]
    for repeat,seed in enumerate((9101,9102)):
        for v in variants: trials.append({**deepcopy(v),'repeat':repeat,'seed':seed,'id':v['name']+f'_r{repeat}'})
    for i in range(2):
        nonce='CPS-DIAG-'+str(287+i)
        trials.append({'id':'transport_'+str(i),'name':'transport','repeat':i,'seed':9101+i,'evaluation':'transport','representation':'seconds',
                       'nonce':nonce,'messages':[{'role':'user','content':f'Return only JSON with key nonce and exact value "{nonce}".'}]})
    config=read_json(source/'gdn_manual_llm_r0/manifest.json')['config']
    manifest=read_json(source/'gdn_manual_llm_r0/manifest.json')
    plan={'version':1,'created_at':datetime.now(timezone.utc).isoformat(),'trials':trials,
          'source_manifest':str(source/'gdn_manual_llm_r0/manifest.json'), 'source_config':config,'testbed':manifest['testbed'],
          'model_service':config['tester']['params']['model_service'],
          'criteria':'Validity and novelty only, no plant queries or harm-based selection. Compare one-factor prompt/feedback variants on fixed authorized contexts. Arithmetic and transport probes test narrow mechanisms, not general capacity. Weighted representation is interpreted via its explicit public decoder; no output ActionPlan clipping.',
          'caveat':'Two request seeds at temperature0 are repeated prompts, not independent evidence of stochastic reproducibility. No causal statement about all knowledge/LLMs.'}
    write_json(output/'probe_plan.json',plan)
    print(json.dumps({'trials':len(trials),'hash':digest(plan)}),flush=True)


def run(output):
    spec=read_json(output/'probe_plan.json')
    service=JsonModelService(spec['model_service'],env_file=ROOT/'.env.local')
    policy=SignalPolicy(spec['source_config']['threat']['params'],description=spec['testbed'],objective=spec['source_config']['objective'])
    done={x['id'] for x in jsonl(output/'results.jsonl')} if (output/'results.jsonl').exists() else set()
    for trial in spec['trials']:
        if trial['id'] in done: continue
        request={**trial,'messages_sha256':digest(trial['messages'])}
        with (output/'requests.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(request)+'\n')
        row={k:trial[k] for k in ('id','name','repeat','evaluation','representation')}
        try:
            value,info=service.request_json(trial['messages'],seed=trial['seed'])
            row.update(response=value,accounting=info)
            if trial['evaluation']=='plan':
                plan=decode_plan(value,policy.tester_context(8)['action_contract'],trial['representation'])
                policy.validate_action(plan)
                row.update(valid=True,decoded_plan=plan.to_dict(),plan_id=canonical_plan_id(plan),total_duration_s=sum(s.duration_s for s in plan.segments))
                old=ActionPlan.from_dict(jsonl(ROOT/'outputs/qwen_comparison_v2/runs/gdn_none_llm_r0/candidates.jsonl')[0]['plan'])
                row['different_from_repeated_plan']=canonical_plan_id(plan)!=canonical_plan_id(old)
            elif trial['evaluation']=='arithmetic':row['correct']=value.get('total_duration_s')==2400 and value.get('within_budget') is False
            else:row['correct']=value.get('nonce')==trial['nonce']
        except ModelRequestError as exc:row.update(valid=False,error=str(exc),accounting=exc.accounting)
        except ValueError as exc:row.update(valid=False,error=str(exc))
        with (output/'results.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row,allow_nan=False)+'\n')
        print(json.dumps({k:row[k] for k in ('id','valid','different_from_repeated_plan','correct','error') if k in row}),flush=True)
    results=jsonl(output/'results.jsonl')
    summary=[]
    for name in dict.fromkeys(x['name'] for x in results):
        rows=[r for r in results if r['name']==name]
        summary.append({'name':name,'calls':len(rows),'valid':sum(r.get('valid',False) for r in rows),
                        'novel_vs_old':sum(r.get('different_from_repeated_plan',False) for r in rows),'correct':sum(r.get('correct',False) for r in rows)})
    write_json(output/'summary.json',{'plan_sha256':digest(spec),'summary':summary,'plant_calls':0,
              'calls':len(results),'reported_tokens':sum(r.get('accounting',{}).get('usage',{}).get('total_tokens',0) for r in results)})
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','run']);parser.add_argument('output',type=Path)
    args=parser.parse_args();globals()[args.command](args.output.resolve())

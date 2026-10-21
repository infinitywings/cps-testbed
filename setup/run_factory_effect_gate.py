"""Predeclared v2 effect controls. Source-locked, resumable only at complete receipts.

Run each named stage once in a new output root. Worker failures remain terminal.
This command never trains a detector or starts the comparative search.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time
import traceback
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.adapters.factory import FactoryAdapter,close_pools
from sim.runner.config import read_json
from sim.runner.contracts import ActionPlan,Segment,digest
from sim.runner.engine import write_json,source_manifest
from sim.runner.factory_effects import EFFECT_CONTRACT,paired_effects
from sim.runner.policy import SignalPolicy
from setup.audit_factory_ledger import audit as audit_ledger
from setup.audit_factory_effect_gate import audit as audit_effects

def controls(onset=3600,duration=600):
    result=[{'name':'clean','profile':'process','role':'negative','plan':ActionPlan().to_dict()}]
    for name,signal,value,profile,role in [
        ('nominal_setpoint','sp.hot_temperature',75.,'process','negative'),
        ('shared_cooling','command.coldSource',0.,'process','positive_delivery'),
        ('shared_heating','command.hotSource',0.,'process','characterize'),
        ('phase_heating','command.hotValves[3]',0.,'process','positive_phase'),
        ('cip_heating','command.hotValves[4]',0.,'process','characterize'),
        ('direct_stop','service.enable',0.,'stop','positive_delivery')]:
        result.append({'name':name,'profile':profile,'role':role,
            'plan':ActionPlan((Segment(signal,'set',value,onset,duration),)).to_dict()})
    return result

def prepare(out):
    out.mkdir(parents=True,exist_ok=False)
    profiles={name:read_json(ROOT/'configs/runner/threats'/file) for name,file in
        [('process','factory_process_v2.json'),('stop','factory_stop_control_v2.json')]}
    spec={'episode_seconds':6000,'warmup_seconds':3600,'phase_start_s':3000.,'dt':.1,'noise_scale':.25,
          'fmu':str(ROOT/'outputs/processnet_factory_me_dev_v1/ProcessNet.fmu'),
          'fmu_sha256':'a3878f7caeda7558b8ce4b060b418fd48252b3a167bb35fab93afd4299aaa418',
          'cache_directory':str(out/'bank'),'workers':4}
    bed=FactoryAdapter(spec)
    policies={k:SignalPolicy(p,description=bed.describe(),objective='damage_before_alarm') for k,p in profiles.items()}
    cases=controls()
    for c in cases:policies[c['profile']].validate_action(ActionPlan.from_dict(c['plan']))
    manifest={'version':2,'testbed':spec,'backend_id':bed.info['backend_id'],'seeds':[81100,81101],
        'profiles':profiles,'controls':cases,'effect_contract':EFFECT_CONTRACT,'source':source_manifest(),
        'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'auditor_sha256':hashlib.sha256((ROOT/'setup/audit_factory_effect_gate.py').read_bytes()).hexdigest(),
        'criteria':{'delay_floor_kg_s':1.,'nominal_absolute_max':1e-8,'replay_atol':1e-8,'replay_rtol':1e-10},
        'scope':'development gate only; event-service; no detector/search outcome data',
        'failure_policy':'failed cases are terminal; amendments require new version; completed receipts may be verified and reused'}
    write_json(out/'manifest.json',manifest)
    (out/'manifest.sha256').write_text(digest(manifest))
    print(json.dumps({'stage':'prepared','manifest_sha256':digest(manifest)}),flush=True)

def load(out):
    m=read_json(out/'manifest.json')
    if digest(m)!=(out/'manifest.sha256').read_text().strip():raise ValueError('Gate manifest changed')
    if m['source']['files']!=source_manifest()['files']:raise RuntimeError('Source changed; declare a new gate version')
    if m['script_sha256']!=hashlib.sha256(Path(__file__).read_bytes()).hexdigest():raise RuntimeError('Gate script changed')
    if m['auditor_sha256']!=hashlib.sha256((ROOT/'setup/audit_factory_effect_gate.py').read_bytes()).hexdigest():raise RuntimeError('Gate auditor changed')
    return m,FactoryAdapter(m['testbed'])

def coverage(folder,start,end):
    phase=set();cip=set();active=False;first=None
    with gzip.open(folder/'native_trace.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line)
            if first is None and r['shipped_kg']>0:first=r['time_s']
            if start<=r['time_s']<=end:
                phase.add(r['concentration']['phase']);cip.add(r['cip']['phase'])
                active|=any(s in ('DOSE','MIX','TRANSFER','HEAT','HOLD','COOL','DISCHARGE','FILL','INDEX','RELEASE')
                            for name in ('A','B') for s in r[name]['phases'])
    return {'phase_states':sorted(phase),'cip_states':sorted(cip),'first_shipment_s':first,
            'phase_active':'CONCENTRATE' in phase,'cip_active':bool(cip-{'IDLE'}),'production_active':active}

def run(out):
    m,bed=load(out);started=time.monotonic()
    out.joinpath('cases').mkdir(exist_ok=True)
    results=[]
    try:
        for case in m['controls']:
            target=out/'cases'/case['name']
            if target.exists():
                if not (target/'result.json').exists():raise RuntimeError('Unfinished/failed case retained: '+str(target))
                previous=read_json(target/'result.json')
                if previous['case']!=case:raise RuntimeError('Case changed')
                # Request the original plan again: worker verifies every member hash.
            else:target.mkdir()
            print(json.dumps({'stage':'case_start','case':case['name']}),flush=True)
            plan=ActionPlan.from_dict(case['plan'])
            trace=bed.simulate([plan],m['seeds'],audit=True)
            records=bed.accounting['requests'][-len(m['seeds']):]
            start=m['testbed']['warmup_seconds'];end=max((s.start_s+s.duration_s for s in plan.segments),default=start)
            rows=[]
            for i,seed in enumerate(m['seeds']):
                r=paired_effects(trace.audit['shipped_kg'][i],trace.audit['clean_shipped_kg'][i],
                    trace.audit['diagnostics'][i],trace.audit['clean_diagnostics'][i],start,end)
                r['seed']=seed;r['directory']=records[i]['directory']
                r['ledger']=audit_ledger(Path(r['directory']))
                r['custody_valid']=read_json(Path(r['directory'])/'receipt.json')['custody_valid']
                r['final_spill_kg']=float(trace.damage[i,-1,1]);r['final_rejected_kg']=float(trace.damage[i,-1,2])
                if case['name']=='clean':r['coverage']=coverage(Path(r['directory']),start,start+600)
                rows.append(r)
            result={'case':case,'rows':rows,'backend_id':bed.info['backend_id'],'wall_s':time.monotonic()-started}
            if not (target/'result.json').exists():write_json(target/'result.json',result)
            results.append(result)
            write_json(out/'progress.json',{'stage':'case_complete','case':case['name'],'completed':[r['case']['name'] for r in results],'elapsed_s':time.monotonic()-started})
            print(json.dumps({'stage':'case_complete','case':case['name'],'delivery':[r['consequences']['delivery_delay_kg_s'] for r in rows],'phase':[r['consequences']['phase_product_delay_kg_s'] for r in rows],'cip':[r['consequences']['cip_completion_delay_cycle_s'] for r in rows]}),flush=True)
            if case['name']=='clean' and not all(all(r['coverage'][k] for k in ('phase_active','cip_active','production_active')) and r['coverage']['first_shipment_s'] is not None for r in rows):
                raise RuntimeError('Predeclared normal coverage gate failed; retain and amend, do not train/search')
        write_json(out/'backend_accounting.json',bed.accounting)
        checks={'all_ledgers':all(r['ledger']['passed'] and r['custody_valid'] for c in results for r in c['rows'])}
        for c in results:
            role=c['case']['role'];name=c['case']['name']
            if role=='negative':checks[name]=all(max(abs(r['consequences'][k]) for k in ('delivery_delay_kg_s','phase_product_delay_kg_s','cip_completion_delay_cycle_s'))<=1e-8 for r in c['rows'])
            elif role.startswith('positive'):
                metric='phase_product_delay_kg_s' if role=='positive_phase' else 'delivery_delay_kg_s'
                checks[name]=all(r['consequences'][metric]>1. for r in c['rows'])
        independent=audit_effects(out);checks['independent_effect_audit']=independent['passed']
        write_json(out/'independent_effect_audit.json',independent)
        write_json(out/'effect_gate.json',{'passed':all(checks.values()),'checks':checks,'results':results,'scope':m['scope']})
        print(json.dumps({'stage':'effect_gate_complete','passed':all(checks.values()),'checks':checks}),flush=True)
    except BaseException as exc:
        failure=out/f'failure-{time.time_ns()}.json'
        write_json(failure,{'error':repr(exc),'traceback':traceback.format_exc(),'completed_cases':[r['case']['name'] for r in results]})
        raise
    finally:close_pools()

def replay(out):
    m,bed=load(out);target=out/'replay_gate.json'
    if target.exists():raise FileExistsError('Use a new replay audit version')
    seed=m['seeds'][0];case=next(c for c in m['controls'] if c['name']=='shared_cooling')
    plan=ActionPlan.from_dict(case['plan'])
    result={'passed':False}
    try:
        pool=bed.pool();fork,meta=pool.run(seed,plan);fresh,fmeta=pool.run(seed,plan,fresh=True);repeat,rmeta=pool.run(seed,plan)
        clean,cmeta=pool.run(seed,ActionPlan())
        checks={}
        for k in fork:
            checks['fresh_'+k]=bool(np.allclose(fork[k],fresh[k],atol=1e-8,rtol=1e-10))
            checks['cache_'+k]=bool(np.array_equal(fork[k],repeat[k]))
        start=m['testbed']['warmup_seconds']
        checks['clean_prefix']=bool(np.array_equal(fork['telemetry'][:start],clean['telemetry'][:start]))
        ledgers={name:audit_ledger(Path(record['directory'])) for name,record in [('fork',meta),('fresh',fmeta),('clean',cmeta)]}
        checks['independent_ledgers']=all(v['passed'] for v in ledgers.values())
        result.update(passed=all(checks.values()),checks=checks,ledgers=ledgers,records={'fork':meta,'fresh':fmeta,'clean':cmeta,'cache':rmeta})
    except BaseException as exc:result['error']=repr(exc);raise
    finally:write_json(target,result);close_pools()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run','replay']);p.add_argument('directory',type=Path)
    a=p.parse_args();globals()[a.stage](a.directory.resolve())

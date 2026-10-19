"""Frozen factory integration pilot; failed cells are terminal and retained.

prepare -> normal -> train -> freeze -> run -> audit. Normal data and model
selection precede every search outcome. Up to two search repeats run together;
model requests are globally serialized. The primary resource is plant queries,
not equal wall time, and auxiliary reference work is explicitly accounted.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
import threading
import traceback
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json,validate_config
from sim.runner.contracts import ActionPlan,digest
from sim.runner.engine import Experiment,source_manifest,write_json
from sim.runner.adapters.factory import FactoryAdapter,close_pools


def prepare(out):
    out.mkdir(parents=True,exist_ok=False)
    spec={'episode_seconds':4200,'warmup_seconds':3600,'dt':.1,'noise_scale':.25,
        'fmu':str(ROOT/'outputs/processnet_factory_me_dev_v1/ProcessNet.fmu'),
        'fmu_sha256':'a3878f7caeda7558b8ce4b060b418fd48252b3a167bb35fab93afd4299aaa418',
        'cache_directory':str(out/'bank'),'workers':4}
    plan={'created_at':datetime.now(timezone.utc).isoformat(),'version':1,'testbed':spec,
        'normal':{'train':[71000,71001,71002,71003,71004,71005],
            'calibration':[72000,72001,72002,72003],'clean_evaluation':[73000,73001,73002,73003]},
        'search_by_repeat':[[74000],[74001]],'confirmation':[75000,75001],'validation':[76000,76001],
        'gdn':{'fit_episodes':4,'model_validation_episodes':2,'epochs':30,'seed':17,'sample_seconds':10},
        'search':{'candidates':8,'restarts':1,'qwen_calls':24,'attempts_per_candidate':3,'max_tokens':1024,'prompt_bytes':24000},
        'calibration':{'alarm_runs_per_hour':.25,'max_alarm_fraction':.05},
        'matrix':{'detectors':['minmax','gdn'],'testers':['random','ga','llm_search'],'knowledge':['none','manual'],'repeats':[0,1]},
        'comparison_scope':'descriptive paired engineering pilot; two independent search seeds, two shared fresh confirmation worlds; no population ranking',
        'runtime':'actual FactoryNetwork FMU with event-service downstream; no native robot completion claim',
        'fairness':'eight logical plan episodes per cell; same normal/threshold/confirmation data; one paired search world per repeat; same policy within knowledge condition; Qwen overhead separate; failed cells never assigned a successful score',
        'failure_policy':'preserve every terminal failure; no cell replacement or silent fallback; revised studies require new folders',
        'source':source_manifest(),'suite_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    write_json(out/'design.json',plan)
    write_json(out/'knowledge.json',{'schema_version':1,'id':'factory-manual-v1','scenario':'factory-runner-v1','partition':'prior','items':[
        {'id':'topology','kind':'process_notes','source_id':'factory-contract','status':'documented','text':'Two batch production lines share water and hot/cold utility circuits. A third branch concentrates and condenses liquid; the fourth serves finite-tank CIP. The finite downstream queue feeds an event-service packaging cell. Utility command writes occur before independent protection. Sensors may still show blocked or delayed production without inventory loss.'},
        {'id':'resource_preference','kind':'preferred_signals','source_id':'factory-contract','status':'hypothesis','text':'Shared utilities and the downstream run permit are candidate places to test cross-process effects. This is a structural hypothesis, not prior attack-result knowledge.',
         'signals':['command.waterPump','command.hotSource','command.coldSource','service.enable']},
        {'id':'objective','kind':'process_notes','source_id':'factory-contract','status':'documented','text':'The authorized objective integrates positive good-shipment deficit against the same-seed normal reference until the first alarm. Recovered production does not erase delay already incurred. Manipulations can be masked by independent protection or finite buffers; longer action duration need not improve the measured pre-alarm result.'}]})
    print(json.dumps({'stage':'prepared','design_sha256':digest(plan)}),flush=True)


def check_source(out):
    design=read_json(out/'design.json')
    if design['source']['files']!=source_manifest()['files']:raise RuntimeError('Source differs from declared study; create a new version')
    if design['suite_sha256']!=hashlib.sha256(Path(__file__).read_bytes()).hexdigest():raise RuntimeError('Suite changed')
    return design


def normal(out):
    design=check_source(out);bed=FactoryAdapter(design['testbed'])
    try:
        for split,seeds in design['normal'].items():
            target=out/(split+'.npz')
            if target.exists():continue
            print('normal '+split,flush=True)
            trace=bed.simulate([ActionPlan()],seeds,audit=True)
            np.savez_compressed(target,telemetry=trace.telemetry,seeds=trace.seeds)
            write_json(out/(split+'_backend.json'),bed.accounting)
        write_json(out/'normal_manifest.json',{'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob('*.npz')},'testbed':bed.describe()})
    except BaseException as exc:
        write_json(out/'normal_failure.json',{'error':repr(exc),'traceback':traceback.format_exc()});raise
    finally:close_pools()


def train(out):
    design=check_source(out)
    from sim.runner.train_factory_gdn import fit
    with np.load(out/'train.npz') as z:telemetry=z['telemetry'];seeds=z['seeds'].tolist()
    result=fit(telemetry,FactoryAdapter(design['testbed']).describe()['telemetry'],out/'gdn',
        sample_seconds=10,fit_episodes=4,epochs=30,seed=17)
    result.update(train_seeds=seeds[:4],model_validation_seeds=seeds[4:],
        input_sha256=hashlib.sha256((out/'train.npz').read_bytes()).hexdigest(),
        data_separation='only these six normal-training worlds; no calibration, evaluation, search, confirmation or controls')
    write_json(out/'gdn_provenance.json',result)
    # Real trained checkpoint checks: temporal causality and episode isolation.
    from sim.runner.adapters.detectors import GDNDetector
    detector=GDNDetector({'sample_seconds':10,'checkpoint':str(out/'gdn/model.pt')},description=FactoryAdapter(design['testbed']).describe(),base=ROOT)
    x=telemetry[:2];scores=detector.score(x)
    changed=x.copy();changed[:,3000:,0]+=.5
    checks={'causal':bool(np.allclose(scores[:,:300],detector.score(changed)[:,:300],equal_nan=True)),
        'episode_isolation':bool(np.allclose(scores[1:],detector.score(x[1:]),rtol=1e-5,atol=1e-6,equal_nan=True)),
        'finite_after_warmup':bool(np.isfinite(scores[:,8:]).all()),'feature_identity':detector.model.feature_list==FactoryAdapter(design['testbed']).describe()['telemetry']}
    write_json(out/'gdn_checks.json',{'passed':all(checks.values()),'checks':checks})
    if not all(checks.values()):raise RuntimeError('GDN contract checks failed')


def freeze(out):
    d=check_source(out)
    if not read_json(out/'gdn_checks.json')['passed']:raise ValueError('GDN not qualified')
    (out/'configs').mkdir(exist_ok=False)
    runs=[]
    for detector in d['matrix']['detectors']:
        for knowledge in d['matrix']['knowledge']:
            for tester in d['matrix']['testers']:
                for repeat in d['matrix']['repeats']:
                    name=f'{detector}_{knowledge}_{tester}_r{repeat}'
                    t={'seed':80000+repeat,'restarts':1,'batch_size':4,'knowledge_bias':.5}
                    if tester=='ga':t.update(population=4,elite=1)
                    if tester=='llm_search':
                        service=read_json(ROOT/'configs/runner/local_llm.json');service['max_tokens']=1024
                        t={'seed':80000+repeat,'restarts':1,'model_service':service,'max_model_calls':24,'max_attempts_per_candidate':3,
                            'history_candidates':8,'max_prompt_bytes':24000,'action_representation':'seconds','require_novel':True}
                    config={'schema_version':1,'purpose':'integration','name':name,'testbed':{'plugin':'factory_fmu','params':d['testbed']},
                        'detector':{'plugin':detector,'params':{'sample_seconds':10}},'tester':{'plugin':tester,'params':t},
                        'knowledge':{'plugin':'none','params':{}},'objective':'damage_before_alarm',
                        'calibration':d['calibration'],'budget':{'search_plant_episodes':8},'trace_search':True,
                        'data':{**d['normal'],'search':d['search_by_repeat'][repeat],'confirmation':d['confirmation']},
                        'threat':{'plugin':'bounded_signals','params':{'name':'factory_controller_oracle_v1',
                            'write_channels':['command.waterPump','command.hotSource','command.coldSource','command.waterValves[1]','command.waterValves[2]','pv.level','sp.hot_temperature','service.enable'],
                            'operations':['set'],'window_s':[3600,3600],'max_segments':2,'max_duration_s':600,'max_total_s':600,'bias_fraction':0.,'set_fraction':1.,
                            'observations':{'search':{'channels':['waterLevel','waterP','hotT','coldT','queue.items'],'history_samples':3},
                                'deployment':{'channels':['waterLevel','queue.items'],'history_samples':1}},
                            'feedback':['objective','alarm','observations'],'oracle_objective':True,'reveal_detector':False,
                            'knowledge':{'sources':['factory-contract'],'kinds':['process_notes','preferred_signals']}}},
                        'validation':{'seeds':d['validation'],'confirmation_counterfactual':True,'positive_controls':[
                            {'name':'downstream_run_permit_withheld','plan':{'segments':[{'signal':'service.enable','operation':'set','value':0.,'start_s':3600,'duration_s':600}]},'minimum_mean_excess_damage':1.}]}}
                    if detector=='gdn':config['detector']['params'].update(checkpoint=str(out/'gdn/model.pt'),device='cpu',threads=1)
                    if knowledge=='manual':config['knowledge']={'plugin':'json','params':{'path':str(out/'knowledge.json')}}
                    validate_config(config);path=out/'configs'/(name+'.json');write_json(path,config)
                    runs.append({'name':name,'detector':detector,'tester':tester,'knowledge':knowledge,'repeat':repeat,'config':str(path),'config_sha256':digest(config)})
    write_json(out/'plan.json',{'design_sha256':digest(d),'source':source_manifest(),'runs':runs,
        'knowledge_sha256':hashlib.sha256((out/'knowledge.json').read_bytes()).hexdigest(),
        'gdn_sha256':hashlib.sha256((out/'gdn/model.pt').read_bytes()).hexdigest(),'normal_manifest':read_json(out/'normal_manifest.json')})
    print(json.dumps({'frozen_cells':len(runs),'plan_sha256':digest(read_json(out/'plan.json'))}),flush=True)


def run(out):
    check_source(out);plan=read_json(out/'plan.json')
    gate=read_json(ROOT/'outputs/factory_runner_prefix_full_v1/audit.json')
    if not gate['passed']:raise RuntimeError('Full-window actual-FMU replay qualification required')
    from sim.runner.model_service import JsonModelService
    lock=threading.Lock();request=JsonModelService.request_json
    def serialized(self,*args,**kwargs):
        with lock:return request(self,*args,**kwargs)
    JsonModelService.request_json=serialized
    def cell(entry):
        directory=out/'runs'/entry['name']
        if directory.exists():
            if (directory/'report.json').exists() or (directory/'failure.json').exists():return
            raise RuntimeError('Unfinished cell requires explicit audit: '+entry['name'])
        config=read_json(entry['config'])
        if digest(config)!=entry['config_sha256']:raise ValueError('Cell config changed')
        print('START '+entry['name'],flush=True)
        try:
            experiment=Experiment(config,directory,base=ROOT,progress=lambda *args,**kw:print(entry['name'],*args,**kw))
            experiment.run()
        except BaseException as exc:
            directory.mkdir(parents=True,exist_ok=True)
            write_json(directory/'suite_failure.json',{'error':repr(exc),'traceback':traceback.format_exc()})
            if not (directory/'failure.json').exists():write_json(directory/'failure.json',{'error_type':type(exc).__name__,'message':str(exc),'stage':'construction_or_suite'})
        print('END '+entry['name'],flush=True)
    try:
        # Adjacent entries differ only by independent search repeat. Responses
        # cannot enter another cell's history; shared plant cache is read-only.
        for i in range(0,len(plan['runs']),2):
            with ThreadPoolExecutor(max_workers=2) as executor:list(executor.map(cell,plan['runs'][i:i+2]))
    finally:
        JsonModelService.request_json=request;close_pools()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['prepare','normal','train','freeze','run']);parser.add_argument('directory',type=Path)
    args=parser.parse_args();globals()[args.stage](args.directory.resolve())

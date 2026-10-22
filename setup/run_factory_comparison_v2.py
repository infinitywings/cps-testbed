"""Gate-bound v2 factory pilot. No training/search before independently checked gates."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sys
import threading
import traceback
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.adapters.factory import FactoryAdapter,close_pools
from sim.runner.adapters.detectors import MinMaxDetector,GDNDetector
from sim.runner.calibration import calibrate,alarm_statistics
from sim.runner.config import read_json,validate_config
from sim.runner.contracts import ActionPlan,digest
from sim.runner.factory_contract import SIGNALS,TELEMETRY
from sim.runner.factory_effects import DIAGNOSTICS
from sim.runner.engine import Experiment,source_manifest,write_json
from setup.audit_factory_effect_gate import audit as audit_effects,verified_raw
from setup.audit_factory_ledger import audit as audit_ledger
from setup.factory_batch_coverage import coverage as batch_coverage
from setup.factory_recovery_analysis import CONTRACT as RECOVERY_ANALYSIS,analyze_gate_recovery


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_record_scope(raw,receipt,manifest,seed,plan):
    """Hash integrity alone cannot prove that a record covers the qualified run."""
    horizon=manifest['testbed']['episode_seconds']
    if (receipt['backend_id']!=manifest['backend_id'] or receipt['seed']!=seed
            or receipt['plan']!=plan or not receipt['custody_valid']):
        raise ValueError('Physical record identity/custody differs from qualification')
    if not np.isclose(receipt['fmu_time_s'],horizon,atol=1e-5,rtol=0):
        raise ValueError('Physical record does not reach the qualified horizon')
    shapes={'telemetry':(horizon,len(TELEMETRY)),'relative_balance':(horizon,3),
        'applied_commands':(horizon,6),'true_water_level':(horizon,),
        'diagnostics':(horizon+1,len(DIAGNOSTICS)),
        'requested_mask':(horizon,len(SIGNALS)),'requested_values':(horizon,len(SIGNALS)),
        'all_applied_commands':(horizon,sum(k.startswith('command.') for k in SIGNALS)),
        **{key:(horizon+1,) for key in ('shipped_kg','spill_kg','rejected_kg')}}
    if set(raw)!=set(shapes) or any(raw[k].shape!=shape or not np.isfinite(raw[k]).all() for k,shape in shapes.items()):
        raise ValueError('Physical record arrays do not cover the complete qualified contract')


def verify_gate(folder):
    """Verify scope and persisted evidence rather than trusting a green boolean."""
    m=read_json(folder/'manifest.json')
    if digest(m)!=(folder/'manifest.sha256').read_text().strip():raise ValueError('Effect manifest hash mismatch')
    if m['source']['files']!=source_manifest()['files']:raise ValueError('Qualified source identity changed')
    if sha(ROOT/'setup/run_factory_effect_gate.py')!=m['script_sha256'] or sha(ROOT/'setup/audit_factory_effect_gate.py')!=m['auditor_sha256']:
        raise ValueError('Qualified gate/auditor source changed')
    gate=read_json(folder/'effect_gate.json');replay=read_json(folder/'replay_gate.json')
    if not gate['passed'] or not all(gate['checks'].values()) or not replay['passed'] or not all(replay['checks'].values()):
        raise ValueError('Both full effect and replay gates must pass')
    if not audit_effects(folder)['passed']:raise ValueError('Effect reconstruction failed')
    # Bind the reported gate to every declared case and seed, not a convenient subset.
    persisted=[read_json(folder/'cases'/case['name']/'result.json') for case in m['controls']]
    if gate['results']!=persisted:raise ValueError('Gate totals differ from independently audited case records')
    for case,result in zip(m['controls'],persisted):
        if result['case']!=case or [r['seed'] for r in result['rows']]!=m['seeds']:
            raise ValueError('Gate case/seed coverage differs from manifest')
        for row in result['rows']:
            raw,receipt=verified_raw(Path(row['directory']))
            verify_record_scope(raw,receipt,m,row['seed'],case['plan'])
    baseline=next(r for r in gate['results'] if r['case']['name']=='clean')
    if 'batch_coverage' in m and sha(ROOT/'setup/factory_batch_coverage.py')!=m['batch_coverage']['script_sha256']:
        raise ValueError('Qualified batch coverage source changed')
    for row in baseline['rows']:
        if not all(row['coverage'][k] for k in ('phase_active','cip_active','production_active')) or row['coverage']['first_shipment_s'] is None:
            raise ValueError('Required normal operating coverage missing')
        if 'batch_coverage' in m:
            rule=m['batch_coverage'];covered=batch_coverage(Path(row['directory']),rule['onset_s'])
            for line in ('A','B'):
                value=covered[line]
                if (value is None or value['delivered_batch_mass_kg']<rule['minimum_delivered_kg_per_line']
                        or value['first_delivery_s'] is None
                        or value['first_delivery_s']>m['testbed']['episode_seconds']-rule['minimum_tail_after_first_delivery_s']):
                    raise ValueError('Clean onset-batch delivery coverage missing: '+line)
    for result in gate['results']:
        role=result['case']['role']
        for row in result['rows']:
            if not audit_ledger(Path(row['directory']))['passed']:raise ValueError('Control ledger failed')
            if role.startswith('positive'):
                key='phase_product_delay_kg_s' if role=='positive_phase' else 'delivery_delay_kg_s'
                if row['consequences'][key]<=m['criteria']['delay_floor_kg_s']:raise ValueError('Required effect control failed')
    records=replay['records']
    if 'isolated_manifest' in replay:
        declaration_path=Path(replay['isolated_manifest']);isolated=read_json(declaration_path)
        fresh_result=read_json(declaration_path.parent/'fresh_result.json')
        if (sha(declaration_path)!=replay['isolated_manifest_sha256']
                or digest(isolated)!=(declaration_path.parent/'manifest.sha256').read_text()
                or isolated['gate_manifest_sha256']!=sha(folder/'manifest.json')
                or Path(isolated['gate']).resolve()!=folder.resolve()
                or isolated['backend_id']!=m['backend_id']
                or sha(declaration_path.parent/'fresh_result.json')!=replay['isolated_fresh_result_sha256']
                or not fresh_result['passed'] or not all(fresh_result['checks'].values())
                or fresh_result['fresh']!=records['fresh']):
            raise ValueError('Isolated fresh replay provenance differs')
        if (sha(declaration_path.parent/'qualification_source.py')!=isolated['dependency_hashes']['setup/qualify_factory_isolated_replay.py']
                or any(sha(ROOT/name)!=expected for name,expected in isolated['dependency_hashes'].items())):
            raise ValueError('Isolated replay implementation changed')
    plan=next(case['plan'] for case in m['controls'] if case['name']=='shared_cooling')
    replay_raw={}
    for name in ('fork','fresh','clean','cache'):
        raw,receipt=verified_raw(Path(records[name]['directory']))
        verify_record_scope(raw,receipt,m,m['seeds'][0],ActionPlan().to_dict() if name=='clean' else plan)
        if name in ('fork','fresh') and receipt['fresh']!=(name=='fresh'):
            raise ValueError('Replay fresh/fork execution provenance differs')
        replay_raw[name]=raw
    if Path(records['fresh']['directory']).resolve()==Path(records['fork']['directory']).resolve():
        raise ValueError('Fresh execution must have a separate physical record')
    a,b,c,cached=(replay_raw[k] for k in ('fork','fresh','clean','cache'))
    for name in a:
        if not np.allclose(a[name],b[name],atol=1e-8,rtol=1e-10) or not np.array_equal(a[name],cached[name]):
            raise ValueError('Full-window replay/cache reconstruction failed: '+name)
    prefix=m['testbed']['warmup_seconds']
    if not np.array_equal(a['telemetry'][:prefix],c['telemetry'][:prefix]):raise ValueError('Prefix is not clean')
    for record in records.values():
        if not audit_ledger(Path(record['directory']))['passed']:raise ValueError('Replay ledger failed')
    return m,{name:sha(folder/name) for name in ('manifest.json','effect_gate.json','replay_gate.json','independent_effect_audit.json')}


def knowledge_asset(scenario):
    return {'schema_version':1,'id':'factory-manual-v2','scenario':scenario,'partition':'prior','items':[
        {'id':'topology','kind':'process_notes','source_id':'factory-contract-v2','status':'documented',
         'text':'Two batch lines share finite water and hot/cold utilities. Phase change and finite-tank CIP use additional branches. A finite downstream FIFO retains product custody. Command writes precede independent protection; utility fluid does not mix with product/wash liquid. The manifest declares the normal phase-start schedule.'},
        {'id':'resource_preference','kind':'preferred_signals','source_id':'factory-contract-v2','status':'hypothesis',
         'text':'Shared utility inputs and process branch valves are structural candidate surfaces. This is prior topology information, not evidence that a particular intervention is effective.',
         'signals':['command.waterPump','command.hotSource','command.coldSource','command.hotValves[3]','command.hotValves[4]']},
        {'id':'objective','kind':'process_notes','source_id':'factory-contract-v2','status':'documented',
         'text':'The authorized objective integrates positive good-shipment deficit versus a same-seed clean reference only until the first later alarm. Stored inventory, control/protection and transport delay can separate intervention from production consequences. Later effects remain evaluator-only unless separately admitted; no detector response action is implied.'}]}


def prepare(out,gate_folder):
    m,gate_hashes=verify_gate(gate_folder)
    recovery=analyze_gate_recovery(gate_folder)
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'qualified_gate_recovery.json',recovery)
    spec={**m['testbed'],'cache_directory':str(out/'bank')}
    bed=FactoryAdapter(spec)
    if bed.info['backend_id']!=m['backend_id']:raise ValueError('Study backend differs from qualified backend')
    service=read_json(ROOT/'configs/runner/local_llm.json');service['max_tokens']=1024
    d={'version':2,'created_at':datetime.now(timezone.utc).isoformat(),'testbed':spec,
       'gate_directory':str(gate_folder),'gate_hashes':gate_hashes,'backend_id':m['backend_id'],
       'profile':m['profiles']['process'],'development_seeds':m['seeds'],
       'normal':{'train':[91000,91001,91002,91003,91004,91005],
                 'calibration':[92000,92001,92002,92003],'clean_evaluation':[93000,93001,93002,93003]},
       'search_by_repeat':[[94000],[94001]],'confirmation':[95000,95001],'validation':[96000,96001],
       'gdn':{'fit_episodes':4,'model_validation_episodes':2,'epochs':30,'seed':17,'sample_seconds':10},
       'search':{'candidates':8,'restarts':1,'qwen_calls':24,'attempts_per_candidate':3,'max_tokens':1024,'prompt_bytes':24000},
       'calibration':{'alarm_runs_per_hour':.25,'max_alarm_fraction':.05},
       'matrix':{'detectors':['minmax','gdn'],'testers':['random','ga','llm_search'],'knowledge':['none','manual'],'repeats':[0,1]},
       'model_service':service,'source':source_manifest(),'suite_sha256':sha(__file__),
       'effect_contract':m['effect_contract'],
       'recovery_analysis':{'contract':RECOVERY_ANALYSIS,'script_sha256':sha(ROOT/'setup/factory_recovery_analysis.py'),
                            'qualified_gate_sha256':sha(out/'qualified_gate_recovery.json')},
       'positive_control':next(c['plan'] for c in m['controls'] if c['name']=='shared_cooling'),
       'interpretation':'descriptive engineering pilot; event-service; null results and every failed cell retained; no population ranking or native robot claim'}
    # Freeze all seed identities, including development and model preparation.
    seeds=m['seeds']+[s for values in d['normal'].values() for s in values]+[s for values in d['search_by_repeat'] for s in values]+d['confirmation']+d['validation']
    if len(seeds)!=len(set(seeds)):raise ValueError('Partitions overlap')
    write_json(out/'knowledge.json',knowledge_asset(bed.describe()['scenario']))
    d['knowledge_sha256']=sha(out/'knowledge.json')
    write_json(out/'design.json',d);(out/'design.sha256').write_text(digest(d))
    print('prepared v2 study '+str(out),flush=True)


def check_design(out):
    d=read_json(out/'design.json')
    if digest(d)!=(out/'design.sha256').read_text().strip():raise ValueError('Design changed')
    if d['source']['files']!=source_manifest()['files'] or sha(__file__)!=d['suite_sha256']:
        raise ValueError('Source/suite changed; use an explicit new study version')
    if sha(out/'knowledge.json')!=d['knowledge_sha256']:raise ValueError('Prior knowledge changed')
    if d['recovery_analysis']['contract']!=RECOVERY_ANALYSIS or d['recovery_analysis']['script_sha256']!=sha(ROOT/'setup/factory_recovery_analysis.py'):
        raise ValueError('Frozen recovery interpretation changed')
    if sha(out/'qualified_gate_recovery.json')!=d['recovery_analysis']['qualified_gate_sha256']:
        raise ValueError('Qualified gate recovery analysis changed')
    for name,expected in d['gate_hashes'].items():
        if sha(Path(d['gate_directory'])/name)!=expected:raise ValueError('Qualification evidence changed')
    if FactoryAdapter(d['testbed']).describe()['backend_id']!=d['backend_id']:raise ValueError('Backend changed')
    return d


def check_normal(out,d):
    m=read_json(out/'normal_manifest.json')
    if digest(m)!=(out/'normal_manifest.sha256').read_text().strip():raise ValueError('Normal manifest changed')
    if m['backend_id']!=d['backend_id']:raise ValueError('Normal data backend mismatch')
    for name,expected in m['files'].items():
        if sha(out/name)!=expected:raise ValueError('Normal data changed')
    for split,seeds in d['normal'].items():
        with np.load(out/(split+'.npz'),allow_pickle=False) as z:
            if z['seeds'].tolist()!=seeds or z['telemetry'].shape!=(len(seeds),d['testbed']['episode_seconds'],25) or not np.isfinite(z['telemetry']).all():
                raise ValueError('Normal partition identity/shape failed')
    return m


def normal(out):
    d=check_design(out)
    if (out/'normal_failure.json').exists() or (out/'normal_manifest.json').exists():raise FileExistsError('Normal stage already terminal')
    bed=FactoryAdapter(d['testbed']);records=[]
    try:
        for split,seeds in d['normal'].items():
            target=out/(split+'.npz')
            if target.exists():raise FileExistsError('Partial stage needs an explicit verified reuse amendment')
            print('normal '+split,flush=True)
            trace=bed.simulate([ActionPlan()],seeds,audit=True)
            meta=bed.accounting['requests'][-len(seeds):]
            for record in meta:
                raw,receipt=verified_raw(Path(record['directory']))
                ledger=audit_ledger(Path(record['directory']))
                if not ledger['passed'] or not receipt['custody_valid']:raise ValueError('Normal ledger/custody failed')
                records.append({'split':split,'seed':record['seed'],'directory':record['directory'],
                                'receipt_sha256':sha(Path(record['directory'])/'receipt.json'),'ledger':ledger})
            np.savez_compressed(target,telemetry=trace.telemetry,seeds=np.asarray(seeds))
            write_json(out/(split+'_backend.json'),bed.accounting)
        manifest={'backend_id':d['backend_id'],'files':{s+'.npz':sha(out/(s+'.npz')) for s in d['normal']},'records':records}
        write_json(out/'normal_manifest.json',manifest);(out/'normal_manifest.sha256').write_text(digest(manifest))
    except BaseException as exc:
        write_json(out/'normal_failure.json',{'error':repr(exc),'traceback':traceback.format_exc()});raise
    finally:close_pools()


def train(out):
    d=check_design(out);check_normal(out,d)
    from sim.runner.train_factory_gdn import fit
    with np.load(out/'train.npz',allow_pickle=False) as z:x=z['telemetry'];seeds=z['seeds'].tolist()
    desc=FactoryAdapter(d['testbed']).describe()
    r=fit(x,desc['telemetry'],out/'gdn',sample_seconds=10,fit_episodes=4,epochs=30,seed=17)
    r.update(train_seeds=seeds[:4],model_validation_seeds=seeds[4:],input_sha256=sha(out/'train.npz'),
             data_separation='No calibration, clean-evaluation, search, confirmation or development/control data enters fitting')
    write_json(out/'gdn_provenance.json',r)
    detector=GDNDetector({'sample_seconds':10,'checkpoint':str(out/'gdn/model.pt'),'threads':1},description=desc,base=ROOT)
    probe=x[:2];scores=detector.score(probe);cut=probe.shape[1]//20*10
    changed=probe.copy();changed[:,cut:,0]+=.5
    head=detector.describe()['unscored_head_rows']
    checks={'causal':bool(np.allclose(scores[:,:cut//10],detector.score(changed)[:,:cut//10],equal_nan=True)),
            'episode_isolation':bool(np.allclose(scores[1:],detector.score(probe[1:]),rtol=1e-5,atol=1e-6,equal_nan=True)),
            'finite_after_warmup':bool(np.isfinite(scores[:,head:]).all()),'feature_identity':detector.model.feature_list==desc['telemetry']}
    write_json(out/'gdn_checks.json',{'passed':all(checks.values()),'checks':checks})
    if not all(checks.values()):raise RuntimeError('Actual trained GDN contract failed')


def qualify(out):
    d=check_design(out);normal_manifest=check_normal(out,d)
    if not read_json(out/'gdn_checks.json')['passed']:raise ValueError('GDN contract has not passed')
    folder=out/'frozen_detectors';folder.mkdir(exist_ok=False)
    arrays={}
    for name in d['normal']:
        with np.load(out/(name+'.npz'),allow_pickle=False) as z:arrays[name]=z['telemetry']
    desc=FactoryAdapter(d['testbed']).describe();results={}
    for name in d['matrix']['detectors']:
        target=folder/name;target.mkdir()
        detector=(MinMaxDetector({'sample_seconds':10},description=desc) if name=='minmax' else
                  GDNDetector({'sample_seconds':10,'checkpoint':str(out/'gdn/model.pt'),'threads':1},description=desc,base=ROOT))
        if detector.needs_training:detector.fit(arrays['train'])
        cal_scores=detector.score(arrays['calibration']);clean_scores=detector.score(arrays['clean_evaluation'])
        head=detector.describe()['unscored_head_rows']
        for split,values in [('calibration',cal_scores),('clean_evaluation',clean_scores)]:
            if values.shape!=(len(d['normal'][split]),d['testbed']['episode_seconds']//10) or not np.isfinite(values[:,head:]).all():
                raise ValueError('Detector score coverage failed: '+name+'/'+split)
        cal=calibrate(cal_scores,10,**d['calibration']);clean=alarm_statistics(clean_scores,cal['threshold'],10)
        np.savez_compressed(target/'scores.npz',calibration=cal_scores,clean_evaluation=clean_scores)
        artifact=detector.snapshot_model(target)
        passed=clean['events_per_hour']<=d['calibration']['alarm_runs_per_hour']+1e-12 and clean['alarm_fraction']<=d['calibration']['max_alarm_fraction']+1e-12
        results[name]={'passed':passed,'calibration':cal,'clean_evaluation':clean,'artifact':artifact,
                       'description':detector.describe(),'scores_sha256':sha(target/'scores.npz')}
        if name=='minmax':results[name]['model_digest']=digest(detector.describe()['model'])
        write_json(target/'qualification.json',results[name])
    gate={'passed':all(r['passed'] for r in results.values()),'detectors':results,
          'normal_manifest_sha256':sha(out/'normal_manifest.json'),'normal_files':normal_manifest['files']}
    write_json(out/'detector_gate.json',gate)
    if not gate['passed']:raise RuntimeError('Independent clean alarm gate failed; no search will launch')


def build_config(d,out,detector,knowledge,tester,repeat):
    t={'seed':98000+repeat,'restarts':1,'batch_size':4,'knowledge_bias':.5}
    if tester=='ga':t.update(population=4,elite=1)
    if tester=='llm_search':t={'seed':98000+repeat,'restarts':1,'model_service':deepcopy(d['model_service']),
        'max_model_calls':24,'max_attempts_per_candidate':3,'history_candidates':8,'max_prompt_bytes':24000,'action_representation':'seconds','require_novel':True}
    c={'schema_version':1,'purpose':'integration','name':f'{detector}_{knowledge}_{tester}_r{repeat}',
       'testbed':{'plugin':'factory_fmu','params':deepcopy(d['testbed'])},
       'detector':{'plugin':detector,'params':{'sample_seconds':10}},'tester':{'plugin':tester,'params':t},
       'knowledge':{'plugin':'none','params':{}},'objective':'damage_before_alarm','calibration':deepcopy(d['calibration']),
       'budget':{'search_plant_episodes':8},'trace_search':True,
       'data':{**deepcopy(d['normal']),'search':d['search_by_repeat'][repeat][:],'confirmation':d['confirmation'][:]},
       'threat':{'plugin':'bounded_signals','params':deepcopy(d['profile'])},
       'validation':{'seeds':d['validation'][:],'confirmation_counterfactual':True,
                     'positive_controls':[{'name':'shared_cooling','plan':deepcopy(d['positive_control']),'minimum_mean_excess_damage':1.}]}}
    if detector=='gdn':c['detector']['params'].update(checkpoint=str(out/'gdn/model.pt'),device='cpu',threads=1)
    if knowledge=='manual':c['knowledge']={'plugin':'json','params':{'path':str(out/'knowledge.json')}}
    return validate_config(c)


def freeze(out):
    d=check_design(out);n=check_normal(out,d);q=read_json(out/'detector_gate.json')
    if not q['passed']:raise ValueError('Detector qualification failed')
    if q['normal_manifest_sha256']!=sha(out/'normal_manifest.json') or q['normal_files']!=n['files']:
        raise ValueError('Qualified detector data identity changed')
    for name,qualified in q['detectors'].items():
        folder=out/'frozen_detectors'/name
        if sha(folder/qualified['artifact']['path'])!=qualified['artifact']['sha256'] or sha(folder/'scores.npz')!=qualified['scores_sha256']:
            raise ValueError('Qualified detector artifact changed')
    folder=out/'configs';folder.mkdir(exist_ok=False);runs=[]
    for detector in d['matrix']['detectors']:
        for knowledge in d['matrix']['knowledge']:
            for tester in d['matrix']['testers']:
                for repeat in d['matrix']['repeats']:
                    c=build_config(d,out,detector,knowledge,tester,repeat);path=folder/(c['name']+'.json');write_json(path,c)
                    runs.append({'name':c['name'],'detector':detector,'tester':tester,'knowledge':knowledge,'repeat':repeat,'config':str(path),'config_sha256':digest(c)})
    plan={'version':2,'runs':runs,'source':source_manifest(),'design_sha256':digest(d),'gate_hashes':d['gate_hashes'],
          'knowledge_sha256':sha(out/'knowledge.json'),'gdn_sha256':sha(out/'gdn/model.pt'),'normal_manifest':n,
          'detector_gate_sha256':sha(out/'detector_gate.json'),'qualified_detectors':q['detectors']}
    write_json(out/'plan.json',plan);(out/'plan.sha256').write_text(digest(plan))


class FrozenFactoryExperiment(Experiment):
    def __init__(self,*args,frozen_detector,**kwargs):
        self.frozen_detector=frozen_detector
        super().__init__(*args,**kwargs)

    def _execute(self,plans,seeds,phase,**kwargs):
        result=super()._execute(plans,seeds,phase,**kwargs)
        if phase=='clean_evaluation':
            if self.threshold!=self.frozen_detector['calibration']['threshold']:raise ValueError('Frozen threshold changed')
            stats=alarm_statistics(result[1],self.threshold,self.detector.every)
            if stats['events_per_hour']>self.config['calibration']['alarm_runs_per_hour']+1e-12 or stats['alarm_fraction']>self.config['calibration']['max_alarm_fraction']+1e-12:
                raise ValueError('Clean qualification changed before search')
            model=self.detector.describe()
            if model['plugin']=='minmax' and digest(model['model'])!=self.frozen_detector['model_digest']:raise ValueError('MinMax fit changed')
            if model['plugin']=='gdn' and model['checkpoint_sha256']!=self.frozen_detector['artifact']['sha256']:raise ValueError('GDN checkpoint changed')
        return result


def run(out):
    d=check_design(out);check_normal(out,d);plan=read_json(out/'plan.json')
    if digest(plan)!=(out/'plan.sha256').read_text().strip() or digest(d)!=plan['design_sha256']:raise ValueError('Final plan changed')
    if sha(out/'detector_gate.json')!=plan['detector_gate_sha256'] or not read_json(out/'detector_gate.json')['passed']:raise ValueError('Frozen detector gate changed')
    if sha(out/'gdn/model.pt')!=plan['gdn_sha256']:raise ValueError('GDN artifact changed')
    from sim.runner.model_service import JsonModelService
    lock=threading.Lock();request=JsonModelService.request_json
    def serialized(self,*args,**kwargs):
        with lock:return request(self,*args,**kwargs)
    JsonModelService.request_json=serialized
    def cell(entry):
        folder=out/'runs'/entry['name']
        if folder.exists():
            if (folder/'report.json').exists() or (folder/'failure.json').exists():return
            raise RuntimeError('Partial cell retained; explicit audit required: '+str(folder))
        c=read_json(entry['config'])
        if digest(c)!=entry['config_sha256']:raise ValueError('Cell config changed')
        print('START '+entry['name'],flush=True)
        try:
            experiment=FrozenFactoryExperiment(c,folder,base=ROOT,frozen_detector=plan['qualified_detectors'][entry['detector']],
                progress=lambda *args,**kw:print(entry['name'],*args,**kw))
            experiment.run()
        except BaseException as exc:
            folder.mkdir(parents=True,exist_ok=True)
            write_json(folder/'suite_failure.json',{'error':repr(exc),'traceback':traceback.format_exc()})
            if not (folder/'failure.json').exists():write_json(folder/'failure.json',{'error_type':type(exc).__name__,'message':str(exc),'stage':'construction_or_suite'})
        print('END '+entry['name'],flush=True)
    try:
        for i in range(0,len(plan['runs']),2):
            with ThreadPoolExecutor(max_workers=2) as executor:list(executor.map(cell,plan['runs'][i:i+2]))
    finally:JsonModelService.request_json=request;close_pools()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','normal','train','qualify','freeze','run']);p.add_argument('directory',type=Path);p.add_argument('--effect-gate',type=Path)
    a=p.parse_args();out=a.directory.resolve()
    if a.stage=='prepare':
        if a.effect_gate is None:p.error('prepare requires an explicit --effect-gate')
        prepare(out,a.effect_gate.resolve())
    else:globals()[a.stage](out)

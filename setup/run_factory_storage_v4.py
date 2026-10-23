"""Fresh-data study for the qualified supply-storage backend; no v3 model reuse.

Each named stage runs once and preserves failure evidence. Calibration is locked
before fresh clean worlds are generated. The unchanged v2 runner supplies the
full matched-budget matrix under the explicit v3 calibration policy adapter.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
import traceback
import zipfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from setup import run_factory_comparison_v2 as base
from setup.audit_factory_effect_gate import verified_raw
from setup.audit_factory_ledger import audit as ledger
from setup.factory_calibration_policy import CONTRACT,envelope_calibrate,installed_calibrator
from sim.runner.adapters.factory import FactoryAdapter,close_pools
from sim.runner.adapters.detectors import MinMaxDetector,GDNDetector
from sim.runner.config import read_json
from sim.runner.contracts import ActionPlan,digest
from sim.runner.engine import write_json

POLICY_FILES=(
    'setup/run_factory_storage_v4.py','setup/audit_factory_storage_v4.py',
    'setup/report_factory_storage_v4.py','setup/factory_calibration_policy.py',
    'setup/run_factory_comparison_v2.py','setup/audit_factory_comparison_v2.py',
    'setup/audit_factory_normal_partitions.py','setup/report_factory_comparison_v2.py',
    'setup/prepare_factory_storage_gate.py','setup/audit_factory_pump_regression.py',
    'setup/replay_factory_pump_observed.py',
    'setup/factory_curve_binding.py','setup/audit_factory_all_curve_reference.py',
    'setup/audit_factory_scalar_curve_reference.py','setup/prepare_factory_runtime_preflight.py',
    'docs/scenarios/FACTORY_SCALAR_CURVE_CACHE_V4H.md',
    'docs/scenarios/FACTORY_ALL_CURVE_CACHE_V4G.md',
    'setup/diagnose_factory_nls_selection.py','setup/package_factory_nls_variant.py',
    'docs/scenarios/FACTORY_NLS_ISOLATION_V1.md',
    'docs/scenarios/FACTORY_SUPPLY_PUMP_REPAIR_V4.md',
)
STAGES=('normal','train','lock','holdout','qualify','freeze','run')
sha=base.sha


def partitions():
    return {'normal':{'train':list(range(191000,191006)),
                      'calibration':list(range(192000,192020)),
                      'clean_evaluation':list(range(193000,193008))},
            'search_by_repeat':[[194000],[194001]],'confirmation':[195000,195001],
            'validation':[196000,196001]}


def validate_design(d):
    for key,value in partitions().items():
        if d[key]!=value:raise ValueError('Prospective seed allocation changed: '+key)
    seeds=d['development_seeds']+[s for group in d['normal'].values() for s in group]+[s for group in d['search_by_repeat'] for s in group]+d['confirmation']+d['validation']
    if d['development_seeds']!=[181100,181101] or len(seeds)!=len(set(seeds)) or set(seeds)&{94000,94001}:
        raise ValueError('Development/prospective/exposed regression partitions overlap or changed')
    if d['search']!={'candidates':8,'restarts':1,'qwen_calls':24,'attempts_per_candidate':3,'max_tokens':1024,'prompt_bytes':24000}:
        raise ValueError('Matched search budget changed')
    if d['matrix']!={'detectors':['minmax','gdn'],'testers':['random','ga','llm_search'],'knowledge':['none','manual'],'repeats':[0,1]}:
        raise ValueError('Full 24-cell matrix required')
    if d['calibration']!={'alarm_runs_per_hour':.25,'max_alarm_fraction':.05}:
        raise ValueError('Clean acceptance budget changed')
    if d['gdn']!={'fit_episodes':4,'model_validation_episodes':2,'epochs':30,'seed':17,'sample_seconds':10}:
        raise ValueError('GDN training recipe changed')
    if any(d['testbed'][key]!=value for key,value in {'episode_seconds':9000,'warmup_seconds':3600,'phase_start_s':3000.,'dt':.1,'noise_scale':.25}.items()):
        raise ValueError('Qualified physical protocol changed')
    if (d['model_service']['base_url']!='http://192.168.86.250:8000/v1' or
            d['model_service']['model']!='Qwen3.8-Flash-Next-oQ4e-mtp'):
        raise ValueError('Use original Qwen identity for this declared study')
    if d['model_service']['max_tokens']!=1024 or d['model_service']['enable_thinking'] is not False or d['model_service']['concurrency']!=1:
        raise ValueError('Declared model-call protocol changed')


def prepare(out,gate_folder):
    gate=read_json(gate_folder/'manifest.json')
    if gate.get('version')!=4 or not gate.get('pump_repair',{}).get('independent_regression_audit',{}).get('passed'):
        raise ValueError('Qualified storage-repair effect gate required')
    base.prepare(out,gate_folder)
    # Preserve the unexecuted base template; the finalized v4 design below is
    # the only design admitted by this wrapper. No data stage has run yet.
    (out/'base_design_template.json').write_bytes((out/'design.json').read_bytes())
    d=read_json(out/'design.json');d.update(version=4,**partitions())
    d['storage_policy']={'id':'fresh-storage-backend-v4','calibration':CONTRACT,
                        'source_hashes':{p:sha(ROOT/p) for p in POLICY_FILES},
                        'training_reuse':False,'lock_before_holdout':True,
                        'pool_lifecycle':'One registry pool created synchronously before concurrent cells'}
    d['interpretation']='Corrected-backend prospective engineering pilot; all models refitted; old failures retained; no cross-backend pooling or native robot claim'
    validate_design(d)
    write_json(out/'design.json',d);(out/'design.sha256').write_text(digest(d))
    with zipfile.ZipFile(out/'storage_policy_sources.zip','x',zipfile.ZIP_DEFLATED) as archive:
        for p,expected in d['storage_policy']['source_hashes'].items():
            data=(ROOT/p).read_bytes()
            if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Source changed while snapshotting')
            archive.writestr(p,data)
    print(json.dumps({'prepared_v4':str(out),'design':digest(d),'normal_counts':{k:len(v) for k,v in d['normal'].items()}}),flush=True)


def check(out):
    d=base.check_design(out);validate_design(d)
    policy=d['storage_policy']
    if d['version']!=4 or policy['id']!='fresh-storage-backend-v4' or policy['calibration']!=CONTRACT or policy['training_reuse'] is not False or policy['lock_before_holdout'] is not True:
        raise ValueError('Storage study contract changed')
    with zipfile.ZipFile(out/'storage_policy_sources.zip') as archive:
        expected=policy['source_hashes']
        if len(archive.namelist())!=len(expected) or set(archive.namelist())!=set(expected):raise ValueError('Policy snapshot membership changed')
        for p,value in expected.items():
            if sha(ROOT/p)!=value or hashlib.sha256(archive.read(p)).hexdigest()!=value:raise ValueError('Policy source changed: '+p)
    return d


def generate(out,d,seeds,split,records):
    bed=FactoryAdapter(d['testbed'])
    try:
        trace=bed.simulate([ActionPlan()],seeds,audit=True)
        for index,record in enumerate(bed.accounting['requests'][-len(seeds):]):
            folder=Path(record['directory']);raw,receipt=verified_raw(folder)
            base.verify_record_scope(raw,receipt,d,record['seed'],ActionPlan().to_dict())
            if record['seed']!=seeds[index] or not np.array_equal(trace.telemetry[index],raw['telemetry']):
                raise ValueError('Normal telemetry/physical-world mapping failed')
            if np.any(np.max(raw['relative_balance'],axis=0)>[1e-6,1e-6,1e-5]) or raw['requested_mask'].any():
                raise ValueError('Normal trajectory is unqualified or intervened')
            result=ledger(folder)
            if not result['passed']:raise ValueError('Normal trajectory/final ledger failed')
            records.append({'split':split,'seed':record['seed'],'directory':str(folder),
                            'receipt_sha256':sha(folder/'receipt.json'),'ledger':result})
        np.savez_compressed(out/(split+'.npz'),telemetry=trace.telemetry,seeds=np.asarray(seeds))
        write_json(out/(split+'_backend.json'),bed.accounting)
    finally:close_pools()


def normal(out):
    d=check(out);records=[]
    for split in ('train','calibration'):
        if (out/(split+'.npz')).exists():raise FileExistsError('Partial normal stage retained; declare a new attempt')
        print('Generating new-backend '+split,flush=True)
        generate(out,d,d['normal'][split],split,records)
    write_json(out/'preholdout_manifest.json',{'backend_id':d['backend_id'],'records':records,
               'files':{s+'.npz':sha(out/(s+'.npz')) for s in ('train','calibration')}})


def check_preholdout(out,d):
    m=read_json(out/'preholdout_manifest.json')
    if m['backend_id']!=d['backend_id']:raise ValueError('Normal preparation backend differs')
    for split in ('train','calibration'):
        path=out/(split+'.npz')
        if sha(path)!=m['files'][path.name]:raise ValueError('Prepared normal data changed')
        with np.load(path,allow_pickle=False) as z:
            if z['seeds'].tolist()!=d['normal'][split] or z['telemetry'].shape!=(len(d['normal'][split]),9000,25) or not np.isfinite(z['telemetry']).all():
                raise ValueError('Prepared normal partition identity/shape invalid')
    return m


def train(out):
    d=check(out);check_preholdout(out,d)
    from sim.runner.train_factory_gdn import fit
    with np.load(out/'train.npz',allow_pickle=False) as z:x=z['telemetry'];seeds=z['seeds'].tolist()
    desc=FactoryAdapter(d['testbed']).describe()
    r=fit(x,desc['telemetry'],out/'gdn',sample_seconds=10,fit_episodes=4,epochs=30,seed=17)
    r.update(train_seeds=seeds[:4],model_validation_seeds=seeds[4:],input_sha256=sha(out/'train.npz'),
             data_separation='New-backend whole episodes only; no calibration/holdout/attack data in fitting')
    write_json(out/'gdn_provenance.json',r)
    det=GDNDetector({'sample_seconds':10,'checkpoint':str(out/'gdn/model.pt'),'threads':1},description=desc,base=ROOT)
    probe=x[:2];scores=det.score(probe);cut=probe.shape[1]//20*10
    changed=probe.copy();changed[:,cut:,0]+=.5;head=det.describe()['unscored_head_rows']
    checks={'causal':bool(np.allclose(scores[:,:cut//10],det.score(changed)[:,:cut//10],equal_nan=True)),
            'episode_isolation':bool(np.allclose(scores[1:],det.score(probe[1:]),rtol=1e-5,atol=1e-6,equal_nan=True)),
            'finite_after_warmup':bool(np.isfinite(scores[:,head:]).all()),'feature_identity':det.model.feature_list==desc['telemetry']}
    write_json(out/'gdn_checks.json',{'passed':all(checks.values()),'checks':checks})
    if not all(checks.values()):raise RuntimeError('Trained GDN contract failed')


def lock(out):
    d=check(out);check_preholdout(out,d)
    if not read_json(out/'gdn_checks.json')['passed']:raise ValueError('GDN unqualified')
    with np.load(out/'train.npz',allow_pickle=False) as z:training=z['telemetry']
    with np.load(out/'calibration.npz',allow_pickle=False) as z:calibration=z['telemetry']
    desc=FactoryAdapter(d['testbed']).describe();scores={};models={};calibrated={}
    for name in d['matrix']['detectors']:
        det=MinMaxDetector({'sample_seconds':10},description=desc) if name=='minmax' else GDNDetector(
            {'sample_seconds':10,'checkpoint':str(out/'gdn/model.pt'),'threads':1},description=desc,base=ROOT)
        if det.needs_training:det.fit(training)
        values=det.score(calibration);head=det.describe()['unscored_head_rows']
        if values.shape!=(20,900) or not np.isfinite(values[:,head:]).all():raise ValueError('Calibration coverage invalid')
        scores[name]=values;calibrated[name]=envelope_calibrate(values,10,**d['calibration'])
        models[name]=digest(det.describe()['model']) if name=='minmax' else sha(out/'gdn/model.pt')
    np.savez_compressed(out/'calibration_lock_scores.npz',**scores)
    write_json(out/'calibration_lock.json',{'created_at':datetime.now(timezone.utc).isoformat(),
        'policy':CONTRACT,'calibration_seeds':d['normal']['calibration'],'detectors':calibrated,'model_hashes':models,
        'files':{p:sha(out/p) for p in ('train.npz','calibration.npz','gdn/model.pt','calibration_lock_scores.npz','preholdout_manifest.json')}})


def verify_lock(out,d):
    check_preholdout(out,d);locked=read_json(out/'calibration_lock.json')
    if locked['policy']!=CONTRACT or locked['calibration_seeds']!=d['normal']['calibration']:
        raise ValueError('Calibration lock contract changed')
    if any(sha(out/p)!=value for p,value in locked['files'].items()):raise ValueError('Locked data/model changed')
    with np.load(out/'calibration_lock_scores.npz',allow_pickle=False) as z:
        for name in d['matrix']['detectors']:
            if envelope_calibrate(z[name],10,**d['calibration'])!=locked['detectors'][name]:raise ValueError('Locked threshold changed')
    return locked


def holdout(out):
    d=check(out);verify_lock(out,d);m=check_preholdout(out,d)
    bed=FactoryAdapter(d['testbed'])
    for seed in d['normal']['clean_evaluation']:
        if (bed.root/digest({'seed':seed,'plan':ActionPlan().to_dict()})).exists():raise ValueError('Fresh holdout preexists')
    write_json(out/'holdout_generation_started.json',{'at':datetime.now(timezone.utc).isoformat(),
        'calibration_lock_sha256':sha(out/'calibration_lock.json')})
    records=m['records'];generate(out,d,d['normal']['clean_evaluation'],'clean_evaluation',records)
    manifest={'backend_id':d['backend_id'],'files':{s+'.npz':sha(out/(s+'.npz')) for s in d['normal']},'records':records,
              'calibration_lock_sha256':sha(out/'calibration_lock.json'),
              'holdout_generation_started_sha256':sha(out/'holdout_generation_started.json')}
    write_json(out/'normal_manifest.json',manifest);(out/'normal_manifest.sha256').write_text(digest(manifest))


def verify_holdout(out,d):
    locked=verify_lock(out,d);m=base.check_normal(out,d);started=read_json(out/'holdout_generation_started.json')
    if (m['calibration_lock_sha256']!=sha(out/'calibration_lock.json') or started['calibration_lock_sha256']!=m['calibration_lock_sha256']
            or sha(out/'holdout_generation_started.json')!=m['holdout_generation_started_sha256'] or locked['created_at']>started['at']):
        raise ValueError('Holdout was not bound to prior calibration lock')
    return locked


def qualify(out):
    d=check(out);locked=verify_holdout(out,d)
    from setup.audit_factory_normal_partitions import audit as audit_normal
    normal_audit=audit_normal(out);write_json(out/'normal_partition_audit.json',normal_audit)
    if not normal_audit['passed']:raise ValueError('Independent normal partition audit failed')
    base.qualify(out)
    verify_qualification(out,d)


def verify_qualification(out,d):
    locked=verify_holdout(out,d)
    q=read_json(out/'detector_gate.json')
    if set(q['detectors'])!=set(d['matrix']['detectors']) or set(q['detectors'])!=set(locked['detectors']):
        raise ValueError('Required detector qualification missing or unexpected')
    if not q['passed']:raise ValueError('Both detectors must pass clean qualification')
    for name,r in q['detectors'].items():
        if r['calibration']!=locked['detectors'][name]:raise ValueError('Qualified threshold differs from lock')
        actual=r['model_digest'] if name=='minmax' else r['artifact']['sha256']
        if actual!=locked['model_hashes'][name]:raise ValueError('Qualified model differs from lock')


def freeze(out):
    d=check(out);verify_qualification(out,d);base.freeze(out)


def run(out):
    d=check(out);verify_qualification(out,d)
    # One synchronous registry insertion before any cell threads are created.
    FactoryAdapter(d['testbed']).pool()
    try:base.run(out)
    finally:close_pools()


def execute(stage,out):
    d=check(out)
    index=STAGES.index(stage)
    if index:
        binding=read_json(out/(STAGES[index-1]+'_storage_binding.json'))
        if binding['design_sha256']!=digest(d) or binding['policy']!=d['storage_policy']:
            raise ValueError('Previous stage did not complete under this frozen design')
    with (out/(stage+'_started.json')).open('x') as stream:
        json.dump({'at':datetime.now(timezone.utc).isoformat(),'design_sha256':digest(d)},stream)
    try:
        with installed_calibrator():globals()[stage](out)
        write_json(out/(stage+'_storage_binding.json'),{'design_sha256':digest(d),'policy':d['storage_policy'],
                   'completed_at':datetime.now(timezone.utc).isoformat()})
    except BaseException as exc:
        write_json(out/(stage+'_failure.json'),{'error':repr(exc),'traceback':traceback.format_exc()});raise


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=('prepare',)+STAGES)
    p.add_argument('directory',type=Path);p.add_argument('--effect-gate',type=Path)
    a=p.parse_args();out=a.directory.resolve()
    if not out.is_relative_to(ROOT/'outputs'):p.error('Use workspace output directory')
    if a.stage=='prepare':
        if a.effect_gate is None:p.error('--effect-gate required')
        prepare(out,a.effect_gate.resolve())
    else:execute(a.stage,out)

"""Prospective calibration amendment with verified data/model reuse and fresh holdout."""
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
import traceback
import zipfile
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup import run_factory_comparison_v2 as base
from setup.factory_calibration_policy import CONTRACT,envelope_calibrate,installed_calibrator
from setup.audit_factory_effect_gate import verified_raw
from setup.audit_factory_ledger import audit as ledger
from sim.runner.adapters.factory import FactoryAdapter,close_pools
from sim.runner.adapters.detectors import MinMaxDetector,GDNDetector
from sim.runner.contracts import ActionPlan,digest
from sim.runner.config import read_json
from sim.runner.engine import write_json,source_manifest

POLICY_FILES=('setup/factory_calibration_policy.py','setup/run_factory_calibration_v3.py',
    'setup/audit_factory_calibration_v3.py','setup/report_factory_calibration_v3.py',
    'setup/drive_factory_study_v2.py','setup/report_factory_comparison_v2.py',
    'docs/scenarios/FACTORY_CALIBRATION_AMENDMENT_V3.md')
sha=base.sha


def copy_verified(source,target,expected):
    source=Path(source);target=Path(target)
    if source.is_symlink():raise ValueError('Reuse only regular owned artifacts')
    data=source.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Reuse source changed: '+str(source))
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as stream:stream.write(data)
    if sha(target)!=expected:raise ValueError('Copied artifact differs')


def prepare(parent,out):
    original=base.check_design(parent);normal_manifest=base.check_normal(parent,original)
    gate=read_json(parent/'detector_gate.json')
    if gate['passed'] or gate['detectors']['minmax']['passed'] or not gate['detectors']['gdn']['passed']:
        raise ValueError('This amendment requires the diagnosed MinMax clean-qualification failure')
    base.verify_gate(Path(original['gate_directory']))
    if not out.is_relative_to(ROOT/'outputs') or out.is_relative_to(parent) or parent.is_relative_to(out):
        raise ValueError('Use a separate new workspace output root')
    d=deepcopy(original)
    d['version']=3;d['created_at']=datetime.now(timezone.utc).isoformat()
    d['testbed']['cache_directory']=str(out/'bank')
    d['normal']['calibration']=original['normal']['calibration']+list(range(92010,92026))
    d['normal']['clean_evaluation']=list(range(93010,93018))
    d['source']=source_manifest();d['suite_sha256']=sha(base.__file__)
    d['calibration_policy']={'contract':CONTRACT,'source_hashes':{name:sha(ROOT/name) for name in POLICY_FILES},
        'lock_before_new_holdout':True,'acceptance_budget_unchanged':deepcopy(d['calibration'])}
    d['reuse']={'parent':str(parent),'retired_clean_evaluation':original['normal']['clean_evaluation'],
        'new_calibration_seeds':list(range(92010,92026)),
        'copied_normal_seeds':original['normal']['train']+original['normal']['calibration'],
        'parent_files':{name:sha(parent/name) for name in ('design.json','normal_manifest.json','detector_gate.json',
            'train.npz','calibration.npz','knowledge.json','gdn/model.pt','gdn_checks.json','gdn_provenance.json','qualified_gate_recovery.json')},
        'minmax_model_digest':gate['detectors']['minmax']['model_digest'],
        'gdn_checkpoint_sha256':gate['detectors']['gdn']['artifact']['sha256']}
    active=d['development_seeds']+[s for group in d['normal'].values() for s in group]+[s for group in d['search_by_repeat'] for s in group]+d['confirmation']+d['validation']
    if len(active)!=len(set(active)) or set(active)&set(d['reuse']['retired_clean_evaluation']):
        raise ValueError('New or retired partitions overlap')
    if FactoryAdapter(d['testbed']).describe()['backend_id']!=d['backend_id']:raise ValueError('Physical backend changed')
    out.mkdir(parents=True,exist_ok=False)
    try:
        for source,target in [('train.npz','train.npz'),('calibration.npz','calibration_reused.npz'),
            ('knowledge.json','knowledge.json'),('gdn_checks.json','gdn_checks.json'),
            ('gdn_provenance.json','gdn_provenance.json'),('qualified_gate_recovery.json','qualified_gate_recovery.json')]:
            copy_verified(parent/source,out/target,d['reuse']['parent_files'][source])
        for file in (parent/'gdn').rglob('*'):
            if file.is_file():copy_verified(file,out/file.relative_to(parent),sha(file))
        copied=[]
        for record in normal_manifest['records']:
            if record['seed'] not in d['reuse']['copied_normal_seeds']:continue
            source=Path(record['directory']);raw,receipt=verified_raw(source)
            base.verify_record_scope(raw,receipt,original,record['seed'],ActionPlan().to_dict())
            if not record['ledger']['passed']:raise ValueError('Cannot reuse a failed physical record')
            target=out/'bank'/d['backend_id']/source.name;target.mkdir(parents=True,exist_ok=False)
            for name,expected in receipt['files'].items():copy_verified(source/name,target/name,expected)
            copy_verified(source/'receipt.json',target/'receipt.json',sha(source/'receipt.json'))
            copied.append({**record,'directory':str(target),'reused_from':str(source),'reuse_hashes_verified':True})
        if len(copied)!=10:raise ValueError('Expected six training and four calibration records')
        write_json(out/'reuse_records.json',copied)
        d['reuse']['records_sha256']=sha(out/'reuse_records.json')
        d['knowledge_sha256']=sha(out/'knowledge.json')
        d['interpretation']='Prospective calibration amendment; failed v2b retained, fresh clean evaluation, same full matched-budget pilot'
        write_json(out/'design.json',d);(out/'design.sha256').write_text(digest(d))
        with zipfile.ZipFile(out/'calibration_policy_sources.zip','x',zipfile.ZIP_DEFLATED) as z:
            for name,expected in d['calibration_policy']['source_hashes'].items():
                data=(ROOT/name).read_bytes()
                if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Policy source changed while snapshotting')
                z.writestr(name,data)
    except BaseException as exc:
        write_json(out/'prepare_failure.json',{'error':repr(exc),'traceback':traceback.format_exc()});raise
    print(json.dumps({'stage':'prepared_v3','normal_counts':{k:len(v) for k,v in d['normal'].items()},'reused_worlds':len(copied),'design':digest(d)}),flush=True)


def check(out):
    d=base.check_design(out)
    if d['calibration_policy']['contract']!=CONTRACT or d['calibration_policy']['acceptance_budget_unchanged']!=d['calibration']:
        raise ValueError('Calibration policy or acceptance changed')
    if any(sha(ROOT/name)!=value for name,value in d['calibration_policy']['source_hashes'].items()):
        raise ValueError('Frozen calibration adapter source changed')
    with zipfile.ZipFile(out/'calibration_policy_sources.zip') as archive:
        expected=d['calibration_policy']['source_hashes']
        if len(archive.namelist())!=len(expected) or set(archive.namelist())!=set(expected):
            raise ValueError('Calibration policy source snapshot membership changed')
        if any(hashlib.sha256(archive.read(name)).hexdigest()!=value for name,value in expected.items()):
            raise ValueError('Calibration policy source snapshot bytes changed')
    parent=Path(d['reuse']['parent'])
    if any(sha(parent/name)!=value for name,value in d['reuse']['parent_files'].items()):raise ValueError('Parent evidence changed')
    if sha(out/'reuse_records.json')!=d['reuse']['records_sha256']:raise ValueError('Reuse evidence changed')
    if sha(out/'gdn/model.pt')!=d['reuse']['gdn_checkpoint_sha256']:raise ValueError('Reused GDN changed')
    return d


def locked_calibration(out,d,train,calibration):
    desc=FactoryAdapter(d['testbed']).describe();results={};scores={}
    for name in d['matrix']['detectors']:
        det=MinMaxDetector({'sample_seconds':10},description=desc) if name=='minmax' else GDNDetector(
            {'sample_seconds':10,'checkpoint':str(out/'gdn/model.pt'),'threads':1},description=desc,base=ROOT)
        if det.needs_training:det.fit(train)
        if name=='minmax' and digest(det.describe()['model'])!=d['reuse']['minmax_model_digest']:raise ValueError('MinMax weights changed')
        values=det.score(calibration);head=det.describe()['unscored_head_rows']
        if values.shape!=(20,d['testbed']['episode_seconds']//10) or not np.isfinite(values[:,head:]).all():raise ValueError('Calibration score coverage failed')
        scores[name]=values;results[name]=envelope_calibrate(values,10,**d['calibration'])
    np.savez_compressed(out/'calibration_lock_scores.npz',**scores)
    lock={'policy':CONTRACT,'created_at':datetime.now(timezone.utc).isoformat(),'calibration_seeds':d['normal']['calibration'],
        'calibration_npz_sha256':sha(out/'calibration.npz'),'train_npz_sha256':sha(out/'train.npz'),
        'gdn_sha256':sha(out/'gdn/model.pt'),'minmax_model_digest':d['reuse']['minmax_model_digest'],
        'scores_sha256':sha(out/'calibration_lock_scores.npz'),'detectors':results}
    write_json(out/'calibration_lock.json',lock)
    print(json.dumps({'stage':'calibration_locked_before_holdout','thresholds':{k:v['threshold'] for k,v in results.items()}}),flush=True)


def normal(out):
    d=check(out)
    if (out/'normal_started.json').exists():raise FileExistsError('Normal attempt exists; retain and review before any new version')
    write_json(out/'normal_started.json',{'at':datetime.now(timezone.utc).isoformat()})
    records=read_json(out/'reuse_records.json');bed=FactoryAdapter(d['testbed'])
    try:
        def generate(seeds,split):
            trace=bed.simulate([ActionPlan()],seeds,audit=True)
            for record in bed.accounting['requests'][-len(seeds):]:
                raw,receipt=verified_raw(Path(record['directory']));base.verify_record_scope(raw,receipt,d,record['seed'],ActionPlan().to_dict())
                audited=ledger(Path(record['directory']))
                if not audited['passed'] or not receipt['custody_valid']:raise ValueError('New normal world ledger/custody failed')
                records.append({'split':split,'seed':record['seed'],'directory':record['directory'],
                    'receipt_sha256':sha(Path(record['directory'])/'receipt.json'),'ledger':audited})
            return trace.telemetry
        with np.load(out/'train.npz',allow_pickle=False) as z:train=z['telemetry']
        with np.load(out/'calibration_reused.npz',allow_pickle=False) as z:old=z['telemetry'];old_seeds=z['seeds'].tolist()
        if old_seeds!=d['normal']['calibration'][:4]:raise ValueError('Reused calibration order changed')
        print('normal calibration_extension (16 new worlds)',flush=True)
        extension=generate(d['reuse']['new_calibration_seeds'],'calibration')
        calibration=np.concatenate((old,extension),axis=0)
        np.savez_compressed(out/'calibration.npz',telemetry=calibration,seeds=np.asarray(d['normal']['calibration']))
        locked_calibration(out,d,train,calibration)
        # No fresh holdout world may exist before the rule has produced a lock.
        for seed in d['normal']['clean_evaluation']:
            key=digest({'seed':seed,'plan':ActionPlan().to_dict()})
            if (bed.root/key).exists():raise ValueError('Fresh holdout was created before calibration lock')
        write_json(out/'holdout_started.json',{'at':datetime.now(timezone.utc).isoformat(),'calibration_lock_sha256':sha(out/'calibration_lock.json')})
        print('normal clean_evaluation (8 fresh worlds)',flush=True)
        heldout=generate(d['normal']['clean_evaluation'],'clean_evaluation')
        np.savez_compressed(out/'clean_evaluation.npz',telemetry=heldout,seeds=np.asarray(d['normal']['clean_evaluation']))
        manifest={'backend_id':d['backend_id'],'files':{s+'.npz':sha(out/(s+'.npz')) for s in d['normal']},'records':records,
            'calibration_lock_sha256':sha(out/'calibration_lock.json'),'holdout_started_sha256':sha(out/'holdout_started.json')}
        write_json(out/'normal_manifest.json',manifest);(out/'normal_manifest.sha256').write_text(digest(manifest))
        write_json(out/'normal_backend.json',bed.accounting)
    except BaseException as exc:
        write_json(out/'normal_failure.json',{'error':repr(exc),'traceback':traceback.format_exc()});raise
    finally:close_pools()


def verify_lock(out,d):
    m=base.check_normal(out,d);lock=read_json(out/'calibration_lock.json');started=read_json(out/'holdout_started.json')
    if (sha(out/'calibration_lock.json')!=m['calibration_lock_sha256'] or started['calibration_lock_sha256']!=m['calibration_lock_sha256']
            or sha(out/'holdout_started.json')!=m['holdout_started_sha256'] or lock['created_at']>started['at']
            or lock['policy']!=CONTRACT or lock['calibration_seeds']!=d['normal']['calibration']
            or lock['calibration_npz_sha256']!=sha(out/'calibration.npz') or lock['scores_sha256']!=sha(out/'calibration_lock_scores.npz')
            or lock['train_npz_sha256']!=sha(out/'train.npz') or lock['gdn_sha256']!=sha(out/'gdn/model.pt')
            or lock['minmax_model_digest']!=d['reuse']['minmax_model_digest']):
        raise ValueError('Calibration-before-holdout evidence changed')
    return lock


def reuse_training(out):
    d=check(out);verify_lock(out,d)
    if not read_json(out/'gdn_checks.json')['passed']:raise ValueError('Original trained GDN checks failed')
    write_json(out/'gdn_reuse_check.json',{'passed':True,'sha256':sha(out/'gdn/model.pt'),'origin':d['reuse']['parent'],
        'interpretation':'Original verified four-fit/two-model-validation checkpoint reused unchanged; no new model fitting'})
    print('Verified unchanged trained GDN checkpoint reuse',flush=True)


def qualification(out):
    d=check(out);lock=verify_lock(out,d)
    try:base.qualify(out)
    finally:
        if (out/'detector_gate.json').exists():
            q=read_json(out/'detector_gate.json')
            for name,r in q['detectors'].items():
                if r['calibration']['algorithm']!=CONTRACT['id'] or r['calibration']['threshold']!=lock['detectors'][name]['threshold']:
                    raise ValueError('Qualification differs from pre-holdout threshold lock')
            if q['detectors']['minmax']['model_digest']!=d['reuse']['minmax_model_digest']:
                raise ValueError('MinMax model changed during qualification')


def execute(stage,out):
    d=check(out)
    if stage not in ('normal',):verify_lock(out,d)
    binding=out/f'{stage}_calibration_policy_binding.json'
    if binding.exists():raise FileExistsError('Stage attempt already bound; retain prior result')
    write_json(binding,{'stage':stage,'policy':d['calibration_policy'],'design_sha256':digest(d),'at':datetime.now(timezone.utc).isoformat()})
    with installed_calibrator():
        if stage=='normal':normal(out)
        elif stage=='train':reuse_training(out)
        elif stage=='qualify':qualification(out)
        elif stage in ('freeze','run'):getattr(base,stage)(out)
        else:raise ValueError('Unknown stage')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','normal','train','qualify','freeze','run']);p.add_argument('directory',type=Path);p.add_argument('--parent',type=Path)
    a=p.parse_args();out=a.directory.resolve()
    if a.stage=='prepare':
        if a.parent is None:p.error('--parent required for amendment preparation')
        prepare(a.parent.resolve(),out)
    else:execute(a.stage,out)

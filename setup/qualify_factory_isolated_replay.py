"""Overlap one fresh-from-zero replay with controls using a separate cache.

Prepare/fresh never writes the original gate cache. Finish is invoked only after
the original control process is terminal and its effect gate has passed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from sim.runner.adapters.factory import FactoryAdapter,close_pools
from sim.runner.contracts import ActionPlan,digest
from sim.runner.config import read_json
from sim.runner.engine import write_json
from setup.run_factory_effect_gate import load as load_gate
from setup.audit_factory_effect_gate import verified_raw
from setup.audit_factory_ledger import audit as ledger
from setup.run_factory_comparison_v2 import verify_record_scope


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(gate,out):
    m,bed=load_gate(gate)
    if not out.is_relative_to(ROOT/'outputs') or out.is_relative_to(gate) or gate.is_relative_to(out):
        raise ValueError('Use a separate workspace output root, outside the active gate')
    case=next(c for c in m['controls'] if c['name']=='shared_cooling');seed=m['seeds'][0]
    selected=next(r for r in read_json(gate/'cases/shared_cooling/result.json')['rows'] if r['seed']==seed)
    clean=next(r for r in read_json(gate/'cases/clean/result.json')['rows'] if r['seed']==seed)
    for row,plan in ((selected,case['plan']),(clean,ActionPlan().to_dict())):
        raw,receipt=verified_raw(Path(row['directory']));verify_record_scope(raw,receipt,m,seed,plan)
    spec={**m['testbed'],'cache_directory':str(out/'bank'),'workers':1}
    if FactoryAdapter(spec).describe()['backend_id']!=m['backend_id']:raise ValueError('Physical backend changed')
    dependencies=['setup/qualify_factory_isolated_replay.py','setup/run_factory_effect_gate.py',
        'setup/run_factory_comparison_v2.py','setup/audit_factory_effect_gate.py','setup/audit_factory_ledger.py']
    declaration={'gate':str(gate),'gate_manifest_sha256':sha(gate/'manifest.json'),
        'backend_id':m['backend_id'],'testbed':spec,'seed':seed,'plan':case['plan'],
        'fork_directory':selected['directory'],'clean_directory':clean['directory'],
        'fork_receipt_sha256':sha(Path(selected['directory'])/'receipt.json'),
        'clean_receipt_sha256':sha(Path(clean['directory'])/'receipt.json'),
        'dependency_hashes':{name:sha(ROOT/name) for name in dependencies},
        'scope':'One independent full-horizon fresh execution; original cache only read after all controls finish'}
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'manifest.json',declaration);(out/'manifest.sha256').write_text(digest(declaration))
    (out/'qualification_source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({'stage':'prepared','manifest':digest(declaration)}),flush=True)


def load(out):
    d=read_json(out/'manifest.json')
    if digest(d)!=(out/'manifest.sha256').read_text():raise ValueError('Replay declaration changed')
    if any(sha(ROOT/name)!=expected for name,expected in d['dependency_hashes'].items()):
        raise ValueError('Replay implementation changed')
    gate=Path(d['gate']);m,_=load_gate(gate)
    if sha(gate/'manifest.json')!=d['gate_manifest_sha256']:raise ValueError('Original gate changed')
    for label in ('fork','clean'):
        if sha(Path(d[label+'_directory'])/'receipt.json')!=d[label+'_receipt_sha256']:
            raise ValueError('Original completed record changed')
    return d,m


def checks_for(d,m,fresh,record):
    fork,fr=verified_raw(Path(d['fork_directory']));clean,cr=verified_raw(Path(d['clean_directory']))
    saved,receipt=verified_raw(Path(record['directory']))
    verify_record_scope(saved,receipt,m,d['seed'],d['plan'])
    verify_record_scope(fork,fr,m,d['seed'],d['plan'])
    verify_record_scope(clean,cr,m,d['seed'],ActionPlan().to_dict())
    checks={'fresh_from_zero':receipt['fresh'] is True and not record['cache_hit'] and record['prefix_seconds']==0
             and record['simulated_seconds']==m['testbed']['episode_seconds'],
            'separate_fresh_record':Path(record['directory']).resolve()!=Path(d['fork_directory']).resolve(),
            'fresh_readback':set(saved)==set(fresh) and all(np.array_equal(saved[k],fresh[k]) for k in saved)}
    for key in fork:checks['fresh_'+key]=bool(np.allclose(fork[key],fresh[key],atol=1e-8,rtol=1e-10))
    checks['clean_prefix']=bool(np.array_equal(fork['telemetry'][:m['testbed']['warmup_seconds']],clean['telemetry'][:m['testbed']['warmup_seconds']]))
    ledgers={name:ledger(Path(path)) for name,path in [('fork',d['fork_directory']),('clean',d['clean_directory']),('fresh',record['directory'])]}
    checks['independent_ledgers']=all(v['passed'] for v in ledgers.values())
    return checks,ledgers,fork


def fresh(out):
    d,m=load(out)
    with (out/'fresh_started.json').open('x') as stream:json.dump({'pid':os.getpid(),'started_unix_s':time.time()},stream)
    result={'passed':False}
    try:
        bed=FactoryAdapter(d['testbed'])
        raw,meta=bed.pool().run(d['seed'],ActionPlan.from_dict(d['plan']),fresh=True)
        load(out)
        checks,ledgers,fork=checks_for(d,m,raw,meta)
        result.update(passed=all(checks.values()),checks=checks,ledgers=ledgers,fresh=meta,
            max_absolute_difference={k:float(np.max(np.abs(fork[k]-raw[k]))) for k in fork})
    except BaseException as exc:result['error']=repr(exc);raise
    finally:write_json(out/'fresh_result.json',result);close_pools()
    print(json.dumps({'stage':'isolated_fresh_complete','passed':result['passed'],'checks':result['checks']}),flush=True)


def finish(out):
    d,m=load(out);gate=Path(d['gate']);effect=read_json(gate/'effect_gate.json')
    if not effect['passed'] or not all(effect['checks'].values()):raise ValueError('Original effect gate must pass first')
    result=read_json(out/'fresh_result.json')
    if not result['passed']:raise ValueError('Isolated fresh replay did not pass')
    target=gate/'replay_gate.json'
    if target.exists():raise FileExistsError('Replay gate already exists; preserve original')
    final={'passed':False,'isolated_manifest':str(out/'manifest.json'),
        'isolated_manifest_sha256':sha(out/'manifest.json'),'isolated_fresh_result_sha256':sha(out/'fresh_result.json')}
    try:
        fresh_raw,_=verified_raw(Path(result['fresh']['directory']))
        checks,ledgers,fork=checks_for(d,m,fresh_raw,result['fresh'])
        pool=FactoryAdapter(m['testbed']).pool();plan=ActionPlan.from_dict(d['plan'])
        cached,meta=pool.run(d['seed'],plan);repeat,rmeta=pool.run(d['seed'],plan)
        _,cmeta=pool.run(d['seed'],ActionPlan())
        checks['existing_cache_hits']=all(r['cache_hit'] for r in (meta,rmeta,cmeta))
        checks['original_record_reused']=Path(meta['directory']).resolve()==Path(d['fork_directory']).resolve()
        for key in fork:checks['cache_'+key]=bool(np.array_equal(fork[key],cached[key]) and np.array_equal(fork[key],repeat[key]))
        final.update(passed=all(checks.values()),checks=checks,ledgers=ledgers,
            records={'fork':meta,'fresh':result['fresh'],'cache':rmeta,'clean':cmeta})
    except BaseException as exc:final['error']=repr(exc);raise
    finally:write_json(target,final);close_pools()
    print(json.dumps({'stage':'replay_gate_complete','passed':final['passed']}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','fresh','finish']);p.add_argument('directory',type=Path);p.add_argument('--gate',type=Path)
    a=p.parse_args()
    if a.stage=='prepare':
        if a.gate is None:p.error('--gate required for preparation')
        prepare(a.gate.resolve(),a.directory.resolve())
    else:globals()[a.stage](a.directory.resolve())

"""Actual FMI prefix/replay, isolation and independent ledger gate.

Use a new output folder. The cache is manifest-addressed and failed directories
are never replaced. This runs on Windows with WSL available.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sim.runner.adapters.factory import FactoryAdapter,close_pools
from sim.runner.contracts import ActionPlan,Segment
from sim.runner.engine import source_manifest,write_json
from setup.audit_factory_ledger import audit


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--seconds',type=int,default=4200);p.add_argument('--warmup',type=int,default=3600)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    params={'episode_seconds':a.seconds,'warmup_seconds':a.warmup,'dt':.1,'noise_scale':.25,
        'fmu':str(ROOT/'outputs/processnet_factory_me_dev_v1/ProcessNet.fmu'),
        'fmu_sha256':'a3878f7caeda7558b8ce4b060b418fd48252b3a167bb35fab93afd4299aaa418',
        'cache_directory':str(out/'bank'),'workers':4}
    write_json(out/'manifest.json',{'params':params,'source':source_manifest(),'criteria':{'replay_atol':1e-8,'replay_rtol':1e-10,
        'conservation_relative':[1e-6,1e-6,1e-5],'preserve_failures':True}})
    result={'passed':False};bed=FactoryAdapter(params);started=time.monotonic()
    try:
        pool=bed.pool();duration=min(600,a.seconds-a.warmup)
        attack=ActionPlan((Segment('service.enable','set',0.,a.warmup,duration),))
        # Two distinct seeds must be real plant worlds, not duplicated data.
        tasks={}
        with ThreadPoolExecutor(max_workers=3) as executor:
            for seed,plan,fresh,label in [(60100,attack,False,'fork_attack'),(60101,attack,True,'fresh_other_seed'),(60102,ActionPlan(),False,'clean_other_seed')]:
                tasks[label]=executor.submit(pool.run,seed,plan,fresh)
            records={k:f.result() for k,f in tasks.items()}
        fresh=pool.run(60100,attack,True);records['fresh_attack']=fresh
        clean=pool.run(60100,ActionPlan());records['clean']=clean
        repeat=pool.run(60100,attack);records['cache_repeat']=repeat
        checks={}
        for k,array in records['fork_attack'][0].items():
            checks['fresh_matches_fork_'+k]=bool(np.allclose(array,fresh[0][k],atol=1e-8,rtol=1e-10))
            checks['cache_exact_'+k]=bool(np.array_equal(array,repeat[0][k]))
        checks['prefix_is_clean']=bool(np.array_equal(records['fork_attack'][0]['telemetry'][:a.warmup],clean[0]['telemetry'][:a.warmup]))
        checks['independent_seed_changes_observations']=not bool(np.array_equal(records['fresh_other_seed'][0]['telemetry'],fresh[0]['telemetry']))
        ledgers={label:audit(Path(record[1]['directory'])) for label,record in records.items()}
        checks['independent_ledgers']=all(v['passed'] for v in ledgers.values())
        result.update(passed=all(checks.values()),checks=checks,ledgers=ledgers,records={k:v[1] for k,v in records.items()},
                      descriptive_shipped_kg={k:float(v[0]['shipped_kg'][-1]) for k,v in records.items()})
    except BaseException as exc:
        result['error']=repr(exc);raise
    finally:
        result['wall_seconds']=time.monotonic()-started;write_json(out/'audit.json',result);close_pools()
    print(json.dumps(result,indent=2));return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())

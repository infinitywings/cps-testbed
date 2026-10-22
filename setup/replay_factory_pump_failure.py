"""Full-window regression of the two exposed v3 pump-off failures on a new FMU.

This is developer regression evidence, not a prospective attack-search result.
Each output directory is new; original seeds, plans and failures are retained.
"""
import argparse
from concurrent.futures import as_completed
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys
import traceback

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from setup.audit_factory_ledger import audit as audit_ledger
from setup.audit_supply_pump_storage import audit as audit_component
from sim.runner.adapters.factory import FactoryAdapter,close_pools
from sim.runner.contracts import ActionPlan,Segment
from sim.runner.engine import source_manifest


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False),encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fmu',type=Path,required=True)
    parser.add_argument('--component-tests',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    component=audit_component(a.component_tests)
    if not component['passed']:raise ValueError('Component gate failed')
    fmu=a.fmu.resolve()
    if component['cases']['closed_nominal']['fmu_sha256']!=sha(fmu):raise ValueError('Regression FMU differs from qualified nominal')
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    plan=ActionPlan((Segment('command.waterPump','set',0.,3600,600),))
    diagnostic=ROOT/'outputs/factory_v3_zero_flow_diagnosis_20261022/diagnosis.json'
    original=json.loads(diagnostic.read_text())
    for seed in (94000,94001):
        if not any(c['seed']==seed and c['admitted_plan']==plan.to_dict() for c in original['cells']):
            raise ValueError('Original failed plan/seed not matched')
    spec={'fmu':str(fmu),'fmu_sha256':sha(fmu),'episode_seconds':9000,
          'warmup_seconds':3600,'phase_start_s':3000.,'dt':.1,'noise_scale':.25,
          'cache_directory':str(out/'bank'),'workers':2}
    bed=FactoryAdapter(spec)
    manifest={'at':datetime.now(timezone.utc).isoformat(),'spec':spec,'seeds':[94000,94001],
              'plan':plan.to_dict(),'original_diagnosis_sha256':sha(diagnostic),'component_gate':component,
              'source':source_manifest(),'script_sha256':sha(Path(__file__)),
              'scope':'Exposed regression seeds, excluded from future prospective partitions; no detector or comparative ranking'}
    save(out/'manifest.json',manifest)
    results=[]
    try:
        pool=bed.pool()
        futures={pool.executor.submit(pool.run,s,plan):s for s in manifest['seeds']}
        for future in as_completed(futures):
            seed=futures[future]
            raw,record=future.result()
            folder=Path(record['directory']);receipt=json.loads((folder/'receipt.json').read_text())
            for name,expected in receipt['files'].items():
                if sha(folder/name)!=expected:raise ValueError('Physical receipt hash mismatch')
            ledger=audit_ledger(folder)
            temp=[];post_flow=[];first=None;storage_m=0.;storage_e=0.;off_seen=False;minimum_flow=0.
            with gzip.open(folder/'native_trace.jsonl.gz','rt',encoding='utf-8') as stream:
                for line in stream:
                    row=json.loads(line);s=row['physical'];t=row['time_s']
                    if first is None:first=s
                    temp.append(s['supplyPumpT'])
                    minimum_flow=min(minimum_flow,s['supplyPumpFlow'])
                    storage_m=max(storage_m,abs(s['waterMass']-s['supplyTankM']-s['supplyPumpM']))
                    storage_e=max(storage_e,abs(s['waterE']-s['supplyTankU']-s['supplyPumpU']))
                    if 3630<t<4190 and s['supplyPumpFlow']<1e-5:off_seen=True
                    if t>4200:post_flow.append(s['supplyPumpFlow'])
            checks={'full_horizon':abs(receipt['fmu_time_s']-9000)<1e-5,
                    'same_plan':receipt['plan']==plan.to_dict(),'seed':receipt['seed']==seed,
                    'finite_arrays':all(np.isfinite(v).all() for v in raw.values()),
                    'full_raw_coverage':raw['telemetry'].shape[0]==9000,
                    'trajectory_conservation':bool(np.all(np.max(raw['relative_balance'],axis=0)<=[1e-6,1e-6,1e-5])),
                    'independent_final_ledger':ledger['passed'],'custody':receipt['custody_valid'],
                    'initial_storage_mass':abs(first['supplyPumpM']-.5)<1e-10,
                    'pump_temperature_valid':272.15<=min(temp)<=max(temp)<=403.15,
                    'storage_mass_identity':storage_m<1e-8,'storage_energy_identity':storage_e<1e-6,
                    'no_reverse_supply_flow':minimum_flow>=-1e-8,
                    'zero_flow_observed':off_seen,'post_removal_flow_observed':bool(post_flow) and max(post_flow)>.01}
            result={'seed':seed,'passed':all(checks.values()),'checks':checks,'record':record,'ledger':ledger,
                    'pump_temperature_range_k':[min(temp),max(temp)],'max_storage_identity_error':[storage_m,storage_e],
                    'minimum_supply_flow_kg_s':minimum_flow,
                    'receipt_sha256':sha(folder/'receipt.json')}
            results.append(result);save(out/f'seed_{seed}.json',result)
            print(json.dumps({'seed':seed,'passed':result['passed'],'checks':checks}),flush=True)
        gate={'passed':len(results)==2 and all(r['passed'] for r in results),'results':results,'scope':manifest['scope']}
        save(out/'regression_gate.json',gate)
        return 0 if gate['passed'] else 1
    except BaseException as exc:
        save(out/'failure.json',{'error':repr(exc),'traceback':traceback.format_exc(),'completed_seeds':[r['seed'] for r in results]})
        raise
    finally:close_pools()


if __name__=='__main__':raise SystemExit(main())

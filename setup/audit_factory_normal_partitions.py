"""Independent NPZ-to-physical-record audit for completed factory normal data.

Read-only with respect to study inputs. Does not fit/calibrate detectors or infer
scientific validity from a successful simulation or a previously saved boolean.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from setup.run_factory_comparison_v2 import check_design,check_normal,verify_record_scope,sha
from setup.audit_factory_effect_gate import verified_raw
from setup.audit_factory_ledger import audit as audit_ledger
from sim.runner.contracts import ActionPlan,digest


def partition_records(design,manifest):
    expected={(split,seed) for split,seeds in design['normal'].items() for seed in seeds}
    seeds=[seed for group in design['normal'].values() for seed in group]
    rows=manifest['records'];keys=[(r['split'],r['seed']) for r in rows]
    if len(seeds)!=len(set(seeds)) or len(keys)!=len(set(keys)) or set(keys)!=expected:
        raise ValueError('Normal record membership is duplicate, missing, overlapping or unexpected')
    return {key:row for key,row in zip(keys,rows)}


def audit(out):
    d=check_design(out);m=check_normal(out,d);records=partition_records(d,m)
    lock_hash=None
    if 'calibration_policy' in d:
        from setup.run_factory_calibration_v3 import check,verify_lock
        check(out);verify_lock(out,d)
        lock_hash=sha(out/'calibration_lock.json')
    results=[]
    for split,seeds in d['normal'].items():
        with np.load(out/(split+'.npz'),allow_pickle=False) as data:
            for index,seed in enumerate(seeds):
                record=records[split,seed];directory=Path(record['directory'])
                raw,receipt=verified_raw(directory)
                verify_record_scope(raw,receipt,d,seed,ActionPlan().to_dict())
                ledger=audit_ledger(directory)
                checks={
                    'raw_telemetry_exact':bool(np.array_equal(data['telemetry'][index],raw['telemetry'])),
                    'receipt_identity':sha(directory/'receipt.json')==record['receipt_sha256'],
                    'no_intervention':not bool(raw['requested_mask'].any()) and not bool(raw['requested_values'].any()),
                    'trajectory_conservation':bool(np.all(np.max(raw['relative_balance'],axis=0)<=[1e-6,1e-6,1e-5])),
                    'independent_final_ledger':bool(ledger['passed']),
                    'saved_ledger_matches_reconstruction':ledger==record['ledger'],
                }
                results.append({'split':split,'seed':seed,'directory':str(directory),
                                'checks':checks,'passed':all(checks.values()),
                                'final_shipped_kg':float(raw['shipped_kg'][-1]),
                                'final_rejected_kg':float(raw['rejected_kg'][-1]),
                                'final_spill_kg':float(raw['spill_kg'][-1]),
                                'max_relative_balance':np.max(raw['relative_balance'],axis=0).tolist()})
    return {'at':datetime.now(timezone.utc).isoformat(),'passed':all(r['passed'] for r in results),
            'design_sha256':digest(d),'normal_manifest_sha256':sha(out/'normal_manifest.json'),
            'auditor_sha256':sha(__file__),'calibration_lock_sha256':lock_hash,
            'partitions':d['normal'],'record_count':len(results),'records':results,
            'scope':'Complete normal-data membership, order, source identity, raw telemetry and physical ledger audit. Detector qualification and search outcomes remain separate.'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise FileExistsError('Preserve prior audit')
    result=audit(a.directory.resolve())
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','partitions')}))
    raise SystemExit(0 if result['passed'] else 1)

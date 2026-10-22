"""Audit all corrected-backend outcomes and the pre-holdout calibration lock."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup.run_factory_storage_v4 import check,verify_holdout,STAGES,sha
from setup.audit_factory_comparison_v2 import audit as base_audit
from setup.factory_calibration_policy import CONTRACT,envelope_calibrate
from setup.audit_factory_normal_partitions import audit as audit_normal
from sim.runner.contracts import digest
from sim.runner.config import read_json


def audit(out):
    d=check(out);locked=verify_holdout(out,d)
    result=base_audit(out);q=read_json(out/'detector_gate.json');checks={}
    with np.load(out/'calibration_lock_scores.npz',allow_pickle=False) as saved:
        for name in d['matrix']['detectors']:
            expected=envelope_calibrate(saved[name],10,**d['calibration'])
            checks['locked_'+name]=expected==locked['detectors'][name]
            checks['qualified_'+name]=q['detectors'][name]['calibration']==expected
            model=q['detectors'][name]['model_digest'] if name=='minmax' else q['detectors'][name]['artifact']['sha256']
            checks['model_'+name]=model==locked['model_hashes'][name]
            with np.load(out/'frozen_detectors'/name/'scores.npz',allow_pickle=False) as z:
                checks['qualification_scores_'+name]=bool(np.allclose(z['calibration'],saved[name],rtol=1e-5,atol=1e-6,equal_nan=True))
        for row in result['records']:
            if row['status']!='complete':continue
            folder=out/'runs'/row['name'];report=read_json(folder/'report.json');name=row['detector']
            checks['cell_policy_'+row['name']]=report['calibration']==locked['detectors'][name]
            paths=list((folder/'traces').glob('*_calibration.npz'))
            if len(paths)!=1:raise ValueError('Expected one calibration trace')
            with np.load(paths[0],allow_pickle=False) as z:
                checks['cell_calibration_'+row['name']]=z['seeds'].tolist()==d['normal']['calibration'] and bool(np.allclose(z['scores'],saved[name],rtol=1e-5,atol=1e-6,equal_nan=True))
    for stage in STAGES:
        b=read_json(out/(stage+'_storage_binding.json'))
        checks['stage_binding_'+stage]=b['design_sha256']==digest(d) and b['policy']==d['storage_policy']
    provenance=read_json(out/'gdn_provenance.json')
    checks['new_training_data']=provenance['input_sha256']==sha(out/'train.npz') and provenance['train_seeds']==d['normal']['train'][:4] and provenance['model_validation_seeds']==d['normal']['train'][4:]
    normal=audit_normal(out);checks['independent_normal_reconstruction']=normal['passed']
    result.update(version=4,storage_policy_checks=checks,calibration_policy=CONTRACT,normal_data_audit=normal,
                  artifact_audit_passed=result['artifact_audit_passed'] and all(checks.values()))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(a.directory.resolve())
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({'passed':result['artifact_audit_passed'],'complete_cells':result['complete_cells'],'failed_cells':result['failed_cells'],'storage_policy_checks':result['storage_policy_checks']}))
    raise SystemExit(0 if result['artifact_audit_passed'] else 1)

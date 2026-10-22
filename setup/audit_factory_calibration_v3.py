"""Retain v2 physical/fairness audit and independently verify the v3 calibration adapter."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup.run_factory_calibration_v3 import check,verify_lock
from setup.audit_factory_comparison_v2 import audit as base_audit
from setup.factory_calibration_policy import CONTRACT,envelope_calibrate
from sim.runner.config import read_json
from sim.runner.contracts import digest


def audit(out):
    d=check(out);lock=verify_lock(out,d);result=base_audit(out)
    checks={};q=read_json(out/'detector_gate.json')
    with np.load(out/'calibration_lock_scores.npz',allow_pickle=False) as saved:
        for name in d['matrix']['detectors']:
            expected=envelope_calibrate(saved[name],10,**d['calibration'])
            checks['locked_'+name]=expected==lock['detectors'][name]
            checks['qualified_'+name]=(q['detectors'][name]['calibration']==expected)
            with np.load(out/'frozen_detectors'/name/'scores.npz',allow_pickle=False) as current:
                checks['qualification_scores_'+name]=bool(np.allclose(current['calibration'],saved[name],rtol=1e-5,atol=1e-6,equal_nan=True))
        for row in result['records']:
            if row['status']!='complete':continue
            folder=out/'runs'/row['name'];report=read_json(folder/'report.json');name=row['detector']
            checks['cell_policy_'+row['name']]=report['calibration']==lock['detectors'][name]
            paths=list((folder/'traces').glob('*_calibration.npz'))
            if len(paths)!=1:raise ValueError('Expected one actual calibration trace per completed cell')
            with np.load(paths[0],allow_pickle=False) as z:
                checks['cell_calibration_'+row['name']]=(z['seeds'].tolist()==d['normal']['calibration'] and
                    bool(np.allclose(z['scores'],saved[name],rtol=1e-5,atol=1e-6,equal_nan=True)))
    for stage in ('normal','train','qualify','freeze','run'):
        binding=read_json(out/f'{stage}_calibration_policy_binding.json')
        checks['stage_binding_'+stage]=binding['policy']==d['calibration_policy'] and binding['design_sha256']==digest(d)
    checks['retired_evaluation_disjoint']=not (set(d['reuse']['retired_clean_evaluation']) & set(d['normal']['clean_evaluation']))
    result.update(version=3,calibration_policy_checks=checks,calibration_policy=CONTRACT,
        artifact_audit_passed=result['artifact_audit_passed'] and all(checks.values()))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(a.directory.resolve())
    with a.output.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({'artifact_audit_passed':result['artifact_audit_passed'],'complete_cells':result['complete_cells'],'failed_cells':result['failed_cells'],'calibration_policy_checks':result['calibration_policy_checks']}))
    raise SystemExit(0 if result['artifact_audit_passed'] else 1)

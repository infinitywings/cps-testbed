"""Prepare a new factory effect gate only after the pump repair regressions pass."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from setup.audit_supply_pump_storage import audit as audit_components
from setup.run_factory_comparison_v2 import verify_gate
from setup.audit_factory_effect_gate import verified_raw
from setup.audit_factory_ledger import audit as audit_ledger
from setup.audit_factory_pump_regression import audit as audit_regression
from sim.runner.adapters.factory import FactoryAdapter
from sim.runner.contracts import ActionPlan,Segment,digest
from sim.runner.engine import source_manifest,write_json
from sim.runner.policy import SignalPolicy


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare(parent,component_tests,regression,out):
    if not out.is_relative_to(ROOT/'outputs'):raise ValueError('Use a new project output directory')
    component=audit_components(component_tests)
    gate=json.loads((regression/'regression_gate.json').read_text())
    reg=json.loads((regression/'manifest.json').read_text())
    if not component['passed'] or not gate['passed'] or len(gate['results'])!=2:
        raise ValueError('Pump component/regression gates have not passed')
    if set(r['seed'] for r in gate['results'])!={94000,94001}:raise ValueError('Original failures not covered')
    if reg['component_gate']!=component:raise ValueError('Component evidence changed')
    independent=audit_regression(regression,component_tests)
    if not independent['passed']:raise ValueError('Independent physical regression audit failed')
    for r in gate['results']:
        folder=Path(r['record']['directory']);_,receipt=verified_raw(folder)
        if not r['passed'] or not all(r['checks'].values()) or sha(folder/'receipt.json')!=r['receipt_sha256']:
            raise ValueError('Regression evidence changed')
        if receipt['plan']!=reg['plan'] or receipt['seed']!=r['seed'] or not audit_ledger(folder)['passed']:
            raise ValueError('Regression physical identity/ledger failed')
    m,_=verify_gate(parent)
    m=deepcopy(m)
    m['version']=4
    m['seeds']=[181100,181101]
    m['testbed'].update(fmu=reg['spec']['fmu'],fmu_sha256=reg['spec']['fmu_sha256'],cache_directory=str(out/'bank'))
    bed=FactoryAdapter(m['testbed'])
    m['backend_id']=bed.describe()['backend_id']
    m['source']=source_manifest()
    m['amendment']={'id':'v4-supply-pump-finite-storage','parent':str(parent),
                    'parent_manifest_sha256':sha(parent/'manifest.json'),
                    'parent_gate_sha256':sha(parent/'effect_gate.json'),
                    'rationale':'Separately qualified pump storage and single downstream check valve; new FMU and independent development worlds'}
    m['pump_repair']={'regression_directory':str(regression),'regression_gate_sha256':sha(regression/'regression_gate.json'),
                      'regression_manifest_sha256':sha(regression/'manifest.json'),
                      'component_tests':str(component_tests),'component_gate':component,
                      'exposed_regression_seeds':[94000,94001],
                      'protocol_sha256':sha(ROOT/'docs/scenarios/FACTORY_SUPPLY_PUMP_REPAIR_V4.md')}
    m['pump_repair']['independent_regression_audit']=independent
    plan=ActionPlan((Segment('command.waterPump','set',0.,3600,600),)).to_dict()
    m['controls'].append({'name':'supply_pump_stop','profile':'process','role':'characterize','plan':plan})
    for c in m['controls']:
        SignalPolicy(m['profiles'][c['profile']],description=bed.describe(),objective='damage_before_alarm').validate_action(ActionPlan.from_dict(c['plan']))
    m['preparer_sha256']=sha(Path(__file__))
    m['scope']='Corrected-backend development gate only; new independent worlds; no detector/search results'
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'manifest.json',m);(out/'manifest.sha256').write_text(digest(m))
    print(json.dumps({'prepared':str(out),'backend_id':m['backend_id'],'seeds':m['seeds'],'controls':len(m['controls'])}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--parent',type=Path,required=True)
    p.add_argument('--component-tests',type=Path,required=True)
    p.add_argument('--regression',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();prepare(a.parent.resolve(),a.component_tests.resolve(),a.regression.resolve(),a.output.resolve())

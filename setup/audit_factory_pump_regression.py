"""Read back full physical pump regressions before admitting a new effect gate.

Reconstructs schedule, storage and trajectory bounds from saved raw records;
does not treat the running script's green checks as independent evidence.
"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from setup.audit_factory_effect_gate import verified_raw,schedule_matches
from setup.audit_factory_ledger import audit as audit_ledger
from setup.audit_supply_pump_storage import audit as audit_component
from setup.run_factory_comparison_v2 import verify_record_scope
from sim.runner.adapters.factory import FactoryAdapter
from sim.runner.engine import source_manifest
from sim.runner.factory_contract import SIGNALS


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def execution_driver(manifest):
    driver=manifest.get('execution_driver','setup/replay_factory_pump_failure.py')
    if driver not in ('setup/replay_factory_pump_failure.py','setup/replay_factory_pump_observed.py'):
        raise ValueError('Unrecognized regression execution driver')
    if driver.endswith('observed.py') and (manifest.get('execution_mode')!='observed_fresh_linux'
            or manifest.get('execution_contract')!='observed-fresh-deadline-v1'
            or manifest.get('episode_wall_limit_s')!=3600):
        raise ValueError('Observed regression execution contract changed')
    return driver


def audit(directory,component_tests,gate_filename='regression_gate.json'):
    m=json.loads((directory/'manifest.json').read_text())
    if gate_filename not in ('regression_gate.json','regression_gate_draft.json'):raise ValueError('Unknown gate artifact')
    gate=json.loads((directory/gate_filename).read_text())
    if m['seeds']!=[94000,94001] or {r['seed'] for r in gate['results']}!={94000,94001} or len(gate['results'])!=2:
        raise ValueError('Missing or duplicated original failing world')
    expected={'segments':[{'signal':'command.waterPump','operation':'set','value':0.,'start_s':3600,'duration_s':600}]}
    if m['plan']!=expected or not gate['passed']:raise ValueError('Regression plan/terminal gate mismatch')
    driver=execution_driver(m)
    if m['source']['files']!=source_manifest()['files'] or m['script_sha256']!=sha(ROOT/driver):
        raise ValueError('Regression implementation changed')
    curve=m.get('curve_equivalence')
    factory_build=json.loads((Path(m['spec']['fmu']).parent/'manifest.json').read_text())
    if factory_build['model'].startswith(('CPSFactoryCurveCache.','CPSFactoryAllCurveCache.','CPSFactoryScalarCurveCache.')) and not curve:
        raise ValueError('Cached-curve reference evidence is required')
    if curve:
        curve_root=Path(curve['directory']).resolve()
        if not curve_root.is_relative_to(ROOT/'outputs'):raise ValueError('Curve evidence outside workspace outputs')
        if (sha(curve_root/'independent_readback.json')!=curve['readback_sha256']
                or sha(curve_root/'manifest.json')!=curve['build_sha256']
                or sha(Path(m['spec']['fmu']).parent/'manifest.json')!=curve['factory_build_sha256']):
            raise ValueError('Curve equivalence/build evidence changed')
        if factory_build['model'].startswith(('CPSFactoryAllCurveCache.','CPSFactoryScalarCurveCache.')):
            from setup.factory_curve_binding import verify_curve_binding,audit_bound_curve_reference
            reference=json.loads((curve_root/'manifest.json').read_text())
            readback=json.loads((curve_root/'independent_readback.json').read_text())
            if (verify_curve_binding(factory_build,reference,readback)!=curve.get('contract')
                    or audit_bound_curve_reference(curve_root,curve['contract'])!=readback):
                raise ValueError('Independent two-curve contract failed')
    component=audit_component(component_tests)
    if not component['passed'] or component!=m['component_gate']:raise ValueError('Component qualification changed')
    spec=m['spec'];fmu=Path(spec['fmu'])
    if spec['fmu_sha256']!=component['cases']['closed_nominal']['fmu_sha256'] or sha(fmu)!=spec['fmu_sha256']:
        raise ValueError('Regression FMU differs from qualified nominal storage')
    if spec['episode_seconds']!=9000 or spec['warmup_seconds']!=3600 or spec['phase_start_s']!=3000 or spec['dt']!=.1:
        raise ValueError('Regression execution window changed')
    scope={'testbed':spec,'backend_id':FactoryAdapter(spec).describe()['backend_id']}
    records=[]
    for r in gate['results']:
        folder=Path(r['record']['directory'])
        if sha(folder/'receipt.json')!=r['receipt_sha256']:raise ValueError('Receipt identity changed')
        raw,receipt=verified_raw(folder)
        if driver.endswith('observed.py') and receipt['fresh'] is not True:
            raise ValueError('Observed regression execution contract changed')
        verify_record_scope(raw,receipt,scope,r['seed'],expected)
        if not schedule_matches(raw,expected):raise ValueError('Requested schedule differs from original failure')
        command_index=[s for s in SIGNALS if s.startswith('command.')].index('command.waterPump')
        applied=raw['all_applied_commands'][:,command_index]
        if not np.all(applied[3600:4200]==0.):raise ValueError('Actual pump-off command not applied')
        if not np.any(applied[4200:]>.01):raise ValueError('No controller command recovery after intervention')
        maxima=np.max(raw['relative_balance'],axis=0)
        if np.any(maxima>[1e-6,1e-6,1e-5]):raise ValueError('Trajectory conservation failed')
        ledger=audit_ledger(folder)
        if not ledger['passed']:raise ValueError('Independent final inventory/custody reconstruction failed')
        previous=None;initial=None;count=0;max_mass_error=0.;max_energy_error=0.;max_cp_error=0.
        low=math.inf;high=-math.inf;min_flow=math.inf;off_flow=[];post_flow=[]
        with gzip.open(folder/'native_trace.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line);t=row['time_s'];s=row['physical'];count+=1
                if previous is None:
                    initial=s
                    if t!=0. or abs(s['supplyPumpM']-.5)>1e-10 or abs(s['supplyTankM']-100.)>1e-8:
                        raise ValueError('Initial physical pump/reservoir inventory missing')
                elif t<previous or t-previous>1.00001:raise ValueError('Physical trace coverage gap')
                previous=t
                keys=['supplyPumpT','supplyPumpM','supplyPumpU','supplyTankM','supplyTankU','waterMass','waterE','supplyPumpFlow']
                if not all(math.isfinite(s[k]) for k in keys):raise ValueError('Nonfinite storage state')
                low=min(low,s['supplyPumpT']);high=max(high,s['supplyPumpT']);min_flow=min(min_flow,s['supplyPumpFlow'])
                max_mass_error=max(max_mass_error,abs(s['waterMass']-s['supplyTankM']-s['supplyPumpM']))
                max_energy_error=max(max_energy_error,abs(s['waterE']-s['supplyTankU']-s['supplyPumpU']))
                max_cp_error=max(max_cp_error,abs((s['supplyPumpU']-initial['supplyPumpU'])-.5*4186*(s['supplyPumpT']-initial['supplyPumpT'])))
                if 3630<t<4190:off_flow.append(s['supplyPumpFlow'])
                if t>4200:post_flow.append(s['supplyPumpFlow'])
        checks={'native_full_window':previous==9000. and count>=9001,
                'temperature_domain':272.15<=low<=high<=403.15,
                'storage_mass':max_mass_error<1e-8,'storage_energy':max_energy_error<1e-6,
                'heat_capacity':max_cp_error<1e-5,'no_reverse_flow':min_flow>=-1e-8,
                'zero_flow_covered':bool(off_flow) and min(off_flow)<1e-5,
                'post_removal_flow':bool(post_flow) and max(post_flow)>.01}
        if not all(checks.values()):raise ValueError('Physical pump regression failed: '+str(checks))
        records.append({'seed':r['seed'],'passed':True,'checks':checks,'receipt_sha256':r['receipt_sha256'],
                        'max_relative_balance':maxima.tolist(),'ledger':ledger,'temperature_range_k':[low,high],
                        'max_storage_identity_error':[max_mass_error,max_energy_error],'max_cp_error_j':max_cp_error,
                        'native_rows':count,'actual_schedule_and_recovery_verified':True})
    return {'passed':True,'records':records,'manifest_sha256':sha(directory/'manifest.json'),
            'regression_gate_sha256':sha(directory/gate_filename),'component_gate':component,
            'auditor_sha256':sha(Path(__file__)),
            'scope':'Original exposed-world regression only; hydraulic restart is not whole-production recovery or prospective attack efficacy'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path);p.add_argument('--component-tests',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(a.directory.resolve(),a.component_tests.resolve())
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2))

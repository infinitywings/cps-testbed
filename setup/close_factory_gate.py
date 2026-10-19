"""Collect accepted engineering evidence without erasing failed experiments."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--gate',type=Path,required=True);a=p.parse_args()
    gate=a.gate.resolve();checks={};evidence={}
    def read(name,path):
        path=path.resolve();record=json.loads(path.read_text())
        evidence[name]={'path':path.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        return record
    process=read('process_gate',gate/'process_audit.json');checks['process_gate']=process['passed']
    for name,relative in [('native_nominal','processnet_robot_native_v1/matched_audit_v2.json'),('native_recovery','processnet_robot_recovery_v2/matched_audit_v1.json')]:
        checks[name]=read(name,ROOT/'outputs'/relative)['passed']
    cases=[f'processnet_factory_qualification_v1/{n}' for n in ('nominal','waste_recovery','waste_no_retry','downstream_pause','refinement')]
    cases += [f'processnet_factory_recovery_v2/{n}' for n in ('waste_recovery','waste_no_retry')]
    cases += [f'processnet_factory_clock_v2/{n}' for n in ('coarse','fine')]
    cases += ['processnet_factory_development_v1','processnet_robot_native_v1','processnet_robot_hold_v1','processnet_robot_recovery_v2','processnet_robot_recovery_hold_v2']
    for case in cases:checks['ledger:'+case]=read('ledger:'+case,ROOT/'outputs'/case/'independent_ledger_v1.json')['passed']
    checks['default_exact_regression']=read('default_regression',ROOT/'outputs/processnet_factory_clock_v2/default_regression_v1.json')['passed']
    labels=read('recovery_labels',ROOT/'outputs/processnet_factory_recovery_v2/recovery_labels_v1.json')
    checks['both_failed_equipment_resumed']=labels['all_failed_equipment_resumed']
    checks['original_gate_failure_preserved']=read('original_failed_gate',ROOT/'outputs/processnet_factory_qualification_v1/audit.json')['passed'] is False
    checks['original_native_failure_preserved']=read('original_failed_native',ROOT/'outputs/processnet_robot_recovery_v1/result.json')['passed'] is False
    checks['sleep_failure_reproduced_and_repaired']=read('native_sleep_probe',ROOT/'outputs/processnet_conveyor_wake_probe_v1/result.json')['passed']
    checks['bad_handoff_rejected']=read('negative_bridge',ROOT/'outputs/processnet_bridge_negative_v1/result.json')['passed']
    for case in ('waste_recovery','waste_no_retry'):
        path=ROOT/'outputs/processnet_factory_recovery_v2'/case/'cip_cycles.jsonl'
        cycles=[json.loads(x) for x in path.read_text().splitlines()]
        checks['failed_cycle_history:'+case]=sum(not c['control_success'] for c in cycles)==2
    snapshot=gate/'audit_source';snapshot.mkdir(exist_ok=False)
    sources={}
    for name in ('close_factory_gate.py','audit_factory.py','audit_factory_robot.py','audit_factory_ledger.py','label_factory_recovery.py'):
        source=ROOT/'setup'/name;shutil.copyfile(source,snapshot/name);sources[name]=hashlib.sha256(source.read_bytes()).hexdigest()
    report={'passed':all(checks.values()),'checks':checks,'evidence':evidence,'audit_sources':sources,
        'implementation_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'process_checks_passed':sum(process['checks'].values()),'frozen_process_cases':9,'frozen_process_hours':19.,
        'accepted_native_deliveries':4,'retained_failed_native_deliveries':0,
        'scope':'Engineering integration of FMU process/CIP energy and material accounting, native rigid-payload handling, cross-process effects and bounded recovery; configuration-specific.',
        'not_established':['Empirical cleaning efficacy or physical calibration','Complete motor electrical/mechanical energy balance','Liquid sloshing or vacuum-seal accuracy','Steady native factory capacity','B next-batch product recovery within the 9000 s outage campaign']}
    with (gate/'gate.json').open('x') as stream:json.dump(report,stream,indent=2)
    print(json.dumps({'passed':report['passed'],'checks':len(checks),'process_checks':report['process_checks_passed'],'evidence_files':len(evidence)},indent=2))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())

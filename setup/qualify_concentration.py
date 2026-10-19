"""Freeze and run the separately gated actual phase-change study."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--base-gate',type=Path,required=True);p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    gate=json.loads(a.base_gate.read_text())
    if not gate.get('concentration_condensation_prerequisite_satisfied'):raise RuntimeError('Passing base gate required')
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);frozen=out/'frozen_source';frozen.mkdir()
    plan=json.loads((ROOT/'configs/scenarios/concentration_qualification_v1.json').read_text())
    files=[p for group in ('sim/processnet','sim/batchline','sim/plantwide') for p in (ROOT/group).glob('*.py')]
    files += [ROOT/n for n in ('configs/scenarios/processnet_runtime_v1.json','configs/scenarios/plantwide_runtime_v1.json','configs/scenarios/batchline_v1.json','configs/scenarios/concentration_qualification_v1.json',
              'configs/modelica/runtime.json','configs/modelica/phase_reference.in','configs/modelica/phase_reference.lock','models/processnet/CPSProcess.mo','setup/qualify_concentration.py','setup/audit_concentration.py')]
    hashes={}
    for path in files:
        rel=path.relative_to(ROOT);dest=frozen/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
        hashes[rel.as_posix()]=hashlib.sha256(dest.read_bytes()).hexdigest()
    fmu=out/'ProcessNet.fmu';shutil.copyfile(a.fmu,fmu);shutil.copyfile(a.base_gate,out/'base_gate.json')
    for name in ('manifest.json','CPSProcess.mo','compiler.log','build.mos'):
        src=a.fmu.parent/name
        if src.exists():
            dest=out/'compiled_source'/name;dest.parent.mkdir(exist_ok=True);shutil.copyfile(src,dest)
    plan.update(frozen_at=datetime.now(timezone.utc).isoformat(),source_hashes=hashes,
                base_gate_sha256=hashlib.sha256(a.base_gate.read_bytes()).hexdigest(),fmu_sha256=hashlib.sha256(fmu.read_bytes()).hexdigest(),
                controller_clocks_s={'recipes':.2,'utilities_and_protection':.1,'phase':.2})
    (out/'plan.json').write_text(json.dumps(plan,indent=2))
    commands=[]
    for run in plan['runs']:
        campaign={'id':run['id'],'seed':100,'changes':run['changes']}
        path=out/(run['id']+'_campaign.json');path.write_text(json.dumps(campaign,indent=2))
        cmd=[sys.executable,'-m','sim.processnet.run','--phase','--fmu',str(fmu),'--output',str(out/run['id']),
             '--campaign',str(path),'--seconds',str(run['seconds']),'--dt',str(run['dt'])]
        if not run['enabled']:cmd.append('--phase-off')
        commands.append((run['id'],cmd))
    def run_one(item):
        name,cmd=item
        with (out/(name+'.log')).open('w') as stream:result=subprocess.run(cmd,cwd=frozen,stdout=stream,stderr=subprocess.STDOUT)
        return name,result.returncode
    statuses={}
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for future in as_completed([pool.submit(run_one,c) for c in commands]):
            name,status=future.result();statuses[name]=status;(out/'execution.json').write_text(json.dumps(statuses,indent=2));print(json.dumps({'run':name,'exit':status}),flush=True)
    if any(statuses.values()):return 1
    with (out/'audit.log').open('w') as stream:
        audit=subprocess.run([sys.executable,str(frozen/'setup/audit_concentration.py'),'--study',str(out)],cwd=frozen,stdout=stream,stderr=subprocess.STDOUT)
    if audit.returncode:return audit.returncode
    report=json.loads((out/'audit.json').read_text());print(json.dumps({'passed':report['passed'],'checks':report['checks']},indent=2))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())

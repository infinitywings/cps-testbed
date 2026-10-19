"""Freeze implementation/configuration and run the predeclared physical base gate."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=3)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    plan=json.loads((ROOT/'configs/scenarios/processnet_qualification_v1.json').read_text())
    frozen=out/'frozen_source';frozen.mkdir()
    files=[p for group in ('sim/processnet','sim/batchline','sim/plantwide') for p in (ROOT/group).glob('*.py')]
    files += [ROOT/n for n in ('sim/__init__.py','setup/compare_processnet_media.py','setup/probe_processnet_network.py','setup/audit_processnet.py','setup/qualify_processnet.py','models/processnet/CPSProcess.mo',
              'configs/scenarios/processnet_runtime_v1.json','configs/scenarios/processnet_qualification_v1.json','configs/scenarios/plantwide_runtime_v1.json','configs/scenarios/batchline_v1.json') if (ROOT/n).exists()]
    hashes={}
    for path in files:
        rel=path.relative_to(ROOT);dest=frozen/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
        hashes[rel.as_posix()]=hashlib.sha256(dest.read_bytes()).hexdigest()
    fmu=out/'ProcessNet.fmu';shutil.copyfile(a.fmu,fmu)
    # Capture the source that actually produced this binary, separately from current design source.
    for name in ('manifest.json','CPSProcess.mo','compiler.log','build.mos'):
        src=a.fmu.parent/name
        if src.exists():
            dest=out/'compiled_source'/name;dest.parent.mkdir(exist_ok=True);shutil.copyfile(src,dest)
    plan.update(frozen_at=datetime.now(timezone.utc).isoformat(),source_hashes=hashes,
                fmu_sha256=hashlib.sha256(fmu.read_bytes()).hexdigest())
    (out/'plan.json').write_text(json.dumps(plan,indent=2))
    commands=[]
    for run in plan['runs']:
        campaign=out/(run['id']+'_campaign.json');campaign.write_text(json.dumps(run['campaign'],indent=2))
        commands.append((run['id'],[sys.executable,'-m','sim.processnet.run','--fmu',str(fmu),'--output',str(out/run['id']),
            '--campaign',str(campaign),'--seconds',str(run['seconds']),'--dt',str(run['dt'])]))
    for name,dt in [('circuits_liquid',.2),('circuits_refinement',.1)]:
        commands.append((name,[sys.executable,str(frozen/'setup/compare_processnet_media.py'),'--fmu',str(fmu),'--output',str(out/name),'--dt',str(dt)]))
    def run_one(item):
        name,cmd=item
        with (out/(name+'.log')).open('w') as stream:
            result=subprocess.run(cmd,cwd=frozen,stdout=stream,stderr=subprocess.STDOUT)
        return name,result.returncode
    statuses={}
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for future in as_completed([pool.submit(run_one,c) for c in commands]):
            name,status=future.result();statuses[name]=status
            (out/'execution.json').write_text(json.dumps(statuses,indent=2));print(json.dumps({'run':name,'exit':status}),flush=True)
    if any(statuses.values()):return 1
    sys.path.insert(0,str(ROOT))
    from setup.audit_processnet import final_audit
    result=final_audit(out);print(json.dumps(result,indent=2));return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())

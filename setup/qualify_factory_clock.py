"""Separate fixed-CIP-scan refinement from the retained composite-step run."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);frozen=out/'frozen_source'
    files=[p for group in ('sim/processnet','sim/plantwide','sim/batchline','configs/scenarios') for p in (ROOT/group).rglob('*') if p.suffix in ('.py','.json')]
    files += [Path(__file__),ROOT/'setup/audit_factory.py',ROOT/'setup/audit_factory_ledger.py',ROOT/'models/processnet/CPSProcess.mo']
    hashes={}
    for path in files:
        rel=path.relative_to(ROOT);target=frozen/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target);hashes[rel.as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    fmu=out/'ProcessNet.fmu';shutil.copyfile(a.fmu,fmu)
    cases={name:{'seconds':4800.,'dt':dt,'seed':200,'phase_enabled':True} for name,dt in [('coarse',.1),('fine',.05)]}
    plan={'sources':hashes,'fmu_sha256':hashlib.sha256(fmu.read_bytes()).hexdigest(),'runs':cases,
        'fixed_clocks_s':{'recipe':.2,'utility_and_protection':.1,'phase':.2,'cip_control_and_exchange':.1},
        'refined_clocks':'FMU and production-line physical integration; boundary temperatures updated at each physical step',
        'criteria':'Default .1 s path must reproduce original nominal prefix within 1e-9 numeric tolerance; retain original product/CIP/phase refinement tolerances (.1 kg, 2 s, 1 s).',
        'reason':'Original fine case also accelerated CIP control/exchange; preserve it as a composite-step diagnostic, not a fixed-controller convergence claim.'}
    (out/'clock_plan.json').write_text(json.dumps(plan,indent=2))
    def run(item):
        name,config=item;path=out/(name+'_config.json');path.write_text(json.dumps(config,indent=2))
        with (out/(name+'.log')).open('w') as stream:
            result=subprocess.run([sys.executable,'-m','sim.processnet.factory_run','--fmu',str(fmu),'--config',str(path),'--output',str(out/name)],cwd=frozen,stdout=stream,stderr=subprocess.STDOUT)
        return name,result.returncode
    status={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for future in as_completed([pool.submit(run,item) for item in cases.items()]):
            name,code=future.result();status[name]=code;(out/'execution.json').write_text(json.dumps(status,indent=2));print(json.dumps({'run':name,'exit':code}),flush=True)
    return int(any(status.values()))


if __name__=='__main__':raise SystemExit(main())

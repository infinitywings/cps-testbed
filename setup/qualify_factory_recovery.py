"""Versioned longer waste outage; reuse the exact frozen physical implementation."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    p=argparse.ArgumentParser();p.add_argument('--base-study',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    base=a.base_study.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    plan=json.loads((base/'plan.json').read_text())
    for n,h in plan['sources'].items():
        if hashlib.sha256((base/'frozen_source'/n).read_bytes()).hexdigest()!=h:raise RuntimeError('Base source changed')
    frozen=out/'frozen_source';shutil.copytree(base/'frozen_source',frozen)
    fmu=out/'ProcessNet.fmu';shutil.copyfile(base/'ProcessNet.fmu',fmu)
    shutil.copytree(base/'compiled_source',out/'compiled_source')
    cfg={'seconds':9000.,'dt':.1,'seed':200,'phase_enabled':True,'cip_options':{'waste_closed':[[0.,6000.]]}}
    cases={'waste_recovery':{**cfg,'changes':[{'id':'retry-'+str(t),'kind':'operator','target':'reset.cip','start':float(t),'end':t+.2,'value':1.} for t in (6600,7800)]},'waste_no_retry':cfg}
    supplement={'base_study':str(base),'base_plan_sha256':hashlib.sha256((base/'plan.json').read_bytes()).hexdigest(),
        'fmu_sha256':hashlib.sha256(fmu.read_bytes()).hexdigest(),'runs':cases,
        'rationale':'Pilot first production is late due to shared cooling. Original 4200 s removal may precede a blocked clean timeout; retain it as a shorter resource disturbance and add a 6000 s outage for failed-cycle recovery. No change to physics, budget, initial state, or acceptance tolerances.'}
    (out/'supplement_plan.json').write_text(json.dumps(supplement,indent=2));shutil.copyfile(__file__,out/'qualify_factory_recovery.py')
    def run(item):
        name,config=item;path=out/(name+'_config.json');path.write_text(json.dumps(config,indent=2))
        with (out/(name+'.log')).open('w') as stream:
            result=subprocess.run([sys.executable,'-m','sim.processnet.factory_run','--fmu',str(fmu),'--config',str(path),'--output',str(out/name)],cwd=frozen,stdout=stream,stderr=subprocess.STDOUT)
        return name,result.returncode
    statuses={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for future in as_completed([pool.submit(run,item) for item in cases.items()]):
            name,status=future.result();statuses[name]=status;(out/'execution.json').write_text(json.dumps(statuses,indent=2));print(json.dumps({'case':name,'exit':status}),flush=True)
    return int(any(statuses.values()))


if __name__=='__main__':raise SystemExit(main())

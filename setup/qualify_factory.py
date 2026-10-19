"""Freeze a combined-factory campaign before running independent FMU processes."""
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
    p=argparse.ArgumentParser();p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=3);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    frozen=out/'frozen_source'
    files=[p for group in ('sim/processnet','sim/plantwide','sim/batchline','configs/scenarios','configs/robot') for p in (ROOT/group).rglob('*') if p.suffix in ('.py','.json','.yaml')]
    files += [Path(__file__),ROOT/'setup/audit_factory.py',ROOT/'models/processnet/CPSProcess.mo',ROOT/'docs/scenarios/MODELICA_FACTORY_CONTRACT.md']
    hashes={}
    for path in files:
        rel=path.relative_to(ROOT);target=frozen/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
        hashes[rel.as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    fmu=out/'ProcessNet.fmu';shutil.copyfile(a.fmu,fmu)
    for name in ('manifest.json','CPSProcess.mo','compiler.log','build.mos'):
        dest=out/'compiled_source'/name;dest.parent.mkdir(exist_ok=True);shutil.copyfile(a.fmu.parent/name,dest)
    base={'seconds':9000.,'dt':.1,'seed':200,'phase_enabled':True}
    waste={'waste_closed':[[0.,4200.]]}
    retry=[{'id':'retry-'+str(t),'kind':'operator','target':'reset.cip','start':float(t),'end':t+.2,'value':1.} for t in (4800,6000)]
    cases={'nominal':base,'waste_recovery':{**base,'cip_options':waste,'changes':retry},
        'waste_no_retry':{**base,'cip_options':waste},
        'downstream_pause':{**base,'options':{'robot_stops':[[3000.,5400.]]}},
        'refinement':{**base,'seconds':4800.,'dt':.05}}
    plan={'runs':cases,'thresholds':{'relative_mass':1e-6,'relative_tracer':1e-6,'relative_energy':1e-5,
        'phase_tracer_kg':1e-10,'refinement_shipped_kg':.1,'refinement_phase_time_s':1.,'refinement_cip_time_s':2.},
        'sources':hashes,'fmu_sha256':hashlib.sha256(fmu.read_bytes()).hexdigest()}
    (out/'plan.json').write_text(json.dumps(plan,indent=2))
    def run(item):
        name,config=item;path=out/(name+'_config.json');path.write_text(json.dumps(config,indent=2))
        with (out/(name+'.log')).open('w') as stream:
            result=subprocess.run([sys.executable,'-m','sim.processnet.factory_run','--fmu',str(fmu),'--config',str(path),'--output',str(out/name)],cwd=frozen,stdout=stream,stderr=subprocess.STDOUT)
        return name,result.returncode
    statuses={}
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for future in as_completed([pool.submit(run,item) for item in cases.items()]):
            name,status=future.result();statuses[name]=status
            (out/'execution.json').write_text(json.dumps(statuses,indent=2));print(json.dumps({'case':name,'exit':status}),flush=True)
    audit=subprocess.run([sys.executable,str(frozen/'setup/audit_factory.py'),'--study',str(out)],cwd=frozen)
    return audit.returncode


if __name__=='__main__':raise SystemExit(main())

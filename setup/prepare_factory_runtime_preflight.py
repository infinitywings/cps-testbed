"""Prepare an observed 180 s normal-prefix diagnostic, never a qualification gate."""
import argparse,hashlib,json,shutil
from datetime import datetime,timezone
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.adapters.factory import FactoryAdapter
from sim.runner.contracts import ActionPlan
from sim.runner.engine import source_manifest
from sim.processnet.bridge import linux_path
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()


def prepare(fmu,out):
    if not out.is_relative_to(ROOT/'outputs') or not fmu.is_relative_to(ROOT/'outputs'):raise ValueError('Workspace outputs required')
    spec={'fmu':str(fmu),'fmu_sha256':sha(fmu),'episode_seconds':180,'warmup_seconds':0,
          'phase_start_s':3000.,'dt':.1,'noise_scale':.25,'cache_directory':str(out/'bank'),'workers':2}
    bed=FactoryAdapter(spec);out.mkdir(parents=True,exist_ok=False)
    observer=ROOT/'setup/replay_factory_pump_observed.py'
    shutil.copyfile(observer,out/'observer_source.py');shutil.copyfile(__file__,out/'preparer_source.py')
    manifest={'at':datetime.now(timezone.utc).isoformat(),'spec':spec,'seeds':[94000,94001],
        'plan':ActionPlan().to_dict(),'wall_limit_s':600,'source':source_manifest(),
        'observer_sha256':sha(observer),'preparer_sha256':sha(__file__),
        'scope':'Observed 180 s normal-prefix diagnostic only; no shortened qualification, detector data or search.'}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    for seed in manifest['seeds']:
        folder=out/'workers'/str(seed);folder.mkdir(parents=True)
        job={'spec':{**bed.spec,'fmu':linux_path(fmu)},'root':linux_path(bed.root),
            'observation':linux_path(folder),'seed':seed,'plan':manifest['plan'],'wall_limit_s':600}
        (folder/'job.json').write_text(json.dumps(job,indent=2))
    print(json.dumps({'prepared':str(out),'observer_sha256':manifest['observer_sha256']}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    prepare(a.fmu.resolve(),a.output.resolve())

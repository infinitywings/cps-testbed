"""Frozen normal/fault/recovery factory campaigns; retains partial failures."""
import argparse
import hashlib
import json
import shutil
import time
import math
from pathlib import Path
from .factory import FactoryPlant, save_factory, ROOT
from .experiment import Campaign, Change, CapabilityView, Point
from .run import points


def validate(config):
    dt=config.get('dt',.1)
    if not math.isfinite(dt) or dt<=0:raise ValueError('Positive finite step required')
    registry=points(True)+[Point('reset.cip','bool',0,1,'protection')]+[
        Point(f'command.{kind}Valves[4]','1',0,1,'actuator') for kind in ('water','hot','cold')]
    profile=config.get('threat_model',{'observations':['waterLevel','waterP','hotT','coldT'],'actions':[]})
    attacker=CapabilityView(registry,profile['observations'],profile['actions'],config.get('knowledge',{}))
    operator=CapabilityView(registry,[],[p.name for p in registry if p.layer!='observation'])
    changes=[Change(c.get('id',str(i)),c.get('kind','operator'),c['target'],c['start'],c['end'],c['value']) for i,c in enumerate(config.get('changes',[]))]
    Campaign(changes,scan_s=.2)
    for c in changes:(attacker if c.kind=='attack' else operator).admit(c.target,c.value)
    return attacker


def freeze(output,config,fmu):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    sources=[]
    for folder in ('sim/processnet','sim/plantwide','sim/batchline','models/processnet','configs/scenarios'):
        sources += [p for p in (ROOT/folder).rglob('*') if p.suffix in ('.py','.mo','.json')]
    hashes={}
    for p in sources:
        name=p.relative_to(ROOT).as_posix();hashes[name]=hashlib.sha256(p.read_bytes()).hexdigest()
        target=output/'source'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    manifest={'configuration':config,'fmu_sha256':hashlib.sha256(Path(fmu).read_bytes()).hexdigest(),
              'fmu_path':str(Path(fmu).resolve()),'sources':hashes}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest


def actions_at(config,seconds):
    return {c['target']:c['value'] for c in config.get('changes',[]) if c['start']<=seconds<c['end']}


def create(config,fmu):
    validate(config)
    return FactoryPlant(fmu,dt=config.get('dt',.1),seed=config.get('seed',200),
        phase_enabled=config.get('phase_enabled',True),
        options={'noise_scale':0.,**config.get('options',{})},
        cip_options=config.get('cip_options',{}),cip_overrides=config.get('cip_overrides',{}))


def main():
    p=argparse.ArgumentParser();p.add_argument('--fmu',type=Path,required=True);p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();config=json.loads(args.config.read_text());freeze(args.output,config,args.fmu)
    plant=None;result={'completed':False};started=time.monotonic()
    try:
        plant=create(config,args.fmu)
        count=round(config['seconds']/plant.dt)
        if abs(count*plant.dt-config['seconds'])>1e-8:raise ValueError('Duration not aligned')
        previous={}
        for tick in range(count):
            plant.actions=actions_at(config,plant.time)
            if plant.actions!=previous:
                plant.event('campaign_change',plant.time,previous=previous,applied=plant.actions.copy());previous=plant.actions.copy()
            plant.step()
            if tick%round(300/plant.dt)==0:
                print(json.dumps({'time_s':plant.time,'wall_s':time.monotonic()-started,'cip':plant.cip.telemetry(),'shipped':float(plant.downstream.shipped[0]),'residual':plant.balance()['residual']}),flush=True)
        result['completed']=True
    except Exception as exc:
        result['error']=repr(exc)
    finally:
        if plant:
            save_factory(plant,args.output);result['summary']=plant.summary();plant.close()
        result['wall_s']=time.monotonic()-started
        (args.output/'result.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2));return 0 if result['completed'] else 1


if __name__=='__main__':raise SystemExit(main())

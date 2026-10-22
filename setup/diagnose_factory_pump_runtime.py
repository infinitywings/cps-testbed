"""Instrumented exposed-seed diagnostic; never a full qualification or search.

Runs directly in Linux without RPC. A read-only heartbeat reports the Python
clock and event count while the integrator works. Native records stream to disk
so a wall-limit failure does not discard the observed prefix.
"""
import argparse
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path
import signal
import sys
import threading
import time
import traceback

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.processnet.factory import FactoryPlant,save_factory
from sim.runner.engine import source_manifest


def write(path,value):path.write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--seed',type=int,default=94000);p.add_argument('--seconds',type=int,default=4300)
    p.add_argument('--wall-limit',type=int,default=1800)
    a=p.parse_args()
    if a.seed not in (94000,94001) or a.seconds!=4300 or a.wall_limit!=1800:
        raise ValueError('This diagnostic has a declared exposed-seed/window/wall-budget contract')
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    manifest={'at':datetime.now(timezone.utc).isoformat(),'seed':a.seed,'target_s':a.seconds,
              'wall_limit_s':a.wall_limit,'fmu':str(a.fmu.resolve()),
              'fmu_sha256':hashlib.sha256(a.fmu.read_bytes()).hexdigest(),'source':source_manifest(),
              'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'plan':{'signal':'command.waterPump','value':0.,'start_s':3600,'duration_s':600},
              'scope':'Runtime/event diagnostic only; not a 9000 s regression or prospective comparison'}
    write(out/'manifest.json',manifest)
    plant=None;started=time.monotonic();stop=threading.Event();timed_out=False
    observed={'last_completed_tick':0,'last_step_started_wall_s':None,'last_step_duration_s':None}
    def deadline(_signum,_frame):
        nonlocal timed_out
        timed_out=True
        raise TimeoutError('Predeclared 1800 s diagnostic wall limit reached')
    signal.signal(signal.SIGALRM,deadline);signal.alarm(a.wall_limit)
    def heartbeat():
        with (out/'heartbeat.jsonl').open('x',buffering=1) as stream:
            while not stop.is_set():
                current={'elapsed_s':time.monotonic()-started,**observed}
                if plant is not None:
                    current.update(plant_time_s=plant.time,fmu_time_s=plant.model.time,
                                   fmi_events=plant.model.events,
                                   last_completed_physical={k:plant.physical.get(k) for k in ('waterP','waterLevel','supplyPumpFlow','supplyPumpT')})
                stream.write(json.dumps(current)+'\n')
                pending=out/'progress.pending';write(pending,current);pending.replace(out/'progress.json')
                stop.wait(5)
    thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
    result={'completed_diagnostic':False,'full_factory_qualified':False}
    written=0
    try:
        with gzip.open(out/'partial_native_trace.jsonl.gz','wt',encoding='utf-8',compresslevel=1) as trace:
            try:
                plant=FactoryPlant(a.fmu,dt=.1,seed=a.seed,phase_start=3000.,options={'noise_scale':.25,'backend':'event-service'})
                while plant.time<a.seconds-1e-8:
                    plant.actions={'command.waterPump':0.} if 3600<=plant.time<4200 else {}
                    plant.options['robot_stops']=[]
                    before=time.monotonic();observed['last_step_started_wall_s']=before-started
                    plant.step();observed.update(last_completed_tick=plant.tick,last_step_duration_s=time.monotonic()-before)
                    for row in plant.trace[written:]:trace.write(json.dumps(row)+'\n')
                    written=len(plant.trace)
                    if plant.tick%100==0:trace.flush()
                    if plant.tick%1200==0:
                        print(json.dumps({'sim_s':plant.time,'wall_s':time.monotonic()-started,'fmi_events':plant.model.events}),flush=True)
                result.update(completed_diagnostic=True,last_complete_s=plant.time,fmi_events=plant.model.events)
            except BaseException as exc:
                result.update(error=repr(exc),traceback=traceback.format_exc(),timed_out=timed_out,
                              last_complete_s=plant.time if plant else None,
                              fmu_time_s=plant.model.time if plant else None,
                              fmi_events=plant.model.events if plant else None)
                if plant:
                    for row in plant.trace[written:]:trace.write(json.dumps(row)+'\n')
                raise
            finally:
                signal.alarm(0);stop.set();thread.join(timeout=10)
                if plant:
                    write(out/'partial_summary.json',plant.summary())
                    if result['completed_diagnostic']:save_factory(plant,out/'completed_diagnostic')
                    plant.close()
                result['wall_s']=time.monotonic()-started;write(out/'result.json',result)
    finally:
        signal.alarm(0);stop.set()
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()

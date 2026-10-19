"""Matched actual-FMU hold control for one recorded native handling window."""
import argparse
import json
from pathlib import Path
import sys
import time
import shutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.processnet.worker import prepare
from sim.processnet.factory import save_factory
from sim.processnet.factory_run import actions_at


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--config',type=Path);a=p.parse_args()
    server=a.native/'server';config=json.loads((a.config or server/'coupling_config.json').read_text())
    a.output.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(__file__,a.output/'executed_control.py')
    plant=None;result={'completed':False}
    try:
        plant,repeated=prepare(config,a.output/'process_manifest')
        # Prepare an independent prefix concurrently, then pause wall time only.
        # The matched simulated end time comes from the completed native episode.
        deadline=time.monotonic()+2400
        while not (a.native/'result.json').exists():
            if time.monotonic()>deadline:raise RuntimeError('Native episode did not finish before the control deadline')
            time.sleep(1)
        if not (server/'plant_final/summary.json').exists():raise RuntimeError('Native episode ended without a usable process window')
        prefix=json.loads((server/'warmup_boundary.json').read_text());final=json.loads((server/'plant_final/summary.json').read_text())
        if config!=json.loads((server/'coupling_config.json').read_text()):raise RuntimeError('Native/control configuration differs')
        result['prefix_equal']=prefix==repeated
        if not result['prefix_equal']:raise RuntimeError('Native/control FMU prefix differs')
        job=plant.downstream.claim(plant.time,'hold-control')
        save_factory(plant,a.output/'warmup')
        result['held_job']=job
        native_birth=json.loads((server/'actor_events.jsonl').read_text().splitlines()[0])
        if job['id']!=native_birth['job_id'] or job['items']!=native_birth['items']:raise RuntimeError('Control custody does not match native first payload')
        while plant.time+plant.dt<=final['seconds']+1e-8:
            plant.actions=actions_at(config.get('process',{}),plant.time);plant.step()
        result.update(completed=True,summary=plant.summary(),window_delivery_count=len(plant.downstream.completed)-prefix['event_service_jobs'])
    except Exception as exc:result['error']=repr(exc)
    finally:
        if plant:save_factory(plant,a.output/'final');plant.close()
        (a.output/'result.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2));return 0 if result['completed'] else 1


if __name__=='__main__':raise SystemExit(main())

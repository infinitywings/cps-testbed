"""Closed-loop driven-trip run (plan H): the trip driver deliberately drives the SLM-2b filling plant's local high-level
or reactor temperature-high switches; run inside the CPS WSL distro.

Each 0.1 s the driver reads the public instruments; every command change is one epoch/receipt transaction on the native
owner, as in setup/run_native_recipe.py. The run ends a tail after the driver's program finishes, or at the horizon.
"""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import re
import time
import traceback

from sim.materialflow.line_channels import thermal_line_spec
from sim.materialflow.trip_driver import DWELL_S,TripDriver
from sim.processnet.native_io import NativeIOOwner
from setup.run_native_recipe import public_channels

ROOT=Path(__file__).resolve().parents[1]
PARTIAL={}  # survives an exception or wall timeout so the driver log and transactions are never lost


async def run(build,bridge,out,plan,timeout=120):
    spec,_=thermal_line_spec(1,cip=True,filling=True,steady_local=plan['steady_local']);public=public_channels(1,True)
    owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,request_timeout=timeout,port=plan.get('native_port',4841))
    driver=TripDriver(plan['program']);payload={k:0. for k in spec['payload']};PARTIAL.update(owner=owner,driver=driver)
    result={'producer_completed':False,'physical_endpoints':None,'whole_testbed_qualified':False}
    try:
        await owner.open()
        with (out/'line_res.csv').open('x',newline='',buffering=1) as stream:
            writer=csv.DictWriter(stream,fieldnames=spec['read_channels']);writer.writeheader()
            writer.writerow({k:owner.snapshot[k] for k in spec['read_channels']})
            for tick in range(1,round(plan['horizon_s']*10)+1):
                row=await owner.advance_to(tick*.1);writer.writerow({k:row[k] for k in spec['read_channels']})
                nxt=driver.scan(tick*.1,{k:row[k] for k in public},payload)
                if nxt is not None:payload=nxt;await owner.stage(f'trip-{tick}',dict(payload))
                if tick%10==0:(out/'progress.json').write_text(json.dumps({'tick':tick,'sim_s':row['time'],'stages':len(driver.log),
                    'stage':driver.log[-1]['name'] if driver.log else None,'events':driver.events})+'\n')
                if driver.done_at is not None and tick*.1>=driver.done_at+plan['tail_s']-1e-9:break
        result.update(producer_completed=True,physical_endpoints={'time_s':owner.snapshot['time']},transactions=owner.transactions,
            native_requests=owner.native_requests)
    finally:
        result.update(driver_log=driver.log,driver_events=driver.events,driver_done_s=driver.done_at,driver_stuck=driver.stuck)
        await owner.close(graceful=result['producer_completed'])
    result['native_process_exit_code']=owner.process.returncode
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--program',choices=sorted(DWELL_S),required=True)
    p.add_argument('--horizon',type=float,required=True);p.add_argument('--tail',type=float,default=30.);p.add_argument('--wall-seconds',type=int,default=7200)
    p.add_argument('--port',type=int,default=4841,help='local OPC UA port of the native owner; distinct ports let native runs proceed concurrently')
    p.add_argument('--steady-local',default='SLT',choices=['SLT','SLT-HFIX'],help='plant identity: SLM-2b, or SLM-2b with the plan H-fix protections')
    a=p.parse_args();out=a.output.resolve();receipt=out.with_name(out.name+'_bounded_receipt.json')
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or receipt.exists() or not 30<=a.wall_seconds<=7200:raise ValueError('Fresh bounded output required')
    # Declared revision after H1 v1: the native plant stops at its build's stopTime, so a longer horizon is refused up front.
    stop=float(re.search(r'stopTime=([0-9.]+)',(a.build/'build.mos').read_text()).group(1))
    if a.horizon>stop:raise ValueError(f'Horizon {a.horizon} s exceeds the plant build stop time {stop} s')
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/run_native_trip_driver.py','sim/materialflow/trip_driver.py','sim/materialflow/recipe_plc.py','setup/run_native_recipe.py',
                 'sim/materialflow/line_channels.py','sim/processnet/native_io.py']:
        data=(ROOT/name).read_bytes();sources[name]=hashlib.sha256(data).hexdigest();target=out/'source'/name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    plan={'n_lines':1,'program':a.program,'cip':True,'filling':True,'steady_local':a.steady_local,'horizon_s':a.horizon,'tail_s':a.tail,
        'build':str(a.build.resolve()),'build_stop_s':stop,'input_bridge':str(a.input_bridge.resolve()),'public_controller_channels':public_channels(1,True),
        'wall_limit_s':a.wall_seconds,'source_sha256':sources,
        'scope':'Driven high-level/thermal trips on the native SLM-2b filling line by a deliberate test driver; not factory admission',
        'whole_testbed_qualified':False}
    if a.port!=4841:plan['native_port']=a.port
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');started=time.monotonic()
    record={'status':'running','whole_testbed_qualified':False};receipt.write_text(json.dumps(record,indent=2)+'\n')
    try:result=asyncio.run(asyncio.wait_for(run(a.build,a.input_bridge,out,plan),a.wall_seconds))
    except BaseException as exc:
        result={'producer_completed':False,'error':repr(exc),'traceback':traceback.format_exc(),'physical_endpoints':None,'whole_testbed_qualified':False}
        if PARTIAL:
            owner,driver=PARTIAL['owner'],PARTIAL['driver']
            result.update(transactions=owner.transactions,last_observed_time_s=owner.snapshot.get('time'),
                native_process_exit_code=owner.process.returncode if owner.process else None,driver_log=driver.log,driver_events=driver.events,
                driver_done_s=driver.done_at,driver_stuck=driver.stuck)
        traceback.print_exc()
    record.update(status='wall_budget_exhausted' if result.get('error','').startswith('TimeoutError') else 'terminal',wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n');result['wall_s']=record['wall_s']
    (out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('transactions','traceback','native_requests','driver_log')},indent=2,default=str))
    raise SystemExit(0 if result['producer_completed'] and result.get('native_process_exit_code')==0 else 1)


if __name__=='__main__':main()

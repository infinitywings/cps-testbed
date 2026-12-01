"""Fixed finite source-to-line pilot, with actual receipts and bounded cleanup."""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import time
import traceback

from sim.materialflow.line_channels import SCHEDULES,SMOOTH_CHECK_VARIANTS,schedule_updates,source_line_spec,thermal_line_spec,transfer_channels
from sim.processnet.native_io import NativeIOOwner

ROOT=Path(__file__).resolve().parents[1]


def pilot_spec(n_lines,preopen,smooth_check,schedule,steady_local='SLT'):
    # The SLM-2b driven-trip schedules run on the adopted filling plant (single SLT or its dual identity), or on SLT-HFIX,
    # the same plant with the plan H-fix protections (requalification, plan RQ-HFIX, 30 November 2026).
    if schedule.startswith('slt-'):return thermal_line_spec(n_lines,cip=True,filling=True,steady_local=steady_local)
    if schedule.startswith('thermal'):
        # The B1 gate runs the pre-charged fixture model; the I/O contract is otherwise the thermal line's.
        spec,hardware=thermal_line_spec(n_lines)
        if schedule=='thermal-heat':spec['model']='CPSWetThermal.HeatGateInput'
        return spec,hardware
    spec,hardware=source_line_spec(n_lines,preopen=preopen,smooth_check=smooth_check)
    if schedule!='source-line':spec['read_channels']+=transfer_channels(n_lines)
    return spec,hardware


async def run(build,bridge,out,timeout,preopen=False,compute_runtime=None,loader_diagnostics=False,smooth_check=False,n_lines=1,max_order=None,
        schedule='source-line',steady_local='SLT',port=4841):
    spec,hardware=pilot_spec(n_lines,preopen,smooth_check,schedule,steady_local);horizon,updates=schedule_updates(schedule,n_lines);owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,port=port,
        request_timeout=timeout,compute_runtime=compute_runtime,loader_diagnostics=loader_diagnostics,max_integration_order=max_order)
    result={'producer_completed':False,'physical_endpoints':None,'whole_testbed_qualified':False}
    try:
        await owner.open()
        with (out/'line_res.csv').open('x',newline='',buffering=1) as stream:
            writer=csv.DictWriter(stream,fieldnames=spec['read_channels']);writer.writeheader()
            writer.writerow({k:owner.snapshot[k] for k in spec['read_channels']})
            payload={name:0. for name in spec['payload']}
            for tick in range(1,round(horizon*10)+1):
                row=await owner.advance_to(tick*.1);writer.writerow({k:row[k] for k in spec['read_channels']})
                # Dual-line runs apply the single-line schedule to every line at the same ticks.
                if tick in updates:payload.update(updates[tick]);await owner.stage(f'{schedule}-{tick}',dict(payload))
                (out/'progress.json').write_text(json.dumps({'tick':tick,'sim_s':row['time']})+'\n')
        result.update(producer_completed=True,physical_endpoints={'time_s':owner.snapshot['time']},
            transactions=owner.transactions,native_requests=owner.native_requests)
    finally:await owner.close(graceful=result['producer_completed'])
    result['native_process_exit_code']=owner.process.returncode
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--wall-seconds',type=int,default=180)
    p.add_argument('--preopen',action='store_true');p.add_argument('--smooth-check',action='store_true',help='explicit adopted default');p.add_argument('--msl-check',action='store_true',help='legacy MSL-check line');p.add_argument('--compute-runtime',type=Path)
    p.add_argument('--smooth-check-variant',choices=SMOOTH_CHECK_VARIANTS);p.add_argument('--lines',type=int,choices=[1,2],default=1)
    p.add_argument('--max-integration-order',type=int,choices=range(1,6),help='DASSL order cap (numerical only)')
    p.add_argument('--schedule',choices=list(SCHEDULES),default='source-line')
    p.add_argument('--port',type=int,default=4841,help='local OPC UA port of the native owner; distinct ports let native runs proceed concurrently')
    p.add_argument('--steady-local',default='SLT',choices=['SLT','SLT-HFIX'],help='plant identity of the slt-* schedules')
    p.add_argument('--loader-diagnostics',action='store_true');a=p.parse_args();out=a.output.resolve()
    a.smooth_check=a.smooth_check_variant or (True if a.smooth_check else False if a.msl_check else None)
    receipt=out.with_name(out.name+'_bounded_receipt.json')
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or receipt.exists() or not 30<=a.wall_seconds<=(300 if a.schedule=='source-line' else 7200):raise ValueError('Fresh bounded output required')
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/run_native_line_pilot.py','sim/materialflow/line_channels.py','sim/processnet/native_io.py',
        'sim/processnet/native_clock.py','sim/processnet/native_runtime.py','sim/processnet/compute_runtime.py']:
        data=(ROOT/name).read_bytes();sources[name]=hashlib.sha256(data).hexdigest();target=out/'source'/name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    if a.steady_local!='SLT' and not a.schedule.startswith('slt-'):raise ValueError('--steady-local is for the slt-* schedules')
    spec,hardware=pilot_spec(a.lines,a.preopen,a.smooth_check,a.schedule,a.steady_local);horizon,updates=schedule_updates(a.schedule,a.lines)
    if a.schedule.startswith('slt-') and a.lines!=(2 if a.schedule.startswith('slt-dual') else 1):raise ValueError('Schedule and line count disagree')
    plan={**({'cip':True,'filling':True,'steady_local':a.steady_local} if a.schedule.startswith('slt-') else {}),'schedule':a.schedule,'schedule_updates':{str(k):v for k,v in updates.items()},'n_lines':a.lines,'max_integration_order':a.max_integration_order,'build':str(a.build.resolve()),'input_bridge':str(a.input_bridge.resolve()),'spec':spec,'hardware':hardware,
        'compute_runtime':str(a.compute_runtime.resolve()) if a.compute_runtime else None,'loader_diagnostics':a.loader_diagnostics,
        'wall_limit_s':a.wall_seconds,'request_timeout_s':120,'source_sha256':sources,'horizon_s':horizon,
        'scope':'Actual finite raw-source/line feed and clock pilot only; not a completed recipe or factory',
        'whole_testbed_qualified':False}
    if a.port!=4841:plan['native_port']=a.port
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');started=time.monotonic()
    record={'status':'running','whole_testbed_qualified':False};receipt.write_text(json.dumps(record,indent=2)+'\n')
    try:result=asyncio.run(asyncio.wait_for(run(a.build,a.input_bridge,out,120,a.preopen,a.compute_runtime,a.loader_diagnostics,a.smooth_check,a.lines,a.max_integration_order,a.schedule,a.steady_local,a.port),a.wall_seconds))
    except BaseException as exc:
        result={'producer_completed':False,'error':repr(exc),'traceback':traceback.format_exc(),
            'physical_endpoints':None,'whole_testbed_qualified':False};traceback.print_exc()
    record.update(status='wall_budget_exhausted' if result.get('error','').startswith('TimeoutError') else 'terminal',wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n');result['wall_s']=record['wall_s']
    (out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['producer_completed'] and result['native_process_exit_code']==0 else 1)


if __name__=='__main__':main()

"""Closed-loop recipe run with the IEC PLC (plan P, gate P2): the wet-line program in the official OpenPLC runtime
drives the native thermal filling line; run inside the CPS WSL distro.

Each 0.1 s the public instrument subset of the native snapshot is committed to the PLC as one Modbus/TCP image (Req
last); the PLC's acknowledged, completed scan is the command image, and every change is one epoch/receipt transaction
on the native owner, as in setup/run_native_recipe.py. A protocol violation (missing acknowledgement, wrong clock echo,
fault or safe latch) ends the run. Controller records are rebuilt from the PLC's outputs for the unchanged filling
reader; the full PLC exchange trace is kept for the independent trace audit.
"""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import time
import traceback

from sim.materialflow import wet_plc
from sim.materialflow.line_channels import thermal_line_spec
from sim.materialflow.recipe_plc import RECIPES
from sim.materialflow.wet_plc import RecordBuilder, WetPLCClient, WetPLCRuntime
from sim.processnet.native_io import NativeIOOwner
from setup.run_native_recipe import public_channels

ROOT=Path(__file__).resolve().parents[1]
PARTIAL={}  # survives an exception or wall timeout so the PLC records and transactions are never lost


class ProtocolViolation(RuntimeError):
    pass


async def run(build,bridge,plc_build,out,plan,timeout=120):
    n=plan['n_lines'];spec,_=thermal_line_spec(n,cip=True,filling=True,steady_local=plan['steady_local']);public=public_channels(n,True)
    owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,request_timeout=timeout)
    runtime=WetPLCRuntime(plc_build,out/'plc_runtime');cfg=wet_plc.config(plan);builder=RecordBuilder(plan)
    payload={k:0. for k in spec['payload']};stats={'exchanges':0,'latency_s':[],'polls':0}
    PARTIAL.update(owner=owner,runtime=runtime,builder=builder,stats=stats)
    result={'producer_completed':False,'physical_endpoints':None,'whole_testbed_qualified':False};client=None;status=None
    chain=hashlib.sha256()
    try:
        result['plc_build_receipt']=runtime.start();await owner.open();client=WetPLCClient()  # connect once the native owner is up
        with (out/'line_res.csv').open('x',newline='',buffering=1) as stream,(out/'plc_trace.jsonl').open('x',buffering=1<<20) as trace:
            writer=csv.DictWriter(stream,fieldnames=spec['read_channels']);writer.writeheader()
            writer.writerow({k:owner.snapshot[k] for k in spec['read_channels']});done_at=None
            for tick in range(1,round(plan['horizon_s']*10)+1):
                row=await owner.advance_to(tick*.1);writer.writerow({k:row[k] for k in spec['read_channels']})
                seen={k:row[k] for k in public}
                t0=time.perf_counter();qw,ql,regs=client.exchange(tick,cfg,seen);stats['latency_s'].append(time.perf_counter()-t0);stats['exchanges']+=1
                cmd,status,numbers=wet_plc.decode(qw,ql,n)
                line=json.dumps({'tick':tick,'seq':client.sequence,'qw':qw,'ql':ql,'in':regs[1:]},separators=(',',':'));chain.update(line.encode());trace.write(line+'\n')
                if status['configured']!=1 or status['safe_latched'] or status['fault'] or status['config_echo']!=[cfg['lines'],cfg['purge']]+cfg['steps']:
                    raise ProtocolViolation(json.dumps({'tick':tick,**{k:status[k] for k in ('configured','safe_latched','fault','config_echo')}}))
                builder.update(tick*.1,status,numbers,seen)
                nxt={k:cmd[k]/1000 for k in payload}
                if nxt!=payload:payload=nxt;await owner.stage(f'plc-{tick}',dict(payload))
                if done_at is None and status['all_done']:done_at=tick*.1
                if tick%10==0:(out/'progress.json').write_text(json.dumps({'tick':tick,'sim_s':row['time'],
                    'phases':[wet_plc.PHASES[status['lines'][i]['phase']] for i in status['lines']],'packages':len(builder.packages)})+'\n')
                if done_at is not None and tick*.1>=done_at+plan['tail_s']:break
        result.update(producer_completed=True,physical_endpoints={'time_s':owner.snapshot['time']},transactions=owner.transactions,
            native_requests=owner.native_requests,all_lines_done_s=done_at)
    finally:
        result.update(controller_log=builder.controller_log,packages=builder.packages,purges=builder.purges,filler_log=builder.filler_log,plc_trace_sha256_chain=chain.hexdigest())
        if status is not None:
            result['accepted']={i:{k:True for k in range(16) if s['accepted']>>k&1} for i,s in status['lines'].items()}
            result['final_phases']={i:wet_plc.PHASES[s['phase']] for i,s in status['lines'].items()}
        lat=sorted(stats['latency_s']) or [0.]
        result['plc']={'exchanges':stats['exchanges'],'polls':client.polls if client else 0,'latency_ms':{'median':1e3*lat[len(lat)//2],
            'p99':1e3*lat[int(.99*(len(lat)-1))],'max':1e3*lat[-1]}}
        if client:client.close()
        await owner.close(graceful=result['producer_completed'])
        result['plc']['runtime_exit']=runtime.stop()
    result['native_process_exit_code']=owner.process.returncode
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--plc-build',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--line',action='append',required=True,help='PROGRAM@start_s per line, e.g. R1,CIP,R2@2')
    p.add_argument('--steady-local',default='SLT',choices=['SLT','SLT-HFIX']);p.add_argument('--purge',action='store_true')
    p.add_argument('--horizon',type=float,required=True);p.add_argument('--tail',type=float,default=30.);p.add_argument('--wall-seconds',type=int,default=7200)
    a=p.parse_args();out=a.output.resolve();receipt=out.with_name(out.name+'_bounded_receipt.json')
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or receipt.exists() or not 30<=a.wall_seconds<=7200:raise ValueError('Fresh bounded output required')
    lines=[{'program':s.split('@')[0],'start_s':float(s.split('@')[1])} for s in a.line]
    steps={x for L in lines for x in L['program'].split(',')}
    if not steps<=set(RECIPES)|{'CIP'} or len(lines) not in (1,2) or any(len(L['program'].split(','))>4 for L in lines):
        raise ValueError('One or two lines with at most four known program steps required')
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/run_native_plc_recipe.py','sim/materialflow/wet_plc.py','plc/wet_line/WetLineControl.st','plc/wet_line/modbus_io.c',
                 'setup/run_native_recipe.py','sim/materialflow/line_channels.py','sim/processnet/native_io.py']:
        data=(ROOT/name).read_bytes();sources[name]=hashlib.sha256(data).hexdigest();target=out/'source'/name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    plan={'n_lines':len(lines),'lines':lines,'cip':True,'filling':True,'purge':a.purge,'steady_local':a.steady_local,
        'recipes':{k:RECIPES[k] for k in sorted(steps) if k in RECIPES},'horizon_s':a.horizon,'tail_s':a.tail,'build':str(a.build.resolve()),
        'input_bridge':str(a.input_bridge.resolve()),'plc_build':str(a.plc_build.resolve()),'controller':'IEC 61131-3 WetLineControl on official OpenPLC v4 (Modbus/TCP)',
        'public_controller_channels':public_channels(len(lines),True),'wall_limit_s':a.wall_seconds,'source_sha256':sources,
        'scope':'Closed-loop recipe run on the native thermal filling line with the IEC PLC; not factory admission','whole_testbed_qualified':False}
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');started=time.monotonic()
    record={'status':'running','whole_testbed_qualified':False};receipt.write_text(json.dumps(record,indent=2)+'\n')
    try:result=asyncio.run(asyncio.wait_for(run(a.build,a.input_bridge,a.plc_build,out,plan),a.wall_seconds))
    except BaseException as exc:
        result={'producer_completed':False,'error':repr(exc),'traceback':traceback.format_exc(),'physical_endpoints':None,'whole_testbed_qualified':False}
        if PARTIAL:
            owner,builder=PARTIAL['owner'],PARTIAL['builder']
            result.update(transactions=owner.transactions,last_observed_time_s=owner.snapshot.get('time'),
                native_process_exit_code=owner.process.returncode if owner.process else None,controller_log=builder.controller_log,
                packages=builder.packages,purges=builder.purges,filler_log=builder.filler_log,plc_exchanges=PARTIAL['stats']['exchanges'])
        traceback.print_exc()
    record.update(status='wall_budget_exhausted' if result.get('error','').startswith('TimeoutError') else 'terminal',wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n');result['wall_s']=record['wall_s']
    (out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('transactions','traceback','controller_log','filler_log','packages','purges','native_requests')},indent=2,default=str))
    raise SystemExit(0 if result['producer_completed'] and result.get('native_process_exit_code')==0 else 1)


if __name__=='__main__':main()

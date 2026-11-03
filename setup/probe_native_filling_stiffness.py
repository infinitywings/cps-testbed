"""Time-gated passive Jacobian capture replaying a recorded filling run's exact native transactions (diagnostic only).

The recorded case's prepare_write events give every controller transaction and its tick (transaction id
recipe-<tick>); this probe stages them on the same ticks of a fresh owner on the same build, with the
diagnostic input bridge capturing the first actual DASSL Jacobian at or after each listed time. No controller
runs, so the probe cannot diverge from the recorded command sequence. With --steady-local the same transactions
drive the SLM-1 revision of the case's plant; every published row is kept in line_res.csv so that the two plants can
be compared on identical commands.
"""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import time
import traceback
from sim.materialflow.line_channels import thermal_line_spec
from sim.processnet.native_io import NativeIOOwner,ROOT


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def transactions(case,spec):
    out={}
    for line in (case/'owner/io_events.jsonl').read_text().splitlines():
        e=json.loads(line)
        if e['event']!='prepare_write':continue
        tick=int(e['transaction_id'].rsplit('-',1)[1]);tags=e['tags']
        if tags[-1]!='requestedEpoch' or len(tags)-1!=len(spec['payload']):raise ValueError('Unexpected transaction layout')
        out[tick]=(e['transaction_id'],dict(zip(spec['payload'],e['values'][:-1])))
    return out


async def probe(build,bridge,out,txs,horizon_s,captures,progress,steady_local=False):
    spec,_=thermal_line_spec(1,cip=True,filling=True,steady_local=steady_local)
    owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,passive_jacobian_probe=True,
        jacobian_capture_times=list(captures),request_timeout=600)
    completed=False
    try:
        await owner.open()
        stream=(out/'line_res.csv').open('x',newline='',buffering=1)
        writer=csv.DictWriter(stream,fieldnames=spec['read_channels']);writer.writeheader()
        writer.writerow({k:owner.snapshot[k] for k in spec['read_channels']})
        if 0 in txs:await owner.stage(*txs[0])
        for tick in range(1,round(horizon_s*10)+1):
            row=await owner.advance_to(tick*.1);writer.writerow({k:row[k] for k in spec['read_channels']})
            if tick in txs:await owner.stage(*txs[tick])
            if tick%10==0:progress.write_text(json.dumps({'tick':tick,'sim_s':row['time']})+'\n')
        completed=True
        return {'boundary_reached':True,'observed_time_s':row['time'],'native_requests':owner.native_requests,'transactions':owner.transactions}
    finally:
        if 'stream' in locals():stream.close()
        await owner.close(graceful=completed)


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--build',type=Path,required=True)
    p.add_argument('--input-bridge',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--horizon-s',type=float,required=True);p.add_argument('--capture',type=float,action='append',required=True)
    p.add_argument('--wall-s',type=float,required=True)
    p.add_argument('--steady-local',nargs='?',const='SL',default=False,choices=['SL','SL2','SLC','SLD','SLS','SLT'],help='build is a steady-local revision of the case plant')
    p.add_argument('--worker-timing',action='store_true',help='case is a native_line_worker run: transaction N was staged after step N-1')
    p.add_argument('--tick-shift',type=int,default=0,help='robustness diagnostic: stage every transaction after the first this many ticks later (negative: earlier)')
    a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped diagnostic required')
    spec,_=thermal_line_spec(1,cip=True,filling=True,steady_local=a.steady_local)
    if json.loads((a.build/'manifest.json').read_text())['model']!=spec['model']:raise ValueError('Probe is scoped to the single filling line')
    case_plan=json.loads((a.case/'plan.json').read_text());case_build=Path(case_plan['build']).resolve()
    if case_build==a.build.resolve():
        if a.steady_local!=case_plan.get('steady_local',False):raise ValueError('A plain replay keeps the case plant identity')
    elif not a.steady_local:raise ValueError('A different build only as a steady-local revision of the case plant')
    # --tick-shift moves every transaction after the case's first (supply start-up) by the same number of ticks.
    recorded=transactions(a.case,spec);first=min(recorded);horizon=round(a.horizon_s*10)
    moved={(k if k==first else k+a.tick_shift)-a.worker_timing:v for k,v in recorded.items()}
    if len(moved)!=len(recorded) or min(moved)<0 or sorted(moved)!=[(k if k==first else k+a.tick_shift)-a.worker_timing for k in sorted(recorded)]:
        raise ValueError('Shift reorders transactions or moves one before t = 0')
    txs={k:v for k,v in moved.items() if k<=horizon}
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/probe_native_filling_stiffness.py','sim/processnet/native_io.py','sim/processnet/native_input_bridge.c',
            'sim/materialflow/line_channels.py']:
        raw=(ROOT/name).read_bytes();target=out/'source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        sources[name]=hashlib.sha256(raw).hexdigest()
    events=a.case/'owner/io_events.jsonl'
    (out/'plan.json').write_text(json.dumps({'case':str(a.case),'case_io_events_sha256':sha(events),'build':str(a.build.resolve()),
        'bridge':str(a.input_bridge.resolve()),'steady_local':a.steady_local,'worker_timing':a.worker_timing,'tick_shift':a.tick_shift,'case_build':str(case_build),'source_sha256':sources,'capture_times_s':a.capture,'horizon_s':a.horizon_s,'wall_limit_s':a.wall_s,
        'replayed_transactions':len(txs),'commanded_inputs':'the case\'s recorded native transactions on their recorded ticks; no controller',
        'tolerance':'build default','no_added_evaluations_or_state_writes':True,
        'scope':'Actual DASSL iteration Jacobians (finite-difference trial matrices) and solver counters; not validated physical poles',
        'whole_testbed_qualified':False},indent=2)+'\n')
    started=time.monotonic()
    try:result=asyncio.run(asyncio.wait_for(probe(a.build,a.input_bridge,out,txs,a.horizon_s,a.capture,out/'progress.json',a.steady_local),a.wall_s))
    except Exception as exc:result={'boundary_reached':False,'error':repr(exc),'traceback':traceback.format_exc()}
    result.update(wall_s=time.monotonic()-started,scope='Passive solver diagnostic; not a gate run or physical trajectory claim',
        whole_testbed_qualified=False,physical_endpoints=None)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()

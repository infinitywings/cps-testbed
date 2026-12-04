"""Closed-loop recipe run (plan C): the replaceable recipe soft-PLC drives the native thermal line through transactions.

The controller receives only the public instrument subset of each 0.1 s snapshot; every command change is one
epoch/receipt transaction. The full snapshot is recorded for the independent audit and the visual replay.
"""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import time
import traceback

from sim.materialflow import fill_sequencer
from sim.materialflow.fill_sequencer import FillSequencer
from sim.materialflow.line_channels import thermal_line_spec
from sim.materialflow.recipe_plc import RECIPES,RecipePLC
from sim.processnet.native_io import NativeIOOwner

ROOT=Path(__file__).resolve().parents[1]


def public_channels(n_lines,filling=False):
    names=[f'line[{i}].{n}' for i in range(1,n_lines+1) for n in
        ['measuredMixMass','measuredReactorMass','measuredBufferMass','measuredFraction1','measuredFraction2']+
        (['measuredReceiverMass','fillA.transferredMass','fillB.transferredMass'] if filling else [])]
    return names+[f'measuredReactorTemperature[{i}]' for i in range(1,n_lines+1)]+['hot.reservoirTemperature','cold.reservoirTemperature']


PARTIAL={}  # survives an exception or wall timeout so the controller log and transactions are never lost


async def run(build,bridge,out,plan,timeout=120):
    n=plan['n_lines'];filling=plan.get('filling',False);spec,_=thermal_line_spec(n,cip=plan.get('cip',False),filling=filling,steady_local=plan.get('steady_local',False));public=public_channels(n,filling)
    owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,request_timeout=timeout,port=plan.get('native_port',4841))
    plc=RecipePLC([(r['program'],r['start_s']) for r in plan['lines']],release_hold=plan.get('release_hold'));payload={k:0. for k in spec['payload']}
    pacer=None
    if plc.release_mode:
        # F1-RH (docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md): W3b's release hold instead of the at-charge downstream
        # hold, and the declared paced filling. Without plan['release_hold'] nothing below changes.
        from sim.materialflow import f1_release_hold
        if plan.get('filling_pace'):pacer=f1_release_hold.FillPacer(**plan['filling_pace'])
    fillers=[FillSequencer(i,purge=plan.get('purge',False)) for i in range(1,n+1)] if filling else []
    PARTIAL.update(owner=owner,plc=plc,fillers=fillers)
    result={'producer_completed':False,'physical_endpoints':None,'whole_testbed_qualified':False}
    try:
        await owner.open()
        with (out/'line_res.csv').open('x',newline='',buffering=1) as stream:
            writer=csv.DictWriter(stream,fieldnames=spec['read_channels']);writer.writeheader()
            writer.writerow({k:owner.snapshot[k] for k in spec['read_channels']});done_at=None
            for tick in range(1,round(plan['horizon_s']*10)+1):
                row=await owner.advance_to(tick*.1);writer.writerow({k:row[k] for k in spec['read_channels']})
                seen={k:row[k] for k in public}
                line_drained=lambda f:(f.idle() and not plc.discharge[f.line]['open'] and seen[f'line[{f.line}].measuredReceiverMass']<
                    fill_sequencer.RECEIVER_LOW_KG+fill_sequencer.TARGET_KG+fill_sequencer.START_MARGIN_KG)
                # Declared revision before RQ1 (per-batch filling): a line's next batch waits until its released batch is filled.
                if plc.release_mode:f1_release_hold.hold_flags(plc,fillers,seen)
                else:
                    for f in fillers:plc.downstream_hold[f.line]=plc.lines[f.line-1].released>0 and not line_drained(f)
                nxt=plc.scan(tick*.1,seen,payload)
                if pacer:pacer.update(tick*.1,plc)
                if fillers:
                    cmd=dict(payload if nxt is None else nxt)
                    # Declared revision after F1 v1: a batch goes to filling only once all of it is in the receiver (a batch
                    # released and the buffer discharge closed). Before RQ1 this holds per batch, not only after the
                    # programme; for a single-batch programme the two rules coincide.
                    for f in fillers:
                        L=plc.lines[f.line-1]
                        f.scan(tick*.1,seen,cmd,production_open=L.released>0 and L.phase!='release' and not plc.discharge[f.line]['open']
                            and (pacer is None or pacer.allow(tick*.1,f)))
                    nxt=cmd if cmd!=payload else None
                if nxt is not None:payload=nxt;await owner.stage(f'recipe-{tick}',dict(payload))
                drained=all(line_drained(f) for f in fillers)
                if done_at is None and all(L.phase=='done' for L in plc.lines) and drained:done_at=tick*.1
                if tick%10==0:(out/'progress.json').write_text(json.dumps({'tick':tick,'sim_s':row['time'],'phases':[L.phase for L in plc.lines],
                    'packages':sum(len(f.packages) for f in fillers)})+'\n')
                if done_at is not None and tick*.1>=done_at+plan['tail_s']:break
        result.update(producer_completed=True,physical_endpoints={'time_s':owner.snapshot['time']},transactions=owner.transactions,
            native_requests=owner.native_requests,all_lines_done_s=done_at)
    finally:
        result['controller_log']=[e for L in plc.lines for e in L.log]
        if fillers:result.update(packages=[p for f in fillers for p in f.packages],purges=[p for f in fillers for p in f.purges],filler_log=[e for f in fillers for e in f.log])
        result['accepted']={L.line:L.accepted for L in plc.lines};result['final_phases']={L.line:L.phase for L in plc.lines}
        if plc.release_mode:result['release_hold']={L.line:{'held_episodes':L.held_episodes,'release_heel_kg':L.release_heel_kg} for L in plc.lines}
        await owner.close(graceful=result['producer_completed'])
    result['native_process_exit_code']=owner.process.returncode
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--line',action='append',required=True,help='PROGRAM@start_s per line, e.g. R1,CIP,R2@2')
    p.add_argument('--cip',action='store_true',help='plant has the CIP drain-to-waste route (ProductionLineInput)')
    p.add_argument('--filling',action='store_true',help='plant has the receiver dosing heads (FillingLineInput); needs --cip')
    p.add_argument('--steady-local',nargs='?',const='SL',default=False,choices=['SL','SL2','SLC','SLD','SLS','SLT','SLT-HFIX'],help='plant is a steady-local revision (SL: SLM-1, SL2: SLM-1b; SLT-HFIX: SLM-2b with the plan H-fix protections); needs --filling')
    p.add_argument('--purge',action='store_true',help='declared start-up purge of each water-primed hose before its first package (RQ2 v2)')
    p.add_argument('--horizon',type=float,required=True);p.add_argument('--tail',type=float,default=30.);p.add_argument('--wall-seconds',type=int,default=7200)
    p.add_argument('--port',type=int,default=4841,help='local OPC UA port of the native owner; distinct ports let native runs proceed concurrently')
    p.add_argument('--release-hold',action='store_true',help='F1-RH: W3b release hold (declared key) instead of the at-charge hold; needs --filling')
    p.add_argument('--pace-period-s',type=float,help='F1-RH paced filling: seconds between two openings of a line; needs --release-hold')
    p.add_argument('--pace-hold-dwell-s',type=float,help='F1-RH paced filling: unpaced once the line has been held this long')
    a=p.parse_args();out=a.output.resolve();receipt=out.with_name(out.name+'_bounded_receipt.json')
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or receipt.exists() or not 30<=a.wall_seconds<=7200:raise ValueError('Fresh bounded output required')
    lines=[{'program':s.split('@')[0],'start_s':float(s.split('@')[1])} for s in a.line]
    steps={x for L in lines for x in L['program'].split(',')}
    if not steps<=set(RECIPES)|({'CIP'} if a.cip else set()) or len(lines) not in (1,2):raise ValueError('One or two lines with known program steps required')
    if a.filling and not a.cip:raise ValueError('The filling plant includes the CIP route')
    if a.steady_local and not a.filling:raise ValueError('SLM-1 is declared for the filling plant only')
    if a.purge and not a.filling:raise ValueError('The start-up purge is declared for the filling plant only')
    if a.release_hold and not a.filling:raise ValueError('The release hold is declared for the filling plant only')
    if (a.pace_period_s is None)!=(a.pace_hold_dwell_s is None) or (a.pace_period_s is not None and not a.release_hold):
        raise ValueError('Paced filling needs both pace options and --release-hold')
    out.mkdir(parents=True,exist_ok=False);sources={}
    names=['setup/run_native_recipe.py','sim/materialflow/recipe_plc.py','sim/materialflow/fill_sequencer.py','sim/materialflow/line_channels.py','sim/processnet/native_io.py']
    if a.release_hold:names+=['sim/materialflow/release_hold.py','sim/materialflow/f1_release_hold.py']
    for name in names:
        data=(ROOT/name).read_bytes();sources[name]=hashlib.sha256(data).hexdigest();target=out/'source'/name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    plan={'n_lines':len(lines),'lines':lines,'cip':a.cip,'filling':a.filling,'purge':a.purge,'steady_local':a.steady_local,'recipes':{k:RECIPES[k] for k in sorted(steps) if k in RECIPES},'horizon_s':a.horizon,'tail_s':a.tail,
        'build':str(a.build.resolve()),'input_bridge':str(a.input_bridge.resolve()),'public_controller_channels':public_channels(len(lines),a.filling),
        'wall_limit_s':a.wall_seconds,'source_sha256':sources,'scope':'Closed-loop recipe run on the native thermal line; not factory admission',
        'whole_testbed_qualified':False}
    if a.port!=4841:plan['native_port']=a.port
    if a.release_hold:
        from sim.materialflow import f1_release_hold,release_hold
        plan['release_hold']=dict(release_hold.KEY);plan['f1_declaration']='docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md#decision'
        if a.pace_period_s is not None:plan['filling_pace']=f1_release_hold.FillPacer(a.pace_period_s,a.pace_hold_dwell_s).describe()
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');started=time.monotonic()
    record={'status':'running','whole_testbed_qualified':False};receipt.write_text(json.dumps(record,indent=2)+'\n')
    try:result=asyncio.run(asyncio.wait_for(run(a.build,a.input_bridge,out,plan),a.wall_seconds))
    except BaseException as exc:
        result={'producer_completed':False,'error':repr(exc),'traceback':traceback.format_exc(),'physical_endpoints':None,'whole_testbed_qualified':False}
        if PARTIAL:
            owner,plc=PARTIAL['owner'],PARTIAL['plc']
            result.update(transactions=owner.transactions,last_observed_time_s=owner.snapshot.get('time'),native_process_exit_code=owner.process.returncode if owner.process else None,
                controller_log=[e for L in plc.lines for e in L.log],packages=[p for f in PARTIAL['fillers'] for p in f.packages],purges=[p for f in PARTIAL['fillers'] for p in f.purges],
                filler_log=[e for f in PARTIAL['fillers'] for e in f.log],final_phases={L.line:L.phase for L in plc.lines},accepted={L.line:L.accepted for L in plc.lines})
        traceback.print_exc()
    record.update(status='wall_budget_exhausted' if result.get('error','').startswith('TimeoutError') else 'terminal',wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n');result['wall_s']=record['wall_s']
    (out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('transactions','traceback')},indent=2,default=str))
    raise SystemExit(0 if result['producer_completed'] and result.get('native_process_exit_code')==0 else 1)


if __name__=='__main__':main()

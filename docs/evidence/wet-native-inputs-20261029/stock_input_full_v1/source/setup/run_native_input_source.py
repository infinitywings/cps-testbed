"""Fixed 20s input program through a native owner; no outcome-driven steps."""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import time
import traceback

from setup.probe_native_input_contract import source_spec
from sim.processnet.native_io import NativeIOOwner

ROOT=Path(__file__).resolve().parents[1]
PROGRAM={10:{'pump':.8,'feed_a':0.,'feed_b':0.},20:{'pump':.8,'feed_a':1.,'feed_b':0.},
    100:{'pump':.8,'feed_a':1.,'feed_b':1.}}


async def run(build,bridge,out,profile):
    model='CPSNativeIO.'+('WaterInput' if profile=='water' else 'StockInput')
    spec=source_spec(model);owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge)
    observations=[]
    try:
        await owner.open();observations.append(dict(owner.snapshot))
        with (out/'source_res.csv').open('x',newline='',buffering=1) as stream:
            writer=csv.DictWriter(stream,fieldnames=spec['read_channels']);writer.writeheader()
            writer.writerow({k:owner.snapshot[k] for k in spec['read_channels']})
            for tick in range(1,201):
                row=await owner.advance_to(tick*.1);observations.append(row)
                writer.writerow({k:row[k] for k in spec['read_channels']})
                # Inputs become eligible after this actual published time. The
                # next native release applies them at this same physical time;
                # the public receipt is observed on the next published frame.
                if tick in PROGRAM:await owner.stage('source-'+str(tick),PROGRAM[tick])
                (out/'progress.json').write_text(json.dumps({'tick':tick,'sim_s':row['time']})+'\n')
        result={'producer_completed':True,'rows':len(observations),'end_s':owner.snapshot['time'],
            'transactions':owner.transactions,'native_requests':owner.native_requests,
            'scope':'Typed input-controlled source only; independent physical/reference audit required',
            'whole_testbed_qualified':False}
    finally:await owner.close()
    result['native_process_exit_code']=owner.process.returncode
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True)
    p.add_argument('--input-bridge',type=Path,required=True);p.add_argument('--profile',choices=['water','stock'],required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--wall-seconds',type=int,default=180);a=p.parse_args()
    out=a.output.resolve();receipt=out.with_name(out.name+'_bounded_receipt.json')
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or receipt.exists() or not 30<=a.wall_seconds<=300:raise ValueError('Fresh bounded output required')
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/run_native_input_source.py','setup/probe_native_input_contract.py','sim/processnet/native_io.py',
        'sim/processnet/native_clock.py','sim/processnet/native_runtime.py','sim/materialflow/source_channels.py']:
        data=(ROOT/name).read_bytes();sources[name]=hashlib.sha256(data).hexdigest();target=out/'source'/name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    plan={'build':str(a.build.resolve()),'input_bridge':str(a.input_bridge.resolve()),'profile':a.profile,
        'program':PROGRAM,'input_applied_at_s':[1.,2.,10.],'observation_interval_s':.1,'end_s':20.,
        'wall_limit_s':a.wall_seconds,'source_sha256':sources,'whole_testbed_qualified':False}
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');started=time.monotonic()
    record={'status':'running','scope':'Native input-controlled source only','whole_testbed_qualified':False}
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    try:result=asyncio.run(asyncio.wait_for(run(a.build,a.input_bridge,out,a.profile),a.wall_seconds))
    except BaseException as exc:
        result={'producer_completed':False,'error':repr(exc),'traceback':traceback.format_exc(),
            'physical_endpoints':None,'whole_testbed_qualified':False};traceback.print_exc()
    record.update(status='terminal',wall_s=time.monotonic()-started);receipt.write_text(json.dumps(record,indent=2)+'\n')
    result['wall_s']=record['wall_s'];(out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['producer_completed'] and result['native_process_exit_code']==0 else 1)


if __name__=='__main__':main()

"""Time-gated passive Jacobian capture on the adopted default line, replaying the 20 s gate schedule."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time
import traceback
from sim.materialflow.line_channels import source_line_spec
from sim.processnet.native_io import NativeIOOwner,ROOT

CAPTURE_TIMES_S=(.45,2.5,3.5,4.5,7.,10.5,12.,15.)
WALL_S=300


async def probe(build,bridge,out,progress):
    spec,_=source_line_spec();owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,passive_jacobian_probe=True,
        jacobian_capture_times=list(CAPTURE_TIMES_S),request_timeout=120)
    completed=False
    try:
        await owner.open();payload={name:0. for name in spec['payload']}
        for tick in range(1,201):
            row=await owner.advance_to(tick*.1)
            if tick==10:payload.update(water_pump=.8,stock_pump=.8)
            if tick==20:payload['line1_water_inlet']=1.
            if tick==100:payload['line1_stock_inlet']=1.
            if tick in (10,20,100):await owner.stage('source-line-'+str(tick),dict(payload))
            progress.write_text(json.dumps({'tick':tick,'sim_s':row['time']})+'\n')
        completed=True
        return {'boundary_reached':True,'observed_time_s':row['time'],'native_requests':owner.native_requests,'transactions':owner.transactions}
    finally:await owner.close(graceful=completed)


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped diagnostic required')
    model=json.loads((a.build/'manifest.json').read_text())['model']
    if model!=source_line_spec()[0]['model']:raise ValueError('Probe is scoped to the adopted default line build')
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/probe_native_stiffness_jacobians.py','sim/processnet/native_io.py','sim/processnet/native_input_bridge.c',
            'sim/materialflow/line_channels.py']:
        raw=(ROOT/name).read_bytes();target=out/'source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        sources[name]=hashlib.sha256(raw).hexdigest()
    (out/'plan.json').write_text(json.dumps({'build':str(a.build.resolve()),'bridge':str(a.input_bridge.resolve()),
        'source_sha256':sources,'capture_times_s':CAPTURE_TIMES_S,'horizon_s':20.,'wall_limit_s':WALL_S,
        'commanded_inputs':'gate schedule: pumps 0.8 at 1 s, line1 water at 2 s, line1 stock at 10 s',
        'tolerance':'build default','no_added_evaluations_or_state_writes':True,
        'scope':'Actual DASSL iteration Jacobians (finite-difference trial matrices) and solver counters; not validated physical poles',
        'whole_testbed_qualified':False},indent=2)+'\n')
    started=time.monotonic()
    try:result=asyncio.run(asyncio.wait_for(probe(a.build,a.input_bridge,out,out/'progress.json'),WALL_S))
    except Exception as exc:result={'boundary_reached':False,'error':repr(exc),'traceback':traceback.format_exc()}
    result.update(wall_s=time.monotonic()-started,scope='Passive solver diagnostic; not a gate run or physical trajectory claim',
        whole_testbed_qualified=False,physical_endpoints=None)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()

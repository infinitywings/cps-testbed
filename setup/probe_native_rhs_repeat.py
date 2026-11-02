"""Passive capture of real native RHS callbacks; never perturb or repair states."""
import argparse
import asyncio
import json
from pathlib import Path
import time
import traceback
from sim.materialflow.line_channels import source_line_spec
from sim.processnet.native_io import NativeIOOwner,ROOT


async def probe(build,bridge,out):
    spec,_=source_line_spec(smooth_check=False);owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,passive_rhs_probe=True,request_timeout=60)
    try:
        await owner.open();initial=dict(owner.snapshot);row=await owner.advance_to(.1)
        return {'requested_boundary_reached':True,'initial_time_s':initial['time'],'observed_time_s':row['time'],
            'native_requests':owner.native_requests,'whole_testbed_qualified':False,'physical_endpoints':None}
    finally:await owner.close(graceful=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped diagnostic required')
    out.mkdir(parents=True,exist_ok=False);(out/'executed_probe.py').write_bytes(Path(__file__).read_bytes());started=time.monotonic()
    try:result=asyncio.run(asyncio.wait_for(probe(a.build,a.input_bridge,out),75))
    except Exception as exc:result={'requested_boundary_reached':False,'error':repr(exc),'traceback':traceback.format_exc(),'whole_testbed_qualified':False,'physical_endpoints':None}
    result.update(scope='Passive first1000 actual ODE calls only; no extra function calls or state/parameter/input writes',wall_s=time.monotonic()-started)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()

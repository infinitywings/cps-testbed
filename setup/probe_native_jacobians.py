"""Passive actual-matrix/ODE-context capture in a fresh original native process."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time
import traceback
from sim.materialflow.line_channels import source_line_spec
from sim.processnet.native_io import NativeIOOwner,ROOT


async def probe(build,bridge,out,nominal_floor=False):
    spec,_=source_line_spec(smooth_check=False);owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,
        passive_rhs_probe=True,passive_jacobian_probe=True,jacobian_nominal_floor=nominal_floor,request_timeout=60)
    try:
        await owner.open();row=await owner.advance_to(.1)
        return {'boundary_reached':True,'observed_time_s':row['time'],'native_requests':owner.native_requests}
    finally:await owner.close(graceful=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--nominal-floor',action='store_true');a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped diagnostic required')
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/probe_native_jacobians.py','sim/processnet/native_io.py','sim/processnet/native_input_bridge.c']:
        raw=(ROOT/name).read_bytes();target=out/'source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        sources[name]=hashlib.sha256(raw).hexdigest()
    (out/'plan.json').write_text(json.dumps({'build':str(a.build.resolve()),'bridge':str(a.input_bridge.resolve()),
        'source_sha256':sources,'matrix_limit':3,'rhs_limit':1000,'boundary_s':.1,'wall_limit_s':75,
        'jacobian_nominal_floor':a.nominal_floor,
        'no_added_evaluations_or_state_writes':True,'whole_testbed_qualified':False},indent=2)+'\n')
    started=time.monotonic()
    try:result=asyncio.run(asyncio.wait_for(probe(a.build,a.input_bridge,out,a.nominal_floor),75))
    except Exception as exc:result={'boundary_reached':False,'error':repr(exc),'traceback':traceback.format_exc()}
    result.update(wall_s=time.monotonic()-started,scope='Actual native numerical Jacobian and trial RHS diagnostic only',
        whole_testbed_qualified=False,physical_endpoints=None)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()

"""Counter-only branch diagnostic of the frozen idle line in a fresh native process."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time
import traceback
import xml.etree.ElementTree as ET
from sim.materialflow.line_channels import SMOOTH_CHECK_VARIANTS,source_line_spec
from sim.processnet.native_io import NativeIOOwner,ROOT

SIGNALS=[('recirculation','line[1].recirculation.mover.vol.dynBal.medium.p','line[1].circulation.pipe.mediums[1].p'),
         ('water_pump','water.pump.mover.vol.dynBal.medium.p','water.header.pipe.mediums[1].p'),
         ('stock_pump','stock.pump.mover.vol.dynBal.medium.p','stock.header.pipe.mediums[1].p'),
         ('stock_feed_actuator','line[1].stockFeed.drive.internalPosition',None),
         ('water_feed_actuator','line[1].waterFeed.drive.internalPosition',None)]
HORIZON_S=1.0;TICK_S=.1;WALL_S=120


async def probe(build,bridge,out,counter,progress,smooth_check=False):
    spec,_=source_line_spec(smooth_check=smooth_check);owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge,branch_counter=counter,request_timeout=110)
    completed=False
    try:
        await owner.open()
        for tick in range(1,round(HORIZON_S/TICK_S)+1):
            row=await owner.advance_to(tick*TICK_S);progress.write_text(json.dumps({'tick':tick,'sim_s':row['time']})+'\n')
        completed=True
        return {'boundary_reached':True,'observed_time_s':row['time'],'native_requests':owner.native_requests}
    finally:await owner.close(graceful=completed)


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--smooth-check',action='store_true')
    p.add_argument('--smooth-check-variant',choices=SMOOTH_CHECK_VARIANTS)
    p.add_argument('--msl-check',action='store_true')
    a=p.parse_args();out=a.output.resolve();a.smooth_check=a.smooth_check_variant or (True if a.smooth_check else False if a.msl_check else None)
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped diagnostic required')
    model=json.loads((a.build/'manifest.json').read_text())['model']
    index={v.get('name'):int(v.get('classIndex')) for v in ET.parse(a.build/'runtime'/(model+'_init.xml')).getroot().find('ModelVariables') if v.get('classType')=='rSta'}
    counter={'windows':round(HORIZON_S/TICK_S)+2,'window_s':TICK_S,'signals':[{'name':n,'upstream':u,'downstream':d,
        'upstream_index':index[u],'downstream_index':index[d] if d else -1} for n,u,d in SIGNALS]}
    out.mkdir(parents=True,exist_ok=False);sources={}
    for name in ['setup/probe_native_branch_counters.py','sim/processnet/native_io.py','sim/processnet/native_input_bridge.c','sim/materialflow/line_channels.py']:
        raw=(ROOT/name).read_bytes();target=out/'source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        sources[name]=hashlib.sha256(raw).hexdigest()
    (out/'plan.json').write_text(json.dumps({'build':str(a.build.resolve()),'bridge':str(a.input_bridge.resolve()),
        'source_sha256':sources,'horizon_s':HORIZON_S,'public_tick_s':TICK_S,'wall_limit_s':WALL_S,'commanded_inputs':'none',
        'tolerance':'build default (baseline)','jacobian_nominal_floor':False,'smooth_check_candidate':a.smooth_check,'branch_counter':counter,
        'criteria':{'support':'at least one retry burst after 0.07 s AND >=50% of callbacks in 0.1 s windows with >=1 recirculation sign change',
            'refute':'no retry burst after 0.07 s OR <20% of callbacks in windows with recirculation sign changes',
            'inconclusive':'process failure or censoring before 0.5 s','otherwise':'mixed: neither support nor refute'},
        'no_added_evaluations_or_state_writes':True,'no_state_vectors':True,'whole_testbed_qualified':False},indent=2)+'\n')
    started=time.monotonic()
    try:result=asyncio.run(asyncio.wait_for(probe(a.build,a.input_bridge,out,counter,out/'progress.json',a.smooth_check),WALL_S))
    except Exception as exc:result={'boundary_reached':False,'error':repr(exc),'traceback':traceback.format_exc()}
    result.update(wall_s=time.monotonic()-started,scope='Counter-only native solver-callback diagnostic of the idle line; not a physical trajectory',
        whole_testbed_qualified=False,physical_endpoints=None)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()

"""Read-only alias/canonical namespace diagnostic at real paused time zero."""
import argparse
import asyncio
import json
from pathlib import Path
import time
import traceback
from sim.materialflow.line_channels import source_line_spec
from sim.processnet.native_io import NativeIOOwner,ROOT


async def probe(build,bridge,out):
    spec,_=source_line_spec(smooth_check=False);owner=NativeIOOwner(build,out/'owner',spec,input_bridge=bridge)
    try:
        await owner.open();pairs=[]
        for name in ['water.raw.mass','stock.raw.mass','line[1].mix1.mass','line[1].receiver.energy']:
            binding=owner.read_bindings[name];direct=None;error=None
            try:
                node=await owner.client.nodes.objects.get_child(['1:'+name]);direct=await node.read_value()
            except Exception as exc:error=repr(exc)
            pairs.append({'declared_name':name,'binding':binding,'direct_published_value':direct,
                'direct_error':error,'canonical_published_value':owner.snapshot[name]})
        return {'diagnostic_completed':True,'time_s':owner.snapshot['time'],'pairs':pairs,'snapshot':owner.snapshot,
            'native_step_requests':owner.native_requests,'scope':'Read-only alias export diagnostic before physical advance',
            'whole_testbed_qualified':False}
    finally:await owner.close(graceful=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped output required')
    out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes());started=time.monotonic()
    try:result=asyncio.run(asyncio.wait_for(probe(a.build,a.input_bridge,out),60))
    except Exception as exc:result={'diagnostic_completed':False,'error':repr(exc),'traceback':traceback.format_exc(),'whole_testbed_qualified':False}
    result['wall_s']=time.monotonic()-started;(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='snapshot'},indent=2));raise SystemExit(0 if result['diagnostic_completed'] else 1)


if __name__=='__main__':main()

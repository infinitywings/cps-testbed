"""Bounded actual staging/consumption/replay probe; no physical-state writes."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time
import traceback

from sim.materialflow.source_channels import FIELDS
from sim.processnet.native_io import NativeIOOwner

ROOT=Path(__file__).resolve().parents[1]
RECEIPT={'epoch':'consumedEpoch','time':'consumedAt','pump':'appliedPump','feed_a':'appliedFeedA',
    'feed_b':'appliedFeedB','reject_count':'rejectedCommits'}


def source_spec(model):
    return {'model':model,'payload':{name:{'node':node,'minimum':0.,'maximum':1.}
        for name,node in [('pump','requestedPump'),('feed_a','requestedFeedA'),('feed_b','requestedFeedB')]},
        'epoch':'requestedEpoch','commit':'commitRequest','receipt':RECEIPT,
        'read_channels':['time',*FIELDS,*RECEIPT.values()]}


async def probe(build,out,bridge):
    owner=NativeIOOwner(build,out/'owner',source_spec('CPSNativeIO.WaterInput'),input_bridge=bridge);checks={};data={}
    try:
        await owner.open();data['boot_initial']=dict(owner.snapshot)
        # Stock native startup waits once before entering server_update. Expose
        # this real safe physical step; never relabel the ready time as zero.
        await owner.advance_to(.1);initial=dict(owner.snapshot);data['ready']=initial
        checks['safe_boot']=(data['boot_initial']['time']==0 and abs(initial['time']-.1)<1e-8 and
            initial['consumedEpoch']==0 and initial['source.pumpCommand']==0)
        boot_requests=owner.native_requests
        payload={'pump':.2,'feed_a':0.,'feed_b':0.}
        await owner.prepare('source-tx-1',payload);data['staged']=dict(owner.snapshot)
        checks['staging_is_not_consumption']=(owner.snapshot['consumedEpoch']==0 and
            owner.snapshot['appliedPump']==0 and owner.snapshot['time']==initial['time'] and owner.native_requests==boot_requests)
        await owner.commit('source-tx-1');await owner.advance_to(.2)
        data['after_commit']=dict(owner.snapshot);data['receipt']=owner.receipt('source-tx-1')
        receipt=data['receipt']
        checks['actual_model_consumption']=(receipt['status']=='consumed' and receipt['payload_matches'] and
            abs(receipt['receipt']['consumed_at_s']-initial['time'])<1e-8)
        checks['actuator_responded']=owner.snapshot['source.pump.actualRPM']>0 and owner.snapshot['source.pumpCommand']==.2
        before=owner.writes,owner.native_requests,owner.snapshot['time']
        owner.record('application_receipt_omitted',transaction_id='source-tx-1',scope='Same-owner application-reply fault only')
        await owner.stage('source-tx-1',payload)
        checks['retry_has_no_duplicate_effect']=(owner.writes,owner.native_requests,owner.snapshot['time'])==before
        conflict=False
        try:await owner.stage('source-tx-1',{'pump':.4,'feed_a':0.,'feed_b':0.})
        except ValueError:conflict=True
        checks['client_id_conflict_rejected']=conflict and (owner.writes,owner.native_requests,owner.snapshot['time'])==before
        # Deliberate conflicting replay through declared process/protocol inputs,
        # bypassing the client cache to test the model-side latch itself.
        owner.record('raw_conflicting_replay',epoch=1,pump=.4,commit=False)
        await owner.client.write_values([owner.nodes[n] for n in ['requestedPump','requestedFeedA','requestedFeedB','requestedEpoch']],
            [.4,0.,0.,1.])
        await owner.nodes['commitRequest'].write_value(False)
        await owner.advance_to(.3);data['after_conflicting_replay']=dict(owner.snapshot)
        checks['model_conflict_held_actual_command']=(owner.snapshot['consumedEpoch']==1 and owner.snapshot['appliedPump']==.2 and
            owner.snapshot['source.pumpCommand']==.2 and owner.snapshot['rejectedCommits']==initial['rejectedCommits']+1)
        data['native_requests']=owner.native_requests
        return {'contract_probe_completed':all(checks.values()),'checks':checks,'observations':data,
            'scope':'Actual source input/receipt and same-owner replay probe through0.3s only; ready at0.1s',
            'whole_testbed_qualified':False,'full_physical_endpoints':None}
    finally:await owner.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--input-bridge',type=Path,required=True)
    p.add_argument('--wall-seconds',type=int,default=90);a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or not 30<=a.wall_seconds<=180:raise ValueError('Fresh bounded output required')
    out.mkdir(parents=True,exist_ok=False);started=time.monotonic()
    sources={}
    for name in ['setup/probe_native_input_contract.py','sim/processnet/native_io.py','sim/processnet/native_clock.py',
        'sim/processnet/native_runtime.py','sim/materialflow/source_channels.py','sim/processnet/native_input_bridge.c']:
        data=(ROOT/name).read_bytes();sources[name]=hashlib.sha256(data).hexdigest();target=out/'source'/name
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    plan={'build':str(a.build.resolve()),'input_bridge':str(a.input_bridge.resolve()),'wall_limit_s':a.wall_seconds,'source_sha256':sources,
        'scope':'Input contract probe only; not a full physical source run','whole_testbed_qualified':False}
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    record={'status':'running','scope':plan['scope'],'whole_testbed_qualified':False}
    receipt=out.with_name(out.name+'_bounded_receipt.json');receipt.write_text(json.dumps(record,indent=2)+'\n')
    try:result=asyncio.run(asyncio.wait_for(probe(a.build,out,a.input_bridge),a.wall_seconds))
    except BaseException as exc:result={'contract_probe_completed':False,'error':repr(exc),'traceback':traceback.format_exc(),
        'full_physical_endpoints':None,'whole_testbed_qualified':False};traceback.print_exc()
    record.update(status='terminal',wall_s=time.monotonic()-started);receipt.write_text(json.dumps(record,indent=2)+'\n')
    result['wall_s']=record['wall_s'];(out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='observations'},indent=2))
    raise SystemExit(0 if result['contract_probe_completed'] else 1)


if __name__=='__main__':main()

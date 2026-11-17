"""C3 development probe (not gate evidence): checkpoint and restore of the native production-and-filling plant.

Open-loop replay of a recorded native-line run's staged transactions (native_line/result.json). Owner A runs from
t=0 to the checkpoint tick K, captures every published variable (sim.processnet.native_checkpoint.capture) and
continues to K+M uninterrupted. Owner B is a fresh process of the same build restored from the checkpoint at K and
driven through the same transactions to K+M. Written: A's rows (must equal the recording's line_res.csv), B's rows,
per-channel differences, and the epoch/receipt continuity at the restore.

Run in the WSL distro with the OPC UA client venv, from the repository root.
"""
import argparse
import asyncio
import csv
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.materialflow.line_channels import thermal_line_spec  # noqa: E402
from sim.processnet.native_checkpoint import RestoredNativeIOOwner, capture  # noqa: E402
from sim.processnet.native_io import NativeIOOwner  # noqa: E402

DT=.1


def num(v):
    if v in (True,'True'):return 1.
    if v in (False,'False'):return 0.
    return float(v)


def load(reference):
    res=json.loads((reference/'result.json').read_text())
    txs={int(t.rsplit('-',1)[1]):tx['payload'] for t,tx in res['transactions'].items()}
    rows=list(csv.DictReader((reference/'line_res.csv').open()))
    return txs,rows


async def drive(owner,txs,start,end,rows,spec):
    for tick in range(start,end):
        if tick in txs:await owner.stage(f'native-line-{tick}',dict(txs[tick]))
        row=await owner.advance_to((tick+1)*DT);rows.append({k:row[k] for k in spec['read_channels']})


def compare(a,b,channels):
    worst={}
    for ra,rb in zip(a,b):
        for k in channels:
            x,y=num(ra[k]),num(rb[k]);d=abs(x-y)
            if d>worst.get(k,(0,))[0]:worst[k]=(d,d/max(abs(x),1e-12),float(ra['time']))
    return dict(sorted(worst.items(),key=lambda kv:-kv[1][1]))


async def main():
    p=argparse.ArgumentParser()
    p.add_argument('reference',type=Path,help='native_line folder of a recorded run')
    p.add_argument('--build',type=Path,default=ROOT/'outputs/wet_native_slmstall_20261103/filling_slt_build_v1')
    p.add_argument('--input-bridge',type=Path,default=ROOT/'outputs/wet_native_line_20261029/input_bridge_build_v4')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--checkpoint-tick',type=int,required=True)
    p.add_argument('--horizon',type=int,default=600)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    spec,_=thermal_line_spec(1,cip=True,filling=True,steady_local='SLT');txs,ref=load(a.reference)
    K,M=a.checkpoint_tick,a.horizon;out={'reference':str(a.reference),'checkpoint_tick':K,'horizon':M}
    A=NativeIOOwner(a.build,a.output/'A',spec,input_bridge=a.input_bridge,port=4841,request_timeout=900)
    rows_a=[];t0=time.monotonic()
    try:
        await A.open();rows_a.append({k:A.snapshot[k] for k in spec['read_channels']})
        await drive(A,txs,0,K,rows_a,spec);out['A_wall_to_checkpoint_s']=time.monotonic()-t0
        record,values=await capture(A,a.output/'checkpoint','k%d'%K);out['checkpoint']={k:record[k] for k in record if k!='snapshot'}
        await drive(A,txs,K,K+M,rows_a,spec)
    finally:await A.close()
    out['A_equals_recording']=all(num(r[k])==num(ref[i][k]) for i,r in enumerate(rows_a) for k in spec['read_channels'] if k in ref[i])
    restore={'file':str((a.output/'checkpoint'/('k%d.mat'%K)).resolve()),'time':record['native_time_s'],'inputs':record['inputs']}
    B=RestoredNativeIOOwner(a.build,a.output/'B',spec,input_bridge=a.input_bridge,port=4842,request_timeout=900,restore=restore)
    rows_b=[]
    try:
        await B.open();first={k:B.snapshot[k] for k in spec['read_channels']}
        out['restore_open']={'native_time_s':B.snapshot['time'],'owner_epoch':B.epoch,'owner_commit_bit':B.commit_bit,
            'checkpoint_epoch':record['owner_epoch'],'checkpoint_commit_bit':record['owner_commit_bit']}
        out['restore_first_row_differences']={k:[rows_a[K][k],first[k]] for k in spec['read_channels'] if num(first[k])!=num(rows_a[K][k])}
        rows_b.append(first);await drive(B,txs,K,K+M,rows_b,spec)
        out['B_transactions']={t:{'epoch':x['epoch'],'status':x['status']} for t,x in B.transactions.items()}
    finally:await B.close()
    out['A_transactions_after_K']={t:{'epoch':x['epoch'],'status':x['status']} for t,x in A.transactions.items() if int(t.rsplit('-',1)[1])>=K}
    w=compare(rows_a[K:],rows_b,[k for k in spec['read_channels'] if k!='time'])
    out['worst_relative']=dict(list(w.items())[:25]);out['channels_differing']=sum(v[0]>0 for v in w.values())
    out['time_equal']=all(float(x['time'])==float(y['time']) for x,y in zip(rows_a[K:],rows_b))
    for name,rows in (('A',rows_a),('B',rows_b)):
        with (a.output/f'rows_{name}.csv').open('w',newline='') as f:
            wr=csv.DictWriter(f,fieldnames=spec['read_channels']);wr.writeheader();wr.writerows(rows)
    (a.output/'probe.json').write_text(json.dumps(out,indent=1,default=str)+'\n')
    print(json.dumps({k:out[k] for k in ('A_equals_recording','restore_open','channels_differing','time_equal')},indent=1,default=str))
    print(json.dumps(dict(list(out['worst_relative'].items())[:10]),indent=1))


if __name__=='__main__':asyncio.run(main())

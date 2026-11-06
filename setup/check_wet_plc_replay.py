"""Open-loop differential replay of the wet-line IEC PLC (plan P, gate P1); run inside the CPS WSL distro.

A recorded run's public instrument rows are served tick by tick to (a) the Python reference controller (PythonTwin)
and (b) the IEC program in the official OpenPLC runtime over Modbus/TCP, both on the same 2^-40 fixed-point values.
The complete command image and the integer controller status must agree on every tick, and the controller records
rebuilt from the PLC's outputs must equal the twin's. The twin glue is first checked against the run's recorded
transactions on the unquantized rows. A final transaction skips ten ticks and must latch the PLC's safe state.
No plant is simulated: the plant's answers are the recorded ones.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import time

from sim.materialflow import wet_plc
from sim.materialflow.wet_plc import PythonTwin, RecordBuilder, WetPLCClient, WetPLCRuntime

ROOT=Path(__file__).resolve().parents[1]
REPORTED_KG_TOLERANCE=1e-9


def load_public(case,names,limit=None):
    with (case/'line_res.csv').open(newline='') as f:
        reader=csv.reader(f);header=next(reader);index=[header.index(n) for n in names];rows=[]
        for k,r in enumerate(reader):
            if limit is not None and k>limit:break
            rows.append({n:float(r[j]) for n,j in zip(names,index)})
    return rows


def same_records(plc,twin):
    """Mismatches between the PLC-rebuilt records and the twin's (text, for the report)."""
    out=[]
    key=lambda r:(r['line'],r['lane'],r['package'],r['start_s'],r['done_s'],r['rejected'])
    for kind in ('packages','purges'):
        a,b=plc[kind],twin[kind]
        if [key(r) for r in a]!=[key(r) for r in b] and sorted(map(key,a))!=sorted(map(key,b)):out.append(f'{kind}: records differ')
        else:
            pa={key(r):r['reported_kg'] for r in a}
            out+=[f'{kind} {k}: reported {pa[k]!r} vs {r["reported_kg"]!r}' for r in b for k in [key(r)] if abs(pa[k]-r['reported_kg'])>REPORTED_KG_TOLERANCE]
    # Revision v2 (after P1 v1): compared per line, in order within each line. The twin's log is concatenated line by
    # line while the PLC's is rebuilt tick by tick, so on two lines their interleaving differs by construction.
    by_line=lambda log,f:sorted(((e['line'],k,f(e)) for k,e in enumerate(log) if f(e)),key=lambda x:(x[0],x[1]))
    tr=lambda log:[x[2] for x in by_line(log,lambda e:'to' in e and (e['time_s'],e['line'],e['step'],e['to']))]
    if tr(plc['controller_log'])!=tr(twin['controller_log']):out.append('controller transitions differ')
    ch=lambda log:[x[2] for x in by_line(log,lambda e:e.get('event')=='charge_plan' and (e['time_s'],e['line'],e['step']))]
    if ch(plc['controller_log'])!=ch(twin['controller_log']):out.append('charge plans differ')
    else:
        sh=lambda log:[x[2][0] for x in by_line(log,lambda e:e.get('event')=='charge_plan' and (e['planned_batch_share'],))]
        out+=[f'planned share {x!r} vs {y!r}' for x,y in zip(sh(plc['controller_log']),sh(twin['controller_log'])) if abs(x-y)>1e-9]
    return out


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--build',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--ticks',type=int,help='development: replay only the first N ticks')
    a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh output under outputs/ required')
    out.mkdir(parents=True);started=time.monotonic()
    plan=json.loads((a.case/'plan.json').read_text());result=json.loads((a.case/'result.json').read_text())
    names=sorted(set(PythonTwin(plan).public))
    rows=load_public(a.case,names,a.ticks);last=len(rows)-1
    recorded=[(round(t['prepared_at_s']*10),t['payload']) for t in sorted(result['transactions'].values(),key=lambda t:t['epoch'])]
    if a.ticks is not None:recorded=[r for r in recorded if r[0]<=last]

    # 1. The twin glue reproduces the recorded run on the recorded (unquantized) rows.
    raw=PythonTwin(plan)
    for tick in range(1,last+1):raw.step(tick,rows[tick])
    raw_identical=raw.staged==recorded

    # 2. Lockstep: quantized twin and the IEC program.
    twin=PythonTwin(plan);runtime=WetPLCRuntime(a.build,out/'runtime');receipt=runtime.start();client=None
    cfg=wet_plc.config(plan);builder=RecordBuilder(plan);mismatches=[];n_mismatch=0;protocol=[];latency=[];chain=hashlib.sha256()
    trace=(out/'plc_trace.jsonl').open('w',buffering=1<<20)
    try:
        client=WetPLCClient()
        for tick in range(1,last+1):
            row=rows[tick];rq={k:wet_plc.dequantize(wet_plc.quantize(v)) for k,v in row.items()}
            done=twin.step(tick,rq);tcmd,tstat=twin.image(done)
            t0=time.perf_counter();qw,ql,regs=client.exchange(tick,cfg,row);latency.append(time.perf_counter()-t0)
            cmd,status,numbers=wet_plc.decode(qw,ql,plan['n_lines'])
            builder.update(tick*.1,status,numbers,rq)
            if status['configured']!=1 or status['safe_latched'] or status['fault'] or status['config_echo']!=[cfg['lines'],cfg['purge']]+cfg['steps']:
                protocol.append({'tick':tick,'status':{k:status[k] for k in ('configured','safe_latched','fault','config_echo')}})
            plc_view={'all_done':status['all_done'],'lines':status['lines'],'heads':status['heads']}
            if cmd!=tcmd or json.loads(json.dumps(plc_view))!=json.loads(json.dumps(tstat)):
                n_mismatch+=1
                if len(mismatches)<50:mismatches.append({'tick':tick,'plc_cmd':{k:v for k,v in cmd.items() if tcmd.get(k)!=v},
                    'twin_cmd':{k:v for k,v in tcmd.items() if cmd.get(k)!=v},'plc_status':plc_view,'twin_status':tstat})
            line=json.dumps({'tick':tick,'seq':client.sequence,'qw':qw,'ql':ql,'in':regs[1:]},separators=(',',':'))
            chain.update(line.encode());trace.write(line+'\n')
        # 3. Clock discontinuity: skipping ten ticks must latch the safe state with all commands closed.
        gap=last+11;qw,ql,_=client.exchange(gap,cfg,rows[last]);cmd,status,_=wet_plc.decode(qw,ql,plan['n_lines'])
        safe_ok=status['safe_latched']==1 and status['fault']==1 and all(v==0 for v in cmd.values())
        safe={'tick':gap,'safe_latched':status['safe_latched'],'fault':status['fault'],'commands_closed':all(v==0 for v in cmd.values()),'passed':safe_ok}
    finally:
        trace.close()
        if client:client.close()
        exit_code=runtime.stop()
    plc_records={'controller_log':builder.controller_log,'packages':builder.packages,'purges':builder.purges}
    record_mismatches=same_records(plc_records,twin.records())
    quantized_identical=twin.staged==recorded
    passed=raw_identical and n_mismatch==0 and not record_mismatches and not protocol and safe_ok
    report={'p1_replay_passed':passed,'case':str(a.case),'ticks':last,'development_limit':a.ticks,
        'twin_raw_reproduces_recorded':raw_identical,'recorded_transactions':len(recorded),
        'image_mismatch_ticks':n_mismatch,'first_mismatches':mismatches,'record_mismatches':record_mismatches,'protocol_violations':protocol,
        'safe_latch_test':safe,'plc_packages':len(builder.packages),'plc_purges':len(builder.purges),
        'plc_transitions':sum('to' in e for e in builder.controller_log),
        'report_only':{'quantized_twin_reproduces_recorded':quantized_identical,'quantized_twin_transactions':len(twin.staged),
            'exchange_latency_ms':{'median':1e3*statistics.median(latency),'p99':1e3*sorted(latency)[int(.99*len(latency))],'max':1e3*max(latency)},
            'polls_per_exchange':client.polls/max(len(latency),1),'wall_s':time.monotonic()-started,'runtime_exit':exit_code},
        'trace_sha256_chain':chain.hexdigest(),'build_receipt':receipt,
        'sources_sha256':{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in
            ['setup/check_wet_plc_replay.py','sim/materialflow/wet_plc.py','sim/materialflow/recipe_plc.py','sim/materialflow/fill_sequencer.py',
             'setup/run_native_recipe.py','plc/wet_line/WetLineControl.st','plc/wet_line/modbus_io.c']},
        'plc_records':plc_records,
        'scope':'Open-loop differential replay of recorded public rows; no plant simulation; not closed-loop control'}
    (out/'replay_report.json').write_text(json.dumps(report,indent=2,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('first_mismatches','plc_records','build_receipt')},indent=2,default=str))
    raise SystemExit(0 if passed else 1)


if __name__=='__main__':main()

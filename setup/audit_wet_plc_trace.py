"""Independent PLC trace audit of a closed-loop IEC PLC run (plan P, gate P2 part B); runs anywhere with the CSV.

Reads the run's recorded public rows, the PLC exchange trace and the native transactions, and checks that
- every simulated tick has exactly one acknowledged exchange (sequence, acknowledgement, clock echo, configuration echo,
  no fault or safe latch) and the trace hash chain matches the runner's;
- the committed input image is exactly the 2^-40 encoding of that tick's recorded public instruments;
- every change of the PLC's command image is one native transaction at that tick with the same payload, and no
  transaction exists without one;
- the Python reference controller on the same quantized rows yields the PLC's command and status image on every tick.
The filling gate itself is read by the unchanged setup/audit_native_line_filling.py.
"""
import argparse
import hashlib
import json
from pathlib import Path

from setup.check_wet_plc_replay import load_public
from sim.materialflow import wet_plc
from sim.materialflow.wet_plc import PythonTwin


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((a.case/'plan.json').read_text());result=json.loads((a.case/'result.json').read_text());n=plan['n_lines']
    twin=PythonTwin(plan);names=sorted(set(twin.public));rows=load_public(a.case,names);cfg=wet_plc.config(plan)
    chain=hashlib.sha256();issues={'protocol':[],'input_image':[],'commands':[],'twin':[]};n_twin=0;changes=[];payload=None;last_tick=0
    with (a.case/'plc_trace.jsonl').open() as f:
        for k,text in enumerate(f,1):
            text=text.rstrip('\n');chain.update(text.encode());e=json.loads(text);tick=e['tick'];last_tick=tick
            cmd,status,_=wet_plc.decode(e['qw'],e['ql'],n)
            if tick!=k or e['seq']!=(k-1)%65535+1 or e['qw'][0]!=e['seq'] or e['ql'][0]!=tick or status['configured']!=1 or status['safe_latched'] \
                    or status['fault'] or status['config_echo']!=[cfg['lines'],cfg['purge']]+cfg['steps']:
                issues['protocol'].append(tick)
            if e['in']!=wet_plc.input_image(e['seq'],tick,cfg,rows[tick])[1:]:issues['input_image'].append(tick)
            nxt={k2:v/1000 for k2,v in cmd.items()}
            if payload is None:payload={k2:0. for k2 in nxt}  # the runner starts from an all-closed payload
            if nxt!=payload:changes.append((tick,nxt));payload=nxt
            rq={k2:wet_plc.dequantize(wet_plc.quantize(v)) for k2,v in rows[tick].items()}
            done=twin.step(tick,rq);tcmd,tstat=twin.image(done)
            view={'all_done':status['all_done'],'lines':status['lines'],'heads':status['heads']}
            if cmd!=tcmd or json.loads(json.dumps(view))!=json.loads(json.dumps(tstat)):
                n_twin+=1
                if len(issues['twin'])<20:issues['twin'].append({'tick':tick,'plc':cmd,'twin':tcmd})
    tx=[(round(t['prepared_at_s']*10),t['payload']) for t in sorted(result['transactions'].values(),key=lambda t:t['epoch'])]
    if tx!=changes:
        first=next((i for i,(x,y) in enumerate(zip(tx,changes)) if x!=y),min(len(tx),len(changes)))
        issues['commands'].append({'transactions':len(tx),'plc_changes':len(changes),'first_difference_index':first})
    complete=last_tick==len(rows)-1 and result.get('plc',{}).get('exchanges')==last_tick
    chain_ok=chain.hexdigest()==result.get('plc_trace_sha256_chain')
    passed=complete and chain_ok and not issues['protocol'] and not issues['input_image'] and not issues['commands'] and n_twin==0
    report={'trace_gate_passed':passed,'case':str(a.case),'ticks':last_tick,'rows':len(rows),'complete':complete,'chain_matches':chain_ok,
        'protocol_violation_ticks':len(issues['protocol']),'input_image_mismatch_ticks':len(issues['input_image']),
        'transactions':len(tx),'plc_command_changes':len(changes),'command_correspondence':not issues['commands'],
        'twin_mismatch_ticks':n_twin,'issues':{k:v[:20] for k,v in issues.items()},
        'report_only':{'plc':result.get('plc'),'twin_transactions_on_closed_loop_rows':len(twin.staged)},
        'inputs_sha256':{x:hashlib.sha256((a.case/x).read_bytes()).hexdigest() for x in ('plan.json','result.json','plc_trace.jsonl')},
        'scope':'PLC exchange trace, input image, command/transaction correspondence and reference-controller consistency'}
    (out/'trace_readback.json').write_text(json.dumps(report,indent=2,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='issues'},indent=2,default=str))
    raise SystemExit(0 if passed else 1)


if __name__=='__main__':main()

"""Independent full-source M/T/E, actual receipts and event-phase readback."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from sim.materialflow.source_channels import FIELDS,NODES

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path,prefix=''):
    with path.open(newline='') as stream:
        return [{(k.removeprefix(prefix) if prefix else k):float(v) for k,v in r.items()
            if k=='time' or not prefix or k.startswith(prefix)} for r in csv.DictReader(stream)]


def grid(values,last=True):
    result={}
    for row in values:
        tick=round(row['time']*10)
        if abs(row['time']-tick/10)<1e-8 and (last or tick not in result):result[tick]=row
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True);p.add_argument('--original-reference',type=Path)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output
    out.mkdir(parents=True,exist_ok=False);reader=Path(__file__).read_bytes();(out/'executed_reader.py').write_bytes(reader)
    limits_path=ROOT/'configs/design/wet_startup_cuts_v24.json';plan=json.loads(limits_path.read_text())
    (out/'frozen_limits.json').write_bytes(limits_path.read_bytes())
    result=json.loads((a.case/'result.json').read_text());live_path=a.case/'source_res.csv';native_path=a.case/'owner/native_res.csv'
    rm=json.loads((a.reference/'manifest.json').read_text());reference_path=a.reference/rm['artifact']
    inputs=[live_path,native_path,reference_path,a.case/'result.json',a.case/'owner/io_events.jsonl',a.case/'owner/native_frames.jsonl']
    hashes={str(path):sha(path) for path in inputs}
    live=rows(live_path);native=rows(native_path);reference=rows(reference_path,'plant.')
    index=grid(native);first=grid(native,last=False);ref=grid(reference);required=set(range(201))
    raw=[json.loads(line) for line in (a.case/'owner/native_frames.jsonl').read_text().splitlines()]
    events=[json.loads(line) for line in (a.case/'owner/io_events.jsonl').read_text().splitlines()]
    delivered={round(row['target_s']*10):row for row in raw}
    checks={'producer_completed':result['producer_completed'] and result['native_process_exit_code']==0,
        'reference_completed_and_hash':rm['passed'] and sha(reference_path)==rm['artifact_sha256'],
        'all_201_observations':len(live)==201 and required<=index.keys() and required<=ref.keys() and
            all(abs(row['time']-tick*.1)<1e-8 for tick,row in enumerate(live)),
        'raw_monotonic_no_overshoot':all(r['time']<=r['target_s']+1e-8 for r in raw) and
            all(b['time']>=a['time'] for a,b in zip(raw,raw[1:])),
        'raw_sequences':len(raw)==result['native_requests'] and [r['sequence'] for r in raw]==list(range(1,len(raw)+1)),
        'raw_to_live_exact':all(tick in delivered and all(row[k]==delivered[tick][k] for k in row) for tick,row in enumerate(live) if tick>0),
        'exact_runtime_copies':False}
    started=next(e for e in events if e['event']=='process_started')
    build=Path(json.loads((a.case/'plan.json').read_text())['build']);bm=json.loads((build/'manifest.json').read_text())
    checks['exact_runtime_copies']=started['template_sha256']==bm['artifact_sha256'] and all(
        sha(a.case/'owner/runtime'/m['path'])==m['sha256'] for m in bm['runtime_members'])
    bridge=next(e['manifest'] for e in events if e['event']=='input_bridge_selected')
    checks['exact_bridge_copy']=sha(a.case/'owner/runtime'/bridge['artifact'])==bridge['artifact_sha256']
    checks['live_is_pre_input_published_phase']=all(all(math.isclose(row[k],first[tick][k],rel_tol=1e-12,abs_tol=1e-12)
        for k in row) for tick,row in enumerate(live))
    checks['exact_three_consumed_inputs']=len(result['transactions'])==3 and all(t['status']=='consumed' and t['payload_matches'] and
        abs(t['receipt']['consumed_at_s']-tick*.1)<1e-8 and abs(t['first_receipt_observation_s']-(tick+1)*.1)<1e-8
        for tick,t in zip([10,20,100],result['transactions'].values()))
    checks['model_no_rejected_normal_commits']=all(row['rejectedCommits']==0 for row in live)
    fields={'mass_kg':[n+'.mass' for n in NODES]+[f'feed[{i}].transferredMass' for i in [1,2]],
        'tracer_kg':[n+'.tracerMass' for n in NODES]+[f'feed[{i}].transferredTracer' for i in [1,2]],
        'energy_J':[n+'.energy' for n in NODES]+['source.pump.work']+[n+'.mechanicalExchange' for n in NODES if n!='source.pump']+
            [f'feed[{i}].transferredEnthalpy' for i in [1,2]],
        'pressure_Pa':['source.pressure','source.pump.pressure'],
        'flow_kg_s':['source.bypass.massFlow','feed[1].massFlow','feed[2].massFlow']}
    references={'same_latch_reference':ref}
    if a.original_reference:
        om=json.loads((a.original_reference/'manifest.json').read_text());path=a.original_reference/om['artifact']
        checks['original_reference_complete_and_hash']=om['passed'] and sha(path)==om['artifact_sha256']
        hashes[str(path)]=sha(path);references['original_timed_reference']=grid(rows(path))
    comparisons={}
    for label,other in references.items():
        complete=required<=other.keys() and required<=index.keys();checks[label+'_grid']=complete
        maxima={metric:max(abs(index[t][n]-other[t][n]) for t in required for n in names) for metric,names in fields.items()} if complete else None
        comparisons[label]=maxima
        checks[label+'_original_limits']=maxima is not None and all(math.isfinite(v) and v<=plan['pt_reference_limits'][k] for k,v in maxima.items())
        checks[label+'_actual_commands']=complete and all(index[t][n]==other[t][n] for t in required for n in ['source.pumpCommand','feed[1].command','feed[2].command'])
    maximum=[0.,0.,0.];initial=None
    for row in native:
        total=[sum(row[n+'.'+f] for n in NODES) for f in ['mass','tracerMass','energy']]
        work=row['source.pump.work']+sum(row[n+'.mechanicalExchange'] for n in NODES if n!='source.pump')
        if initial is None:initial=total+[work]
        maximum=[max(old,abs(delta)) for old,delta in zip(maximum,[total[0]-initial[0],total[1]-initial[1],total[2]-initial[2]-work+initial[3]])]
    checks['primary_conservation']=all(v<=plan[k] for v,k in zip(maximum,['mass_residual_limit_kg','tracer_residual_limit_kg','energy_residual_limit_J']))
    checks['finite_positive_physical_stocks']=all(math.isfinite(row[n+'.mass']) and row[n+'.mass']>0 and
        math.isfinite(row[n+'.energy']) and row[n+'.tracerMass']>=-plan['tracer_residual_limit_kg'] for row in native for n in NODES)
    checks['inputs_unchanged']=all(sha(Path(p))==h for p,h in hashes.items()) and Path(__file__).read_bytes()==reader
    report={'source_input_admission_passed':all(checks.values()),'checks':checks,'maximum_primary_M_T_E_residuals':maximum,
        'reference_maximum_differences':comparisons,'reference_limits':plan['pt_reference_limits'],
        'receiver_mass_gains_kg':[index[200][f'receiver[{i}].mass']-index[0][f'receiver[{i}].mass'] for i in [1,2]],
        'receiver_tracer_gains_kg':[index[200][f'receiver[{i}].tracerMass']-index[0][f'receiver[{i}].tracerMass'] for i in [1,2]],
        'input_sha256':hashes,'reader_sha256':hashlib.sha256(reader).hexdigest(),
        'scope':'20s source typed input/event application only; real published pre-input phase retained; no factory admission',
        'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['source_input_admission_passed'] else 1)


if __name__=='__main__':main()

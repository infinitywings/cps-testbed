"""Independent cold-line/read-binding audit; partial runs never pass full admission."""
import argparse
import csv
import hashlib
import json
import math
import io
from pathlib import Path

from sim.materialflow.line_channels import source_line_spec


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    raw=path.read_bytes();end=raw.rfind(b'\n')+1
    with io.StringIO(raw[:end].decode('utf-8')) as stream:
        return [{k:((v=='True') if v in ('True','False') else float(v)) for k,v in row.items()} for row in csv.DictReader(stream)]


def indexed(rows,last=True):
    result={}
    for row in rows:
        tick=round(row['time']*10)
        if abs(row['time']-tick/10)<1e-8 and (last or tick not in result):result[tick]=row
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path)
    p.add_argument('--lines',type=int,choices=[1,2],default=1)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    reader=Path(__file__).read_bytes();(out/'executed_reader.py').write_bytes(reader)
    paths=[a.case/'result.json',a.case/'owner/native_res.csv',a.case/'owner/io_events.jsonl']
    result=json.loads(paths[0].read_text());native=load(paths[1]);first=indexed(native,last=False);last=indexed(native)
    spec,hardware=source_line_spec(a.lines);lines=range(1,a.lines+1);fields=spec['read_channels'];diagnostic=result.get('diagnostic_completed') is True
    if diagnostic:live=[result['snapshot']]
    else:paths.append(a.case/'line_res.csv');live=load(paths[-1])
    hashes={str(path):sha(path) for path in paths}
    transport={'finite':all(math.isfinite(row[k]) for row in live for k in fields),
        'public_native_same_phase':all(round(row['time']*10) in first and all(
            math.isclose(row[k],first[round(row['time']*10)][k],rel_tol=1e-12,abs_tol=1e-12) for k in fields) for row in live),
        'no_timestamp_relabel':all(abs(row['time']-i*.1)<1e-8 for i,row in enumerate(live))}
    mismatches=[]
    for row in live:
        tick=round(row['time']*10)
        if tick not in first:mismatches.append({'time_s':row['time'],'reason':'No complete native CSV row at this time'});continue
        for name in fields:
            if not math.isclose(row[name],first[tick][name],rel_tol=1e-12,abs_tol=1e-12):
                mismatches.append({'time_s':row['time'],'field':name,'public':row[name],'native':first[tick][name]})
    maximum=[0.,0.,0.];initial=None
    for row in live:
        total=[sum(row[n+'.'+f] for n in hardware['nodes']) for f in ['mass','tracerMass','energy']]
        work=sum(row[n+'.work'] for n in hardware['pumps'])+sum(row[n+'.mechanicalExchange'] for n in hardware['nodes'] if n not in hardware['pumps'])
        if initial is None:initial=total+[work]
        maximum=[max(old,abs(x)) for old,x in zip(maximum,[total[0]-initial[0],total[1]-initial[1],total[2]-initial[2]-work+initial[3]])]
    primary=(all(x<=limit for x,limit in zip(maximum,[1e-5,1e-10,5])) if len(live)>1 else None)
    comparisons=None;reference_ok=False
    if a.reference:
        manifest=json.loads((a.reference/'manifest.json').read_text())
        if manifest.get('passed'):
            path=a.reference/manifest['artifact'];hashes[str(path)]=sha(path)
            ref=indexed([{(k.removeprefix('plant.') if k!='time' else k):v for k,v in r.items() if k=='time' or k.startswith('plant.')} for r in load(path)])
            metrics={'mass_kg':[n+'.mass' for n in hardware['nodes']],
                'tracer_kg':[n+'.tracerMass' for n in hardware['nodes']],
                'energy_J':[n+'.energy' for n in hardware['nodes']]+[n+'.work' for n in hardware['pumps']]+
                    [n+'.mechanicalExchange' for n in hardware['nodes'] if n not in hardware['pumps']],
                'pressure_Pa':['water.pressure','stock.pressure'],
                'flow_kg_s':[f'line[{i}].{n}.massFlow' for i in lines for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']]}
            for key,field in [('mass_kg','transferredMass'),('tracer_kg','transferredTracer'),('energy_J','transferredEnthalpy')]:
                metrics[key]+=[f'line[{i}].{n}.{field}' for i in lines for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']]
            common=set(range(201))&ref.keys()&last.keys()
            comparisons={key:max(abs(last[t][name]-ref[t][name]) for t in common for name in names) for key,names in metrics.items()} if common else None
            limits={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4}
            reference_ok=len(common)==201 and all(comparisons[k]<=v for k,v in limits.items()) and sha(path)==manifest['artifact_sha256']
    full=(result.get('producer_completed') is True and result.get('native_process_exit_code')==0 and len(live)==201 and
        abs(live[-1]['time']-20)<1e-8)
    receipts=result.get('transactions',{})
    receipt_ok=len(receipts)==3 and all(t['status']=='consumed' and t['payload_matches'] and
        abs(t['receipt']['consumed_at_s']-tick*.1)<1e-8 and abs(t['first_receipt_observation_s']-(tick+1)*.1)<1e-8
        for tick,t in zip([10,20,100],receipts.values()))
    gains={}
    if live:
        # Single-line keys stay unprefixed; dual-line keys carry the line index.
        gains={('' if a.lines==1 else f'line{i}_')+f'{feed}_{field}':live[-1][f'line[{i}].{feed}.{field}']-live[0][f'line[{i}].{feed}.{field}']
            for i in lines for feed in ['waterFeed','stockFeed'] for field in ['transferredMass','transferredTracer']}
    movement_ok=bool(gains) and all(gains[k+'waterFeed_transferredMass']>1e-4 and gains[k+'stockFeed_transferredMass']>1e-4 and
        gains[k+'stockFeed_transferredTracer']>1e-9 for k in (['']if a.lines==1 else [f'line{i}_' for i in lines]))
    unchanged=all(sha(Path(k))==v for k,v in hashes.items())
    report={'readback_checks_passed':all(transport.values()),'readback_checks':transport,'observed_rows':len(live),
        'public_native_mismatches':mismatches,'native_csv_complete_rows':len(native),
        'native_csv_incomplete_tail_bytes':len(paths[1].read_bytes())-(paths[1].read_bytes().rfind(b'\n')+1),
        'observed_end_s':live[-1]['time'] if live else None,'primary_prefix_balances_passed':primary,
        'maximum_prefix_M_T_E_residuals':maximum,'source_line_input_gate_passed':bool(full and reference_ok and primary and
            all(transport.values()) and receipt_ok and movement_ok and unchanged),
        'actual_three_input_receipts_passed':receipt_ok,'measurable_water_stock_movement_passed':movement_ok,'feed_gains':gains,
        'full_physical_endpoints':result.get('physical_endpoints') if full else None,'reference_maxima':comparisons,
        'scope':'Read-binding and cold source/line prefix only unless complete201time/reference gates pass; not recipe/thermal/convergence/factory admission',
        'whole_testbed_qualified':False,'input_sha256':hashes,'inputs_unchanged':unchanged}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['readback_checks_passed'] and primary else 1)


if __name__=='__main__':main()

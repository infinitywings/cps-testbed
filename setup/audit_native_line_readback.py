"""Independent cold-line/read-binding audit; partial runs never pass full admission."""
import argparse
import csv
import hashlib
import json
import math
import io
from pathlib import Path

from sim.materialflow.line_channels import SCHEDULES,schedule_updates,source_line_spec,transfer_channels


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


def hfix_latches(live,lines):
    """Plan H-fix protections (CPSWetHFix; reader revision RQ-HFIX, 30 November 2026), reconstructed from recorded levels.

    CommandedLine's two latches are edge-triggered: `when set then latch=true; elsewhen release then latch=false;`, start
    false, and (as in Modelica) a condition already true at t = 0 does not fire.
    - mixLow: set when the combined mix level (mean of mix1 and mix2) falls below 0.015 m, release above 0.040 m;
    - inletHigh: set when either mix level exceeds 0.85 m, release when both are below 0.80 m.
    Returns {'line[i].mixLow': [bool per row], 'line[i].inletHigh': [...]}.
    """
    out={}
    for i in lines:
        q=f'line[{i}].'
        combined=lambda r,q=q:(r[q+'mix1.level']+r[q+'mix2.level'])/2
        rules={'mixLow':(lambda r:combined(r)<.015,lambda r:combined(r)>.04),
            'inletHigh':(lambda r,q=q:r[q+'mix1.level']>.85 or r[q+'mix2.level']>.85,lambda r,q=q:r[q+'mix1.level']<.80 and r[q+'mix2.level']<.80)}
        for name,(set_,release) in rules.items():
            state=False;ps,pr=set_(live[0]),release(live[0]);seq=[state]
            for r in live[1:]:
                s,rl=set_(r),release(r)
                if s and not ps:state=True
                elif rl and not pr:state=False
                ps,pr=s,rl;seq.append(state)
            out[q+name]=seq
    return out


def transfer_checks(live,spec,lines,hfix=False):
    """Movement through recirculation and the three transfers, and row-wise consistency of the local protection switches.

    hfix (reader revision RQ-HFIX, only for SLT-HFIX plans): inletHigh is the latched switch, it also cuts recirculation,
    and the mix -> reactor cut reads the combined mix-level latch instead of mix2 < 0.015 m. Without it the rules are
    exactly the earlier ones."""
    gains={};violations=[];trips={}
    latch=hfix_latches(live,lines) if hfix else None
    for i in lines:
        prefix=f'line[{i}].';flow=prefix+'recirculation.dischargeCheck.m_flow'
        gains[prefix+'recirculation_integrated_kg']=sum((a[flow]+b[flow])/2*(b['time']-a['time']) for a,b in zip(live,live[1:]))
        for n in ['toReactor','toBuffer','toReceiver']:
            for f in ['transferredMass','transferredTracer']:gains[prefix+n+'.'+f]=live[-1][prefix+n+'.'+f]-live[0][prefix+n+'.'+f]
        command=[spec['receipt'][f'line{i}_{n}'] for n in ['water_inlet','stock_inlet','recirculate','to_reactor','to_buffer','to_receiver']]
        for k,row in enumerate(live):
            level={n:row[prefix+n+'.level'] for n in ['mix1','mix2','reactor','buffer','receiver']}
            expected={'inletHigh':level['mix1']>.85 or level['mix2']>.85,'recirculationLow':level['mix1']<.015,'reactorHigh':level['reactor']>.85,
                'bufferHigh':level['buffer']>.68,'receiverHigh':level['receiver']>.85}
            if hfix:expected['inletHigh']=latch[prefix+'inletHigh'][k]
            switch={n:row[prefix+n] for n in [*expected,'temperatureHigh']}
            for n,v in switch.items():
                if v:trips[prefix+n]=trips.get(prefix+n,0)+1
            block=[switch['inletHigh'],switch['inletHigh'],switch['recirculationLow'],switch['reactorHigh'] or level['mix2']<.015,
                switch['bufferHigh'] or level['reactor']<.015 or switch['temperatureHigh'],switch['receiverHigh'] or level['buffer']<.015]
            if hfix:block[2]=switch['recirculationLow'] or switch['inletHigh'];block[3]=switch['reactorHigh'] or latch[prefix+'mixLow'][k]
            for n,v in expected.items():
                if switch[n]!=v:violations.append({'time_s':row['time'],'switch':prefix+n,'reported':switch[n],'from_level':v})
            for j in range(6):
                want=0. if block[j] else row[command[j]]
                if row[prefix+f'effective[{j+1}]']!=want:violations.append({'time_s':row['time'],'effective':j+1,'reported':row[prefix+f'effective[{j+1}]'],'expected':want})
    movement=all(gains[f'line[{i}].recirculation_integrated_kg']>.05 and all(gains[f'line[{i}].{n}.transferredMass']>.05 for n in ['toReactor','toBuffer','toReceiver'])
        and gains[f'line[{i}].toReactor.transferredTracer']>1e-10 for i in lines)
    return {'gains':gains,'movement_passed':movement,'protection_violations':violations[:50],'protection_violation_count':len(violations),
        'protection_logic_passed':not violations,'protection_trip_rows':trips,
        'final_levels_m':{k:live[-1][k] for k in live[-1] if k.endswith('.level')}}


FLOWS={'water_inlet':'waterFeed.massFlow','stock_inlet':'stockFeed.massFlow','recirculate':'recirculation.dischargeCheck.m_flow',
    'to_reactor':'toReactor.massFlow','to_buffer':'toBuffer.massFlow','to_receiver':'toReceiver.massFlow'}
# Local low-level cut-offs driven on purpose by the close-trip schedule: (effective index, command, vessel whose level < 0.015 m blocks).
TRIPS=((5,'to_buffer','reactor'),(6,'to_receiver','buffer'))
# Post-cut settling window. close-trip (A1) froze 1 s; dual-asym fixes 2 s before its run from the declared valve actuator
# (first order, tau 0.2 s): tau*ln(0.06 kg/s nominal / 1e-4 kg/s bound) = 1.28 s, plus margin; equal to the closure window.
TRIP_SETTLE_S={'close-trip':1.,'dual-asym':2.}


def close_trip_checks(live,spec,updates,lines,settle=1.):
    """Commanded closures stop their flow, and each driven low-level trip cuts a still-commanded transfer, latches and stops it."""
    closures={};trips={}
    for i in lines:
        prefix=f'line[{i}].'
        for tick,payload in sorted(updates.items()):
            for name,value in payload.items():
                if value==0 and name.startswith(f'line{i}_'):
                    command=name.split('_',1)[1];after=[abs(r[prefix+FLOWS[command]]) for r in live if r['time']>=tick*.1+2-1e-9]
                    closures[prefix+command]={'closed_at_s':tick*.1,'max_abs_flow_after_2s':max(after) if after else None,
                        'passed':bool(after) and max(after)<=1e-4}
        for j,command,vessel in TRIPS:
            applied=spec['receipt'][f'line{i}_{command}']
            cut=[r for r in live if r[applied]==1. and r[prefix+f'effective[{j}]']==0.]
            if not cut:trips[prefix+command]={'tripped':False,'passed':False};continue
            start=cut[0]['time'];rest=[r for r in live if r['time']>=start-1e-9];settled=[abs(r[prefix+FLOWS[command]]) for r in rest if r['time']>=start+settle-1e-9]
            latched=all(r[prefix+vessel+'.level']<.015 and r[prefix+f'effective[{j}]']==0. for r in rest)
            trips[prefix+command]={'tripped':True,'first_cut_s':start,'level_at_cut_m':cut[0][prefix+vessel+'.level'],'latched_to_horizon':latched,
                f'max_abs_flow_after_{settle:g}s':max(settled) if settled else None,'passed':latched and bool(settled) and max(settled)<=1e-4}
    return {'closures':closures,'trips':trips,'closures_passed':all(c['passed'] for c in closures.values()),
        'trips_passed':len(trips)==len(TRIPS)*len(lines) and all(t['passed'] for t in trips.values())}


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path)
    p.add_argument('--lines',type=int,choices=[1,2],default=1);p.add_argument('--schedule',choices=list(SCHEDULES),default='source-line')
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    reader=Path(__file__).read_bytes();(out/'executed_reader.py').write_bytes(reader)
    paths=[a.case/'result.json',a.case/'owner/native_res.csv',a.case/'owner/io_events.jsonl']
    result=json.loads(paths[0].read_text());native=load(paths[1]);first=indexed(native,last=False);last=indexed(native)
    spec,hardware=source_line_spec(a.lines);lines=range(1,a.lines+1);transfer=a.schedule!='source-line'
    if transfer:spec['read_channels']+=transfer_channels(a.lines)
    horizon,updates=schedule_updates(a.schedule,a.lines);ticks=round(horizon*10)
    fields=spec['read_channels'];diagnostic=result.get('diagnostic_completed') is True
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
                'flow_kg_s':[f'line[{i}].{n}.massFlow' for i in lines for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']]+
                    ([f'line[{i}].recirculation.dischargeCheck.m_flow' for i in lines] if transfer else [])}
            for key,field in [('mass_kg','transferredMass'),('tracer_kg','transferredTracer'),('energy_J','transferredEnthalpy')]:
                metrics[key]+=[f'line[{i}].{n}.{field}' for i in lines for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']]
            common=set(range(ticks+1))&ref.keys()&last.keys()
            comparisons={key:max(abs(last[t][name]-ref[t][name]) for t in common for name in names) for key,names in metrics.items()} if common else None
            limits={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4}
            if transfer:
                # Live rows at a schedule tick are read before staging, so command vectors are compared off those ticks.
                applied=[spec['receipt'][k] for k in spec['receipt'] if k not in ('epoch','time','reject_count')]
                comparisons['applied_max_abs']=max(abs(last[t][n]-ref[t][n]) for t in common-set(updates) for n in applied) if common else None
                comparisons['level_m_report_only']=max(abs(last[t][n]-ref[t][n]) for t in common for n in transfer_channels(a.lines) if n.endswith('level'))
            reference_ok=len(common)==ticks+1 and (not transfer or comparisons['applied_max_abs']==0) and all(comparisons[k]<=v for k,v in limits.items()) and sha(path)==manifest['artifact_sha256']
    full=(result.get('producer_completed') is True and result.get('native_process_exit_code')==0 and len(live)==ticks+1 and
        abs(live[-1]['time']-horizon)<1e-8)
    receipts=result.get('transactions',{})
    receipt_ok=len(receipts)==len(updates) and all(t['status']=='consumed' and t['payload_matches'] and
        abs(t['receipt']['consumed_at_s']-tick*.1)<1e-8 and abs(t['first_receipt_observation_s']-(tick+1)*.1)<1e-8
        for tick,t in zip(sorted(updates),receipts.values()))
    gains={}
    if live:
        # Single-line keys stay unprefixed; dual-line keys carry the line index.
        gains={('' if a.lines==1 else f'line{i}_')+f'{feed}_{field}':live[-1][f'line[{i}].{feed}.{field}']-live[0][f'line[{i}].{feed}.{field}']
            for i in lines for feed in ['waterFeed','stockFeed'] for field in ['transferredMass','transferredTracer']}
    movement_ok=bool(gains) and all(gains[k+'waterFeed_transferredMass']>1e-4 and gains[k+'stockFeed_transferredMass']>1e-4 and
        gains[k+'stockFeed_transferredTracer']>1e-9 for k in (['']if a.lines==1 else [f'line{i}_' for i in lines]))
    transfer_report={}
    if transfer and live:
        transfer_report=transfer_checks(live,spec,lines)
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
    if a.schedule=='cold-transfer':
        report['cold_transfer']=transfer_report
        report['cold_transfer_gate_passed']=bool(report['source_line_input_gate_passed'] and transfer_report['movement_passed'] and
            transfer_report['protection_logic_passed'])
        report['scope']=('Cold active-transfer gate of the adopted single line (40 s, seven commands); not thermal, recipe, CIP, '
            'protection-trip or factory admission')
    if a.schedule in TRIP_SETTLE_S:
        trip_report=close_trip_checks(live,spec,updates,lines,TRIP_SETTLE_S[a.schedule]) if live else {'closures_passed':False,'trips_passed':False}
        report['cold_transfer']=transfer_report;report['close_trip']=trip_report
        report[a.schedule.replace('-','_')+'_gate_passed']=bool(report['source_line_input_gate_passed'] and transfer_report.get('movement_passed') and
            transfer_report.get('protection_logic_passed') and trip_report['closures_passed'] and trip_report['trips_passed'])
        report['scope']=('Cold closing and driven low-level trip gate of the adopted single line (80 s, twelve commands); not thermal, '
            'recipe, CIP, high-level trips or factory admission') if a.schedule=='close-trip' else (
            'Asymmetric dual-line gate on shared supplies (100 s, nineteen commands, four driven low-level trips); not thermal, '
            'recipe, CIP, high-level trips or factory admission')
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['readback_checks_passed'] and primary else 1)


if __name__=='__main__':main()

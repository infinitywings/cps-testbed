"""Independent audit of a plan H driven-trip run (high-level or thermal program) against the replay of its commands.

Carried from the SLM-2b driven-trip reader: complete run, transport with the BOOL-INIT rule, receipts, closed balances
over the plant plus dosing heads and utilities, the replay reference, row-wise protection logic and commanded closures.
New: the reactor temperature-high switch is checked row-wise against the reactor temperature, and every protection cut
of a commanded valve (any switch) is an instance that must
- leave |flow| <= 1e-4 kg/s from 2 s after the cut to its end (the A2/TR window from the tau = 0.2 s actuator);
- hold: it ends only when its command is withdrawn, at the run end, or after a declared release action began (an outlet
  of the vessel opened for a high switch, an inlet for a low switch, cooling for the thermal switch); otherwise it chatters;
- for a high-level switch, admit after the cut at most the mass of 0.01 m over the vessel's area (overfill bound).
The program must drive its switches while the valve flows (|flow| >= 1e-3 kg/s at the cut): 'high' each of the five
high-level switches (the inlet switch on both feeds), 'high-a'/'high-b' their split, 'thermal' the temperature-high cut
of reactor -> buffer.
Declared revisions after H1 v1 (v2 reader): the overfill bound is on the mass the cut valve admits, not the peak tank level
(the recirculation pump, which no switch stops, redistributes the mix pair after an inlet-high cut; the peak level is
report-only); the recirculation pump is not an isolating valve (a stopped pump passes gravity flow from mix1 to mix2), so
its stops are reported, not checked as closures.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from setup.audit_native_line_readback import hfix_latches,indexed,load,transfer_checks
from sim.materialflow.line_channels import thermal_line_spec

LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}
SETTLE_S=2.
FLOW_BOUND=1e-4
FLOWING_AT_CUT=1e-3
OVERFILL_M=.01
TEMPERATURE_HIGH_K=343.15
AREA={'mix':.03,'reactor':.03,'buffer':.03,'receiver':.05,'waste':.05}
RHO=997.047
HIGH_M={'mix':.85,'reactor':.85,'buffer':.68,'receiver':.85,'waste':.85}
LEVELS={'mix':('mix1','mix2'),'reactor':('reactor',),'buffer':('buffer',),'receiver':('receiver',),'waste':('waste',)}
OUTLETS={'mix':('to_reactor',),'reactor':('to_buffer','to_waste'),'buffer':('to_receiver',),'receiver':('fill_a','fill_b'),'waste':()}
INLETS={'mix':('water_inlet','stock_inlet'),'mix1':('water_inlet',),'reactor':('to_reactor',),'buffer':('to_buffer',),'receiver':('to_receiver',)}
# Command -> (effective channel, flow channel, possible causes in order: (switch, kind, vessel)).
CUTS={'water_inlet':('effective[1]','waterFeed.massFlow',(('inletHigh','high','mix'),)),
    'stock_inlet':('effective[2]','stockFeed.massFlow',(('inletHigh','high','mix'),)),
    'recirculate':('effective[3]','recirculation.dischargeCheck.m_flow',(('recirculationLow','low','mix1'),)),
    'to_reactor':('effective[4]','toReactor.massFlow',(('reactorHigh','high','reactor'),('mixLow','low','mix'))),
    'to_buffer':('effective[5]','toBuffer.massFlow',(('bufferHigh','high','buffer'),('temperatureHigh','thermal','reactor'),('reactorLow','low','reactor'))),
    'to_receiver':('effective[6]','toReceiver.massFlow',(('receiverHigh','high','receiver'),('bufferLow','low','buffer'))),
    'to_waste':('effectiveWaste','toWaste.massFlow',(('wasteHigh','high','waste'),('reactorLow','low','reactor'))),
    'fill_a':('effectiveFillA','fillA.massFlow',(('receiverLow','low','receiver'),)),
    'fill_b':('effectiveFillB','fillB.massFlow',(('receiverLow','low','receiver'),))}
UPSTREAM_HIGH=[('water_inlet','inletHigh'),('stock_inlet','inletHigh'),('to_reactor','reactorHigh'),('to_buffer','bufferHigh')]
REQUIRED={'high':UPSTREAM_HIGH+[('to_receiver','receiverHigh'),('to_waste','wasteHigh')],'high-a':UPSTREAM_HIGH+[('to_waste','wasteHigh')],
    'high-b':UPSTREAM_HIGH+[('to_receiver','receiverHigh')],'thermal':[('to_buffer','temperatureHigh')]}
NOT_ISOLATING=('recirculate',)
# Reader revision RQ-HFIX (30 November 2026), only for SLT-HFIX plans: inletHigh also cuts recirculation, the mix -> reactor
# low cut is the combined mix-level latch (hfix_latches), and the recirculation valve isolates, so its stops are closures.
HFIX_CUTS={**CUTS,'recirculate':('effective[3]','recirculation.dischargeCheck.m_flow',(('recirculationLow','low','mix1'),('inletHigh','high','mix')))}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def switch(r,name):
    """A cause's state on a row: the plant's own switch output where it has one, else the declared low-level rule."""
    q='line[1].'
    if name=='mixLow':return r[q+'hfixMixLow'] if q+'hfixMixLow' in r else r[q+'mix2.level']<.015
    if name=='reactorLow':return r[q+'reactor.level']<.015
    if name=='bufferLow':return r[q+'buffer.level']<.015
    return bool(r[q+name])


def instances(live,spec,cuts=CUTS):
    """Every maximal run of rows in which a valve is commanded open (applied > 0) while its effective command is 0."""
    q='line[1].';out=[]
    for command,(effective,flow,causes) in cuts.items():
        applied=spec['receipt'][f'line1_{command}'];k=0
        while k<len(live):
            if not (live[k][applied]>0 and live[k][q+effective]==0.):k+=1;continue
            start=k
            while k<len(live) and live[k][applied]>0 and live[k][q+effective]==0.:k+=1
            end=k if k<len(live) else None;cut=live[start]
            cause=next(((n,kind,v) for n,kind,v in causes if switch(cut,n)),(None,None,None))
            out.append({'command':command,'start':start,'end':end,'cause':cause})
    return out


def hysteresis_release(name,cut,opened):
    """Reader revision RQ-HFIX v2 (H-fix plans only): a latched switch released itself at its declared release level."""
    q='line[1].'
    if opened['time']-cut['time']<SETTLE_S:return False
    if name=='inletHigh':return not opened[q+'inletHigh'] and opened[q+'mix1.level']<.80 and opened[q+'mix2.level']<.80
    if name=='mixLow':return (opened[q+'mix1.level']+opened[q+'mix2.level'])/2>.04
    return False


def judge(inst,live,spec,cuts=CUTS,hfix=False):
    q='line[1].';command=inst['command'];effective,flow,_=cuts[command];name,kind,vessel=inst['cause']
    rows=live[inst['start']:inst['end']];cut=rows[0]
    before=live[inst['start']-1] if inst['start']>0 else cut
    settled=[abs(r[q+flow]) for r in rows if r['time']>=cut['time']+SETTLE_S-1e-9]
    applied=lambda r,c:r[spec['receipt'][f'line1_{c}']]
    if inst['end'] is None:ending='run_end'
    elif applied(live[inst['end']],command)==0:ending='withdrawn'
    elif hfix and hysteresis_release(name,cut,live[inst['end']]):ending='hysteresis_release'
    else:
        span=live[inst['start']:inst['end']+1]
        if kind=='high':release=any(applied(r,c)>0 for r in span for c in OUTLETS[vessel])
        elif kind=='low':release=any(applied(r,c)>0 for r in span for c in INLETS[vessel])
        elif kind=='thermal':release=any(applied(r,'cold_jacket')>0 and applied(r,'hot_jacket')==0 for r in span)
        else:release=False
        ending='released' if release else 'chatter'
    flow_ok=all(x<=FLOW_BOUND for x in settled)
    report={'command':command,'cause':name,'kind':kind,'cut_s':cut['time'],'end_s':live[inst['end']]['time'] if inst['end'] is not None else None,
        'ending':ending,'flow_before_cut_kg_s':before[q+flow],'flow_at_cut_kg_s':cut[q+flow],
        f'max_abs_flow_after_{SETTLE_S:g}s':max(settled) if settled else None,'flow_passed':flow_ok}
    passed=flow_ok and ending!='chatter' and kind is not None
    if kind=='high':
        peak=max(r[q+n+'.level'] for r in rows for n in LEVELS[vessel])
        span=live[inst['start']:inst['end']+1 if inst['end'] is not None else None]
        admitted=sum((abs(x[q+flow])+abs(y[q+flow]))/2*(y['time']-x['time']) for x,y in zip(span,span[1:]))
        report.update(level_at_cut_m=max(cut[q+n+'.level'] for n in LEVELS[vessel]),admitted_after_cut_kg=admitted,
            overfill_m=admitted/(RHO*AREA[vessel]),overfill_passed=admitted<=OVERFILL_M*RHO*AREA[vessel],max_level_m=peak,max_level_over_setpoint_m=peak-HIGH_M[vessel])
        passed=passed and report['overfill_passed']
    if kind=='thermal':report.update(reactor_temperature_at_cut_K=cut['reactorTemperature[1]'],max_reactor_temperature_K=max(r['reactorTemperature[1]'] for r in rows))
    report['flowing_at_cut']=max(abs(before[q+flow]),abs(cut[q+flow]))>=FLOWING_AT_CUT
    report['passed']=passed
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((a.case/'plan.json').read_text());program=plan['program'];lines=range(1,2)
    if plan.get('n_lines')!=1 or program not in REQUIRED:raise ValueError('Not a plan H driven-trip case')
    spec,hw=thermal_line_spec(1,cip=True,filling=True,steady_local='SLT')
    paths=[a.case/'result.json',a.case/'line_res.csv',a.case/'owner/native_res.csv']
    result=json.loads(paths[0].read_text());live=load(paths[1]);native=indexed(load(paths[2]),last=False)
    manifest=json.loads((a.reference/'manifest.json').read_text());refpath=a.reference/manifest['artifact'];paths.append(refpath)
    hashes={str(x):sha(x) for x in paths}
    ref=indexed([{(k.removeprefix('plant.') if k!='time' else k):v for k,v in r.items() if k=='time' or k.startswith('plant.')} for r in load(refpath)])
    fields=spec['read_channels'];discrete={k for k in fields if isinstance(live[1][k],bool)}
    same=lambda r,k:math.isclose(r[k],native[round(r['time']*10)][k],rel_tol=1e-12,abs_tol=1e-12)
    transport={'finite':all(math.isfinite(r[k]) for r in live for k in fields),'no_timestamp_relabel':all(abs(r['time']-i*.1)<1e-8 for i,r in enumerate(live)),
        'public_native_same_phase':all(round(r['time']*10) in native and all(same(r,k) for k in fields if not (r['time']==0 and k in discrete)) for r in live)}
    bool_init=[k for k in discrete if not same(live[0],k)]
    done=result.get('driver_done_s')
    driver_ok=done is not None and not result.get('driver_stuck') and not result.get('driver_events')
    full=(result.get('producer_completed') is True and result.get('native_process_exit_code')==0 and driver_ok
        and live[-1]['time']>=done+plan['tail_s']-1e-6 and abs(live[-1]['time']-result['physical_endpoints']['time_s'])<1e-8)
    tx=sorted(result.get('transactions',{}).values(),key=lambda t:t['epoch'])
    receipt_ok=[t['epoch'] for t in tx]==list(range(1,len(tx)+1)) and all(t['status']=='consumed' and t['payload_matches']
        and abs(t['receipt']['consumed_at_s']-t['prepared_at_s'])<1e-8 and abs(t['first_receipt_observation_s']-t['prepared_at_s']-.1)<1e-8 for t in tx)
    heads=[f'line[{i}].fill{L}' for i in lines for L in ('A','B')]
    def totals(r):
        m=sum(r[x+'.mass'] for x in hw['nodes']);tr=sum(r[x+'.tracerMass'] for x in hw['nodes'])
        e=sum(r[x+'.energy'] for x in hw['nodes'])+sum(r[c+'.storedEnergy'] for c in ['hot','cold'])
        m+=sum(r[h+'.transferredMass'] for h in heads);tr+=sum(r[h+'.transferredTracer'] for h in heads);e+=sum(r[h+'.transferredEnthalpy'] for h in heads)
        w=sum(r[x+'.work'] for x in hw['pumps'])+sum(r[x+'.mechanicalExchange'] for x in hw['nodes'] if x not in hw['pumps'])
        w+=sum(r[c+'.'+f] for c in ['hot','cold'] for f in ['sourceHeat','pumpWork','ambientHeat','mechanicalExchange'])
        return m,tr,e-w,r['hot.waterMass']+r['cold.waterMass']
    first=totals(live[0]);res=[max(abs(totals(r)[k]-first[k]) for r in live) for k in range(4)]
    balances={'process_plus_packaged_mass_kg':res[0],'tracer_kg':res[1],'declared_energy_J':res[2],'utility_water_kg':res[3]}
    balances_ok=res[0]<=1e-5 and res[1]<=1e-10 and res[2]<=5 and res[3]<=1e-5
    flows=[f'line[{i}].{x}.massFlow' for i in lines for x in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver','toWaste','fillA','fillB']]
    metrics={'mass_kg':[x+'.mass' for x in hw['nodes']]+['hot.waterMass','cold.waterMass']+[f.replace('massFlow','transferredMass') for f in flows],
        'tracer_kg':[x+'.tracerMass' for x in hw['nodes']]+[f.replace('massFlow','transferredTracer') for f in flows],
        'energy_J':[x+'.energy' for x in hw['nodes']]+[f'{c}.{f}' for c in ['hot','cold'] for f in ['storedEnergy','sourceHeat','ambientHeat','pumpWork','mechanicalExchange']]
            +[h+'.transferredEnthalpy' for h in heads],
        'pressure_Pa':['water.pressure','stock.pressure'],
        'flow_kg_s':flows+[f'line[{i}].recirculation.dischargeCheck.m_flow' for i in lines]+[f'{c}.branchFlow[{i}]' for c in ['hot','cold'] for i in lines],
        'temperature_K':[f'reactorTemperature[{i}]' for i in lines]+['hot.reservoirTemperature','cold.reservoirTemperature']}
    last=indexed(live);common=set(last)&set(ref)
    maxima={k:max(abs(last[t][x]-ref[t][x]) for t in common for x in names) for k,names in metrics.items()}
    applied=[v for k,v in spec['receipt'].items() if k not in ('epoch','time','reject_count')]
    # Live rows at a staging tick are read before staging, so command vectors are compared off those ticks.
    staged={round(t['prepared_at_s']*10) for t in tx}
    maxima['applied_max_abs']=max(abs(last[t][x]-ref[t][x]) for t in common-staged for x in applied)
    reference_ok=len(common)==len(live) and maxima['applied_max_abs']==0 and all(maxima[k]<=v for k,v in LIMITS.items()) and sha(refpath)==manifest['artifact_sha256']
    hfix=plan.get('steady_local')=='SLT-HFIX';cut_table=HFIX_CUTS if hfix else CUTS;not_isolating=() if hfix else NOT_ISOLATING
    if hfix:
        for r,v in zip(live,hfix_latches(live,lines)['line[1].mixLow']):r['line[1].hfixMixLow']=v
    protection=transfer_checks(live,spec,lines,hfix=hfix)
    t0_switch=[v for v in protection['protection_violations'] if v['time_s']==0 and 'switch' in v]
    commands_zero_t0=all(live[0][c]==0 for c in applied)
    if commands_zero_t0:protection['protection_violation_count']-=len(t0_switch)
    q='line[1].';waste_violations=fill_violations=temperature_violations=0
    for r in live:
        want=0. if (r[q+'wasteHigh'] or r[q+'reactor.level']<.015) else r[spec['receipt']['line1_to_waste']]
        waste_violations+=r[q+'effectiveWaste']!=want or r[q+'wasteHigh']!=(r[q+'waste.level']>.85)
        fill_violations+=r[q+'receiverLow']!=(r[q+'receiver.level']<.015)
        for L in ('A','B'):fill_violations+=r[q+f'effectiveFill{L}']!=(0. if r[q+'receiverLow'] else r[spec['receipt'][f'line1_fill_{L.lower()}']])
        # BOOL-INIT rule: the native t = 0 Boolean is not compared while every command is zero (B1/TR finding).
        if not (r['time']==0 and commands_zero_t0):temperature_violations+=r[q+'temperatureHigh']!=(r['reactorTemperature[1]']>TEMPERATURE_HIGH_K)
    protection_ok=protection['protection_violation_count']==0 and waste_violations==0 and fill_violations==0 and temperature_violations==0
    # Commanded closures: a valve commanded from open to 0 stops its flow from 2 s after, until it is commanded open again.
    closures={};k_closure=0;pump_stops={}
    for command,(_,flow,_) in cut_table.items():
        c=spec['receipt'][f'line1_{command}']
        for k in range(1,len(live)):
            if live[k-1][c]>0 and live[k][c]==0:
                t0=live[k]['time'];stop=next((r['time'] for r in live[k:] if r[c]>0),math.inf)
                after=[abs(r[q+flow]) for r in live[k:] if t0+SETTLE_S-1e-9<=r['time']<stop]
                entry={'max_abs_flow_after_2s':max(after) if after else None,'passed':all(x<=FLOW_BOUND for x in after)}
                if command in not_isolating:pump_stops[f'{command}@{t0:.1f}']=entry['max_abs_flow_after_2s'];continue
                closures[f'{command}@{t0:.1f}']=entry;k_closure+=1
    closures_ok=all(c['passed'] for c in closures.values())
    cuts=[judge(i,live,spec,cut_table,hfix) for i in instances(live,spec,cut_table)]
    cuts_ok=all(c['passed'] for c in cuts)
    driven={f'{c}:{s}':sum(1 for x in cuts if x['command']==c and x['cause']==s and x['flowing_at_cut']) for c,s in REQUIRED[program]}
    driven_ok=all(n>=1 for n in driven.values())
    unchanged=all(sha(Path(k))==v for k,v in hashes.items())
    passed=bool(full and all(transport.values()) and receipt_ok and balances_ok and reference_ok and protection_ok and closures_ok
        and cuts_ok and driven_ok and unchanged)
    summary={}
    for c in cuts:
        s=summary.setdefault(f"{c['command']}:{c['cause']}",{'instances':0,'flowing':0,'endings':{},'max_flow_after_2s':0.,'max_overfill_m':None})
        s['instances']+=1;s['flowing']+=c['flowing_at_cut'];s['endings'][c['ending']]=s['endings'].get(c['ending'],0)+1
        s['max_flow_after_2s']=max(s['max_flow_after_2s'],c[f'max_abs_flow_after_{SETTLE_S:g}s'] or 0.)
        if 'overfill_m' in c:
            s['max_overfill_m']=max(s['max_overfill_m'] or -1.,c['overfill_m'])
            s['max_level_over_setpoint']=max(s.get('max_level_over_setpoint') or -1.,c['max_level_over_setpoint_m'])
    report={**({'protection_rules':'SLT-HFIX (reader revision RQ-HFIX v2)'} if hfix else {}),'driven_trip_gate_passed':passed,'program':program,'complete':full,'driver_completed':driver_ok,'driver_done_s':done,
        'transport':transport,'bool_init_t0_mismatches':bool_init,'receipts_passed':receipt_ok,'transactions':len(tx),
        'balances':balances,'balances_passed':balances_ok,'reference_maxima':maxima,'reference_passed':reference_ok,
        'protection_violations':protection['protection_violation_count'],'protection_t0_bool_init':t0_switch,'commands_zero_t0':commands_zero_t0,
        'waste_protection_violations':waste_violations,'filling_protection_violations':fill_violations,
        'temperature_switch_violations':temperature_violations,'protection_passed':protection_ok,
        'commanded_closures':k_closure,'closures_passed':closures_ok,'failed_closures':{k:v for k,v in closures.items() if not v['passed']},
        'cut_instances':len(cuts),'cuts_passed':cuts_ok,'driven_required':driven,'driven_passed':driven_ok,'cut_summary':summary,
        'failed_cuts':[c for c in cuts if not c['passed']],'cuts':cuts,
        'report_only':{'movement':protection['gains'],'protection_trip_rows':protection['protection_trip_rows'],'final_levels_m':protection['final_levels_m'],
            'max_reactor_temperature_K':max(r['reactorTemperature[1]'] for r in live),'max_hot_reservoir_K':max(r['hot.reservoirTemperature'] for r in live),
            'driver_stages':len(result.get('driver_log',[])),'wall_s':result.get('wall_s'),'recirculation_pump_stops_max_flow_after_2s':pump_stops,
            'max_level_over_setpoint_m':{k:v['max_level_over_setpoint'] for k,v in summary.items() if v.get('max_level_over_setpoint') is not None}},
        'run_end_s':live[-1]['time'],
        'scope':'Driven high-level and reactor temperature-high trips on the single SLM-2b filling line by a deliberate test driver; '
            'not dual line, recipe, CIP, PLC/ROS2 or G0-G7 admission',
        'whole_testbed_qualified':False,'input_sha256':hashes,'inputs_unchanged':unchanged}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('input_sha256','cuts','report_only','failed_closures')},indent=2,default=str))


if __name__=='__main__':main()

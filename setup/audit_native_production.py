"""Independent audit of a repeated-production run with CIP (plan D2) against the replay of its own consumed commands.

Every program step is judged from recorded physical truth, not from the controller's log: product composition from the
tracer delivered to the buffer (prospective rule declared after C3), holds and release temperatures from the true reactor
temperature, CIP rinse temperature, reactor-heel cleanliness and waste-route behaviour. Discrete channels at t = 0 follow
the BOOL-INIT rule.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from setup.audit_native_line_readback import indexed,load,transfer_checks
from sim.materialflow.line_channels import thermal_line_spec
from sim.materialflow.recipe_plc import CIP_CIRCULATE_S,CIP_TEMPERATURE_K,RECIPES

LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}
STOCK_FRACTION=2e-6
CLEAN_LIMIT=.10  # final reactor-heel tracer fraction after CIP <= 10 % of the preceding product's fraction


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((a.case/'plan.json').read_text());n=plan['n_lines'];lines=range(1,n+1);spec,hw=thermal_line_spec(n,cip=True)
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
    def totals(r):
        m=sum(r[x+'.mass'] for x in hw['nodes']);tr=sum(r[x+'.tracerMass'] for x in hw['nodes'])
        e=sum(r[x+'.energy'] for x in hw['nodes'])+sum(r[c+'.storedEnergy'] for c in ['hot','cold'])
        w=sum(r[x+'.work'] for x in hw['pumps'])+sum(r[x+'.mechanicalExchange'] for x in hw['nodes'] if x not in hw['pumps'])
        w+=sum(r[c+'.'+f] for c in ['hot','cold'] for f in ['sourceHeat','pumpWork','ambientHeat','mechanicalExchange'])
        return m,tr,e-w,r['hot.waterMass']+r['cold.waterMass']
    first=totals(live[0]);res=[max(abs(totals(r)[k]-first[k]) for r in live) for k in range(4)]
    balances={'process_mass_kg':res[0],'tracer_kg':res[1],'declared_energy_J':res[2],'utility_water_kg':res[3]}
    balances_ok=res[0]<=1e-5 and res[1]<=1e-10 and res[2]<=5 and res[3]<=1e-5
    flows=[f'line[{i}].{x}.massFlow' for i in lines for x in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver','toWaste']]
    metrics={'mass_kg':[x+'.mass' for x in hw['nodes']]+['hot.waterMass','cold.waterMass']+[f.replace('massFlow','transferredMass') for f in flows],
        'tracer_kg':[x+'.tracerMass' for x in hw['nodes']]+[f.replace('massFlow','transferredTracer') for f in flows],
        'energy_J':[x+'.energy' for x in hw['nodes']]+[f'{c}.{f}' for c in ['hot','cold'] for f in ['storedEnergy','sourceHeat','ambientHeat','pumpWork','mechanicalExchange']],
        'pressure_Pa':['water.pressure','stock.pressure'],
        'flow_kg_s':flows+[f'line[{i}].recirculation.dischargeCheck.m_flow' for i in lines]+[f'{c}.branchFlow[{i}]' for c in ['hot','cold'] for i in lines],
        'temperature_K':[f'reactorTemperature[{i}]' for i in lines]+['hot.reservoirTemperature','cold.reservoirTemperature']}
    last=indexed(live);common=set(last)&set(ref);ticks=round(live[-1]['time']*10)
    maxima={k:max(abs(last[t][x]-ref[t][x]) for t in common for x in names) for k,names in metrics.items()}
    staged={round(t['receipt']['consumed_at_s']*10) for t in result['transactions'].values()}
    applied=[v for k,v in spec['receipt'].items() if k not in ('epoch','time','reject_count')]
    maxima['applied_max_abs']=max(abs(last[t][x]-ref[t][x]) for t in common-staged for x in applied)
    reference_ok=len(common)==ticks+1 and maxima['applied_max_abs']==0 and all(maxima[k]<=v for k,v in LIMITS.items()) and sha(refpath)==manifest['artifact_sha256']
    tx=sorted(result['transactions'].values(),key=lambda t:t['epoch'])
    receipt_ok=bool(tx) and all(t['status']=='consumed' and t['payload_matches'] and abs(t['receipt']['consumed_at_s']-t['prepared_at_s'])<1e-8
        and abs(t['first_receipt_observation_s']-t['prepared_at_s']-.1)<1e-8 for t in tx)
    protection=transfer_checks(live,spec,lines);waste_violations=0
    # Declared after D2 v1, before any D3 data: the BOOL-INIT rule also covers the protection consistency check. Switch
    # rows at t = 0 are reported separately, provided every command is 0 there (so no stale switch can block anything).
    t0_switch=[v for v in protection['protection_violations'] if v['time_s']==0 and 'switch' in v]
    commands_zero_t0=all(live[0][c]==0 for k,c in spec['receipt'].items() if k not in ('epoch','time','reject_count'))
    if commands_zero_t0:protection['protection_violation_count']-=len(t0_switch)  # t = 0 rows come first; at most 5 per line
    protection['protection_logic_passed']=protection['protection_violation_count']==0
    for i in lines:
        q=f'line[{i}].'
        for r in live:
            want=0. if (r[q+'wasteHigh'] or r[q+'reactor.level']<.015) else r[spec['receipt'][f'line{i}_to_waste']]
            waste_violations+=r[q+'effectiveWaste']!=want or r[q+'wasteHigh']!=(r[q+'waste.level']>.85)
    log=result.get('controller_log',[]);at=lambda s:min(live,key=lambda r:abs(r['time']-s));outcome={}
    for i in lines:
        q=f'line[{i}].';program=plan['lines'][i-1]['program'].split(',');entries=[e for e in log if e.get('line')==i and 'to' in e]
        steps=[];prev_fraction=None
        for k,name in enumerate(program):
            ev={e['to']:e['time_s'] for e in entries if e['step']==k};start=min(ev.values()) if ev else math.inf
            nxt=[e['time_s'] for e in entries if e['step']==k+1];end=min(nxt) if nxt else live[-1]['time']
            window=[r for r in live if start<=r['time']<=end];o={'step':k,'name':name,'start_s':start,'end_s':end,'phase_times_s':ev}
            if not window:o['passed']=False;steps.append(o);continue
            if name in RECIPES:
                rc=RECIPES[name];hold=[r for r in window if ev.get('hold',math.inf)<=r['time']<ev.get('cool',math.inf)]
                inband=.1*sum(abs(r[f'reactorTemperature[{i}]']-rc['setpoint_K'])<=1. for r in hold)
                rel=next((r for r in window if r['time']>=ev.get('release',math.inf)),None)
                dm=window[-1][q+'toBuffer.transferredMass']-window[0][q+'toBuffer.transferredMass']
                dt=window[-1][q+'toBuffer.transferredTracer']-window[0][q+'toBuffer.transferredTracer']
                share=dt/dm/STOCK_FRACTION if dm>0 else None;prev_fraction=dt/dm if dm>0 else prev_fraction
                o.update(released='release' in ev,true_in_band_hold_s=inband,hold_ok=inband>=rc['hold_s'],
                    max_reactor_C=max(r[f'reactorTemperature[{i}]'] for r in window)-273.15,
                    release_true_C=None if rel is None else rel[f'reactorTemperature[{i}]']-273.15,
                    release_ok=rel is not None and rel[f'reactorTemperature[{i}]']<=rc['release_K']+.5,delivered_kg=dm,delivered_ok=dm>=15.,
                    product_stock_share=share,share_ok=share is not None and abs(share-rc['stock_share'])<=.03)
                o['passed']=all(o[x] for x in ['released','hold_ok','release_ok','delivered_ok','share_ok'])
            else:
                circ=[r for r in window if ev.get('cip_circulate',math.inf)<=r['time']<ev.get('cip_circulate',math.inf)+CIP_CIRCULATE_S]
                hot_s=.1*sum(r[f'reactorTemperature[{i}]']>=CIP_TEMPERATURE_K for r in circ)
                fin=window[-1];heel=fin[q+'reactor.tracerMass']/fin[q+'reactor.mass']
                drained=window[-1][q+'toWaste.transferredMass']-window[0][q+'toWaste.transferredMass']
                o.update(rinse_hot_s=hot_s,rinse_hot_ok=hot_s>=CIP_CIRCULATE_S-.5,reactor_heel_kg=fin[q+'reactor.mass'],reactor_heel_fraction=heel,
                    previous_product_fraction=prev_fraction,cleanliness_ratio=None if not prev_fraction else heel/prev_fraction,
                    clean_ok=bool(prev_fraction) and heel<=CLEAN_LIMIT*prev_fraction,drained_to_waste_kg=drained,drain_ok=drained>=10.,
                    waste_tracer_kg=window[-1][q+'waste.tracerMass']-window[0][q+'waste.tracerMass'])
                o['passed']=all(o[x] for x in ['rinse_hot_ok','clean_ok','drain_ok'])
            steps.append(o)
        outcome[i]={'steps':steps,'program_completed':any(e['to']=='done' for e in entries),
            'waste_high_ever':any(r[q+'wasteHigh'] for r in live),'temperature_high_after_t0':any(r[q+'temperatureHigh'] for r in live[1:])}
    production_ok=all(o['program_completed'] and all(s['passed'] for s in o['steps']) and not o['waste_high_ever'] and not o['temperature_high_after_t0']
        for o in outcome.values())
    full=result.get('producer_completed') is True and result.get('native_process_exit_code')==0
    unchanged=all(sha(Path(k))==v for k,v in hashes.items())
    passed=bool(full and all(transport.values()) and receipt_ok and balances_ok and reference_ok and protection['protection_logic_passed']
        and waste_violations==0 and production_ok and unchanged)
    report={'production_gate_passed':passed,'complete':full,'transport':transport,'bool_init_t0_mismatches':bool_init,'receipts_passed':receipt_ok,
        'transactions':len(tx),'balances':balances,'balances_passed':balances_ok,'reference_maxima':maxima,'reference_passed':reference_ok,
        'protection_violations':protection['protection_violation_count'],'protection_t0_bool_init':t0_switch,'commands_zero_t0':commands_zero_t0,
        'waste_protection_violations':waste_violations,
        'protection_trip_rows':protection['protection_trip_rows'],'production_outcome':outcome,'production_outcome_passed':production_ok,
        'run_end_s':live[-1]['time'],
        'scope':'Repeated synthetic production with water/thermal CIP on the native jacketed line; not filling, PLC/ROS2 or G0-G7 admission',
        'whole_testbed_qualified':False,'input_sha256':hashes,'inputs_unchanged':unchanged}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='input_sha256'},indent=2,default=str))


if __name__=='__main__':main()

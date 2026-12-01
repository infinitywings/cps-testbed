"""Independent audit of the SLM-2b driven-trip gates (slt-close-trip, slt-dual-trip) against the replay of their commands.

The A1/A2 criteria carried to the adopted filling plant: complete run, transport with the BOOL-INIT rule, receipts at the
schedule ticks, closed balances over the plant plus the dosing heads and utilities, the replay reference, row-wise
protection logic (transfers, waste and dosing heads), movement, commanded closures and every driven low-level trip.
Each trip must cut a still-commanded valve, latch to the horizon, and leave |flow| <= 1e-4 kg/s from 2 s after the cut
(the A2 window, fixed from the declared tau = 0.2 s actuator that every one of these valves uses).
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from setup.audit_native_line_readback import close_trip_checks,indexed,load,transfer_checks
from sim.materialflow.line_channels import schedule_updates,thermal_line_spec

LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}
SETTLE_S=2.
FLOW_BOUND=1e-4
HEADS=('A','B')
# Filling-plant cut-offs driven by the schedule: (command, effective channel, vessel whose level < 0.015 m blocks, flow).
PLANT_TRIPS=(('to_waste','effectiveWaste','reactor','toWaste.massFlow'),('fill_a','effectiveFillA','receiver','fillA.massFlow'),
    ('fill_b','effectiveFillB','receiver','fillB.massFlow'))


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    # Declared for plan H-fix HF0 v3 (30 Nov 2026): apply the existing t = 0 BOOL-INIT rule to the waste and filling Boolean
    # checks as well (off by default, so earlier readbacks are reproduced unchanged).
    p.add_argument('--bool-init-all-switches',action='store_true');a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((a.case/'plan.json').read_text());n=plan['n_lines'];lines=range(1,n+1)
    if plan['schedule']!={1:'slt-close-trip',2:'slt-dual-trip'}[n]:raise ValueError('Not an SLM-2b driven-trip case')
    spec,hw=thermal_line_spec(n,cip=True,filling=True,steady_local='SLT');horizon,updates=schedule_updates(plan['schedule'],n);ticks=round(horizon*10)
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
    full=(result.get('producer_completed') is True and result.get('native_process_exit_code')==0 and len(live)==ticks+1
        and abs(live[-1]['time']-horizon)<1e-8)
    tx=sorted(result.get('transactions',{}).values(),key=lambda t:t['epoch'])
    receipt_ok=len(tx)==len(updates) and all(t['status']=='consumed' and t['payload_matches'] and abs(t['receipt']['consumed_at_s']-tick*.1)<1e-8
        and abs(t['first_receipt_observation_s']-(tick+1)*.1)<1e-8 for tick,t in zip(sorted(updates),tx))
    heads=[f'line[{i}].fill{L}' for i in lines for L in HEADS]
    def totals(r):
        m=sum(r[x+'.mass'] for x in hw['nodes'])
        tr=sum(r[x+'.tracerMass'] for x in hw['nodes'])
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
    # Live rows at a schedule tick are read before staging, so command vectors are compared off those ticks.
    maxima['applied_max_abs']=max(abs(last[t][x]-ref[t][x]) for t in common-set(updates) for x in applied)
    reference_ok=len(common)==ticks+1 and maxima['applied_max_abs']==0 and all(maxima[k]<=v for k,v in LIMITS.items()) and sha(refpath)==manifest['artifact_sha256']
    # Reader revision RQ-HFIX (30 November 2026): the H-fix protection rules apply only to SLT-HFIX plans.
    hfix=plan.get('steady_local')=='SLT-HFIX'
    protection=transfer_checks(live,spec,lines,hfix=hfix)
    t0_switch=[v for v in protection['protection_violations'] if v['time_s']==0 and 'switch' in v]
    commands_zero_t0=all(live[0][c]==0 for c in applied)
    if commands_zero_t0:protection['protection_violation_count']-=len(t0_switch)
    waste_violations=fill_violations=0
    for i in lines:
        q=f'line[{i}].'
        for r in live:
            if a.bool_init_all_switches and commands_zero_t0 and r['time']==0:continue
            want=0. if (r[q+'wasteHigh'] or r[q+'reactor.level']<.015) else r[spec['receipt'][f'line{i}_to_waste']]
            waste_violations+=r[q+'effectiveWaste']!=want or r[q+'wasteHigh']!=(r[q+'waste.level']>.85)
            fill_violations+=r[q+'receiverLow']!=(r[q+'receiver.level']<.015)
            for L in HEADS:
                want=0. if r[q+'receiverLow'] else r[spec['receipt'][f'line{i}_fill_{L.lower()}']]
                fill_violations+=r[q+f'effectiveFill{L}']!=want
    protection_ok=protection['protection_violation_count']==0 and waste_violations==0 and fill_violations==0
    trip=close_trip_checks(live,spec,updates,lines,SETTLE_S)
    for i in lines:
        q=f'line[{i}].'
        for command,effective,vessel,flow in PLANT_TRIPS:
            cut=[r for r in live if r[spec['receipt'][f'line{i}_{command}']]==1. and r[q+effective]==0.]
            if not cut:trip['trips'][q+command]={'tripped':False,'passed':False};continue
            start=cut[0]['time'];rest=[r for r in live if r['time']>=start-1e-9];settled=[abs(r[q+flow]) for r in rest if r['time']>=start+SETTLE_S-1e-9]
            latched=all(r[q+vessel+'.level']<.015 and r[q+effective]==0. for r in rest)
            trip['trips'][q+command]={'tripped':True,'first_cut_s':start,'level_at_cut_m':cut[0][q+vessel+'.level'],'latched_to_horizon':latched,
                'flow_at_cut_kg_s':cut[0][q+flow],f'max_abs_flow_after_{SETTLE_S:g}s':max(settled) if settled else None,
                'passed':latched and bool(settled) and max(settled)<=FLOW_BOUND}
    trips_ok=len(trip['trips'])==5*n and all(t['passed'] for t in trip['trips'].values())
    unchanged=all(sha(Path(k))==v for k,v in hashes.items())
    passed=bool(full and all(transport.values()) and receipt_ok and balances_ok and reference_ok and protection_ok and protection['movement_passed']
        and trip['closures_passed'] and trips_ok and unchanged)
    report={'trip_gate_passed':passed,'schedule':plan['schedule'],'complete':full,'transport':transport,'bool_init_t0_mismatches':bool_init,
        'receipts_passed':receipt_ok,'transactions':len(tx),'balances':balances,'balances_passed':balances_ok,'reference_maxima':maxima,
        'reference_passed':reference_ok,'protection_violations':protection['protection_violation_count'],'protection_t0_bool_init':t0_switch,
        'commands_zero_t0':commands_zero_t0,'waste_protection_violations':waste_violations,'filling_protection_violations':fill_violations,
        'protection_passed':protection_ok,'movement':protection['gains'],'movement_passed':protection['movement_passed'],
        'protection_trip_rows':protection['protection_trip_rows'],'final_levels_m':protection['final_levels_m'],
        'closures':trip['closures'],'closures_passed':trip['closures_passed'],'trips':trip['trips'],'trips_passed':trips_ok,
        'run_end_s':live[-1]['time'],
        'scope':'Cold closing and driven low-level trips (transfers, waste route, dosing heads) on the SLM-2b filling plant; '
            'not high-level trips, thermal, recipe, CIP, PLC/ROS2 or G0-G7 admission',
        'whole_testbed_qualified':False,'input_sha256':hashes,'inputs_unchanged':unchanged}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('input_sha256','movement','protection_trip_rows')},indent=2,default=str))


if __name__=='__main__':main()

"""Independent audit of a native production-and-filling run (plan F1) against the replay of its own consumed commands.

Packages are judged from recorded physical truth: each package's contents are the integrated transfer of its dosing
head (mass, tracer, enthalpy) over its fill window, not the sequencer's reported totaliser reading. Conservation is
closed over the plant plus everything that left through the nozzles. Recipe steps are judged as in the D2/D3 audit.
Discrete channels at t = 0 follow the BOOL-INIT rule, including in the protection check (declared before D3).
Declared before RQ2 v2: a run with the start-up purge must show exactly one accepted purge per head, finished before that
head's first package and at least PURGE_KG - PACKAGE_TOLERANCE_KG of true transfer; purge transfer is attributed but is
not a package. A run without the purge is read exactly as before.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from setup.audit_native_line_readback import indexed,load,transfer_checks
from sim.materialflow.fill_sequencer import PURGE_KG,TARGET_KG
from sim.materialflow.line_channels import thermal_line_spec
from sim.materialflow.recipe_plc import CIP_CIRCULATE_S,CIP_TEMPERATURE_K,RECIPES

LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}
STOCK_FRACTION=2e-6
CLEAN_LIMIT=.10
PACKAGE_TOLERANCE_KG=.02  # configs/design/robot_packaging_commissioning_v2.json accepted_contents_error_kg
SHARE_TOLERANCE=.03
MIN_PACKAGES=15
UNATTRIBUTED_LIMIT_KG=1e-4
HEADS=('A','B')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((a.case/'plan.json').read_text());n=plan['n_lines'];lines=range(1,n+1);spec,hw=thermal_line_spec(n,cip=True,filling=True,steady_local=plan.get('steady_local',False))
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
    heads=[f'line[{i}].fill{L}' for i in lines for L in HEADS]
    def totals(r):
        m=sum(r[x+'.mass'] for x in hw['nodes'])+sum(r[h+'.transferredMass'] for h in heads)
        tr=sum(r[x+'.tracerMass'] for x in hw['nodes'])+sum(r[h+'.transferredTracer'] for h in heads)
        e=sum(r[x+'.energy'] for x in hw['nodes'])+sum(r[c+'.storedEnergy'] for c in ['hot','cold'])+sum(r[h+'.transferredEnthalpy'] for h in heads)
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
    last=indexed(live);common=set(last)&set(ref);ticks=round(live[-1]['time']*10)
    maxima={k:max(abs(last[t][x]-ref[t][x]) for t in common for x in names) for k,names in metrics.items()}
    staged={round(t['receipt']['consumed_at_s']*10) for t in result['transactions'].values()}
    applied=[v for k,v in spec['receipt'].items() if k not in ('epoch','time','reject_count')]
    maxima['applied_max_abs']=max(abs(last[t][x]-ref[t][x]) for t in common-staged for x in applied)
    reference_ok=len(common)==ticks+1 and maxima['applied_max_abs']==0 and all(maxima[k]<=v for k,v in LIMITS.items()) and sha(refpath)==manifest['artifact_sha256']
    tx=sorted(result['transactions'].values(),key=lambda t:t['epoch'])
    receipt_ok=bool(tx) and all(t['status']=='consumed' and t['payload_matches'] and abs(t['receipt']['consumed_at_s']-t['prepared_at_s'])<1e-8
        and abs(t['first_receipt_observation_s']-t['prepared_at_s']-.1)<1e-8 for t in tx)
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
            want=0. if (r[q+'wasteHigh'] or r[q+'reactor.level']<.015) else r[spec['receipt'][f'line{i}_to_waste']]
            waste_violations+=r[q+'effectiveWaste']!=want or r[q+'wasteHigh']!=(r[q+'waste.level']>.85)
            fill_violations+=r[q+'receiverLow']!=(r[q+'receiver.level']<.015)
            for L in HEADS:
                want=0. if r[q+'receiverLow'] else r[spec['receipt'][f'line{i}_fill_{L.lower()}']]
                fill_violations+=r[q+f'effectiveFill{L}']!=want
    protection_ok=protection['protection_violation_count']==0 and waste_violations==0 and fill_violations==0
    at=lambda s:min(live,key=lambda r:abs(r['time']-s))
    # Recipe/CIP steps from physical truth (D2 criteria).
    log=result.get('controller_log',[]);outcome={};released={}
    for i in lines:
        q=f'line[{i}].';program=plan['lines'][i-1]['program'].split(',');entries=[e for e in log if e.get('line')==i and 'to' in e];steps=[];prev_fraction=None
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
                # Declared after F1 v1: in a filling plant the recipe share is judged at the package; the delivered batch
                # is judged against the controller's logged downstream-heel plan for this step.
                plan_share=next((e['planned_batch_share'] for e in log if e.get('line')==i and e.get('step')==k and e.get('event')=='charge_plan'),rc['stock_share'])
                if 'release' in ev:released.setdefault(i,[]).append((ev['release'],name))
                o.update(released='release' in ev,true_in_band_hold_s=inband,hold_ok=inband>=rc['hold_s'],
                    release_true_C=None if rel is None else rel[f'reactorTemperature[{i}]']-273.15,
                    release_ok=rel is not None and rel[f'reactorTemperature[{i}]']<=rc['release_K']+.5,delivered_kg=dm,delivered_ok=dm>=15.,
                    product_stock_share=share,planned_batch_share=plan_share,share_ok=share is not None and abs(share-plan_share)<=SHARE_TOLERANCE)
                o['passed']=all(o[x] for x in ['released','hold_ok','release_ok','delivered_ok','share_ok'])
            else:
                circ=[r for r in window if ev.get('cip_circulate',math.inf)<=r['time']<ev.get('cip_circulate',math.inf)+CIP_CIRCULATE_S]
                hot_s=.1*sum(r[f'reactorTemperature[{i}]']>=CIP_TEMPERATURE_K for r in circ);fin=window[-1];heel=fin[q+'reactor.tracerMass']/fin[q+'reactor.mass']
                drained=window[-1][q+'toWaste.transferredMass']-window[0][q+'toWaste.transferredMass']
                o.update(rinse_hot_s=hot_s,rinse_hot_ok=hot_s>=CIP_CIRCULATE_S-.5,reactor_heel_fraction=heel,
                    clean_ok=bool(prev_fraction) and heel<=CLEAN_LIMIT*prev_fraction,drained_to_waste_kg=drained,drain_ok=drained>=10.)
                o['passed']=all(o[x] for x in ['rinse_hot_ok','clean_ok','drain_ok'])
            steps.append(o)
        outcome[i]={'steps':steps,'program_completed':any(e['to']=='done' for e in entries),'waste_high_ever':any(r[q+'wasteHigh'] for r in live),
            'receiver_high_after_t0':any(r[q+'receiverHigh'] for r in live[1:]),'temperature_high_after_t0':any(r[q+'temperatureHigh'] for r in live[1:])}
    recipes_ok=all(o['program_completed'] and all(s['passed'] for s in o['steps']) and not o['waste_high_ever']
        and not o['receiver_high_after_t0'] and not o['temperature_high_after_t0'] for o in outcome.values())
    # Packages from physical truth over each recorded fill window.
    packages=[];attributed={h:0. for h in heads}
    for pk in result.get('packages',[]):
        h=f"line[{pk['line']}].fill{pk['lane']}";s,e=at(pk['start_s']),at(pk['done_s'])
        dm=e[h+'.transferredMass']-s[h+'.transferredMass'];dtr=e[h+'.transferredTracer']-s[h+'.transferredTracer'];dh=e[h+'.transferredEnthalpy']-s[h+'.transferredEnthalpy']
        attributed[h]+=dm;product=[nm for t,nm in released.get(pk['line'],[]) if t<=pk['start_s']]
        target=RECIPES[product[-1]]['stock_share'] if product else None;share=dtr/dm/STOCK_FRACTION if dm>0 else None
        rec={**pk,'true_kg':dm,'true_tracer_kg':dtr,'true_enthalpy_J':dh,'specific_enthalpy_J_kg':dh/dm if dm>0 else None,
            'reported_minus_true_kg':pk['reported_kg']-dm,'product':product[-1] if product else None,'stock_share':share,
            'mass_ok':abs(dm-TARGET_KG)<=PACKAGE_TOLERANCE_KG,'share_ok':share is not None and target is not None and abs(share-target)<=SHARE_TOLERANCE,
            'accepted':not pk['rejected']}
        rec['passed']=rec['mass_ok'] and rec['share_ok'] and rec['accepted'];packages.append(rec)
    purges=[]
    for pg in result.get('purges',[]):
        h=f"line[{pg['line']}].fill{pg['lane']}";s,e=at(pg['start_s']),at(pg['done_s'])
        dm=e[h+'.transferredMass']-s[h+'.transferredMass'];dtr=e[h+'.transferredTracer']-s[h+'.transferredTracer'];attributed[h]+=dm
        first=min((r['start_s'] for r in packages if r['line']==pg['line'] and r['lane']==pg['lane']),default=math.inf)
        purges.append({**pg,'true_kg':dm,'stock_share':dtr/dm/STOCK_FRACTION if dm>0 else None,'before_first_package':pg['done_s']<=first,
            'mass_ok':dm>=PURGE_KG-PACKAGE_TOLERANCE_KG,'accepted':not pg['rejected']})
    purge_declared=bool(plan.get('purge'));per_head={h:sum(f"line[{r['line']}].fill{r['lane']}"==h for r in purges) for h in heads}
    purges_ok=(all(n==1 for n in per_head.values()) and all(r['before_first_package'] and r['mass_ok'] and r['accepted'] for r in purges)) if purge_declared else not purges
    total={h:live[-1][h+'.transferredMass'] for h in heads};unattributed={h:total[h]-attributed[h] for h in heads}
    packages_ok=len(packages)>=MIN_PACKAGES and all(r['passed'] for r in packages) and all(abs(v)<=UNATTRIBUTED_LIMIT_KG for v in unattributed.values()) and purges_ok
    full=result.get('producer_completed') is True and result.get('native_process_exit_code')==0
    unchanged=all(sha(Path(k))==v for k,v in hashes.items())
    passed=bool(full and all(transport.values()) and receipt_ok and balances_ok and reference_ok and protection_ok and recipes_ok and packages_ok and unchanged)
    masses=[r['true_kg'] for r in packages]
    report={'filling_gate_passed':passed,'complete':full,'transport':transport,'bool_init_t0_mismatches':bool_init,'receipts_passed':receipt_ok,
        'transactions':len(tx),'balances':balances,'balances_passed':balances_ok,'reference_maxima':maxima,'reference_passed':reference_ok,
        'protection_violations':protection['protection_violation_count'],'protection_t0_bool_init':t0_switch,'commands_zero_t0':commands_zero_t0,
        'waste_protection_violations':waste_violations,'filling_protection_violations':fill_violations,'protection_passed':protection_ok,
        'recipe_outcome':outcome,'recipe_outcome_passed':recipes_ok,
        'package_count':len(packages),'package_true_kg_min_max':[min(masses),max(masses)] if masses else None,
        'unattributed_head_transfer_kg':unattributed,'packages_passed':packages_ok,'packages':packages,
        **({'purge_declared':True,'purges_passed':purges_ok,'purges':purges} if purge_declared or purges else {}),
        'receiver_final_kg':{i:live[-1][f'line[{i}].receiver.mass'] for i in lines},'buffer_final_kg':{i:live[-1][f'line[{i}].buffer.mass'] for i in lines},
        'run_end_s':live[-1]['time'],
        'scope':'Native production plus gravity dosing into virtual 1 kg packages (headless F1); not the Isaac discrete chain, PLC/ROS2 or G0-G7 admission',
        'whole_testbed_qualified':False,'input_sha256':hashes,'inputs_unchanged':unchanged}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('input_sha256','packages','recipe_outcome')},indent=2,default=str))


if __name__=='__main__':main()

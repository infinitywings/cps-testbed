"""Independent audit of a closed-loop recipe run (plan C2) against the generated replay of its own consumed commands.

Recipe outcomes are judged from recorded physical truth, not from the controller's log. Discrete channels at t = 0
are compared separately (BOOL-INIT rule, declared in RKA before any C-phase data).
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from setup.audit_native_line_readback import indexed,load,transfer_checks
from sim.materialflow.line_channels import thermal_line_spec
from sim.materialflow.recipe_plc import RECIPES

LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((a.case/'plan.json').read_text());n=plan['n_lines'];lines=range(1,n+1);spec,hw=thermal_line_spec(n)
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
    flows=[f'line[{i}].{x}.massFlow' for i in lines for x in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']]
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
    protection=transfer_checks(live,spec,lines)
    # Recipe outcomes from physical truth.
    log=result.get('controller_log',[]);outcome={}
    for i in lines:
        recipe=RECIPES[plan['lines'][i-1]['recipe']];enter={e['to']:e['time_s'] for e in log if e['line']==i}
        q=f'line[{i}].';gain=lambda name:live[-1][q+name]-live[0][q+name]
        water,stock=gain('waterFeed.transferredMass'),gain('stockFeed.transferredMass');share=stock/(water+stock) if water+stock>0 else None
        hold=[r for r in live if enter.get('hold',math.inf)<=r['time']<enter.get('cool',math.inf)]
        inband=.1*sum(abs(r[f'reactorTemperature[{i}]']-recipe['setpoint_K'])<=1. for r in hold)
        release=next((r for r in live if r['time']>=enter.get('release',math.inf)),None)
        outcome[i]={'reached_done':'done' in enter,'phase_times_s':enter,'charged_water_kg':water,'charged_stock_kg':stock,'stock_share':share,
            'stock_share_ok':share is not None and abs(share-recipe['stock_share'])<=.03,'true_in_band_hold_s':inband,'hold_ok':inband>=recipe['hold_s'],
            'max_reactor_C':max(r[f'reactorTemperature[{i}]'] for r in live)-273.15,
            'release_true_C':None if release is None else release[f'reactorTemperature[{i}]']-273.15,
            'release_ok':release is not None and release[f'reactorTemperature[{i}]']<=recipe['release_K']+.5,
            'delivered_to_buffer_kg':gain('toBuffer.transferredMass'),'delivered_ok':gain('toBuffer.transferredMass')>=15.,
            'temperature_high_after_t0':any(r[q+'temperatureHigh'] for r in live[1:])}
    recipe_ok=all(o['reached_done'] and o['stock_share_ok'] and o['hold_ok'] and o['release_ok'] and o['delivered_ok'] and not o['temperature_high_after_t0']
        for o in outcome.values())
    full=result.get('producer_completed') is True and result.get('native_process_exit_code')==0
    unchanged=all(sha(Path(k))==v for k,v in hashes.items())
    passed=bool(full and all(transport.values()) and receipt_ok and balances_ok and reference_ok and protection['protection_logic_passed'] and recipe_ok and unchanged)
    report={'recipe_gate_passed':passed,'complete':full,'transport':transport,'bool_init_t0_mismatches':bool_init,'receipts_passed':receipt_ok,
        'transactions':len(tx),'balances':balances,'balances_passed':balances_ok,'reference_maxima':maxima,'reference_passed':reference_ok,
        'protection_violations':protection['protection_violation_count'],'protection_trip_rows':protection['protection_trip_rows'],
        'recipe_outcome':outcome,'recipe_outcome_passed':recipe_ok,'run_end_s':live[-1]['time'],
        'scope':'Closed-loop synthetic recipe batch on the native jacketed line; not CIP, repeated production, filling or G0-G7 admission',
        'whole_testbed_qualified':False,'input_sha256':hashes,'inputs_unchanged':unchanged}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=str)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='input_sha256'},indent=2,default=str))


if __name__=='__main__':main()

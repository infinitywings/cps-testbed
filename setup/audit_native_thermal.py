"""Independent audit of a jacketed-reactor thermal gate (CPSWetThermal) against its offline reference; runs no model."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from setup.audit_native_line_readback import indexed,load
from sim.materialflow.line_channels import UTILITY_FIELDS,schedule_updates,thermal_line_spec

LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}
CONTACT_G=600.  # CPSProcess.WetContact default (W/K at full wetting)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--schedule',default='thermal-heat');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    spec,hardware=thermal_line_spec(1);horizon,updates=schedule_updates(a.schedule,1);ticks=round(horizon*10)
    paths=[a.case/'result.json',a.case/'line_res.csv',a.case/'owner/native_res.csv']
    result=json.loads(paths[0].read_text());live=load(paths[1]);native=indexed(load(paths[2]),last=False)
    manifest=json.loads((a.reference/'manifest.json').read_text());refpath=a.reference/manifest['artifact'];paths.append(refpath)
    hashes={str(x):sha(x) for x in paths}
    ref=indexed([{(k.removeprefix('plant.') if k!='time' else k):v for k,v in r.items() if k=='time' or k.startswith('plant.')} for r in load(refpath)])
    fields=spec['read_channels']
    transport={'finite':all(math.isfinite(r[k]) for r in live for k in fields),'rows':len(live)==ticks+1,
        'public_native_same_phase':all(round(r['time']*10) in native and all(math.isclose(r[k],native[round(r['time']*10)][k],rel_tol=1e-12,abs_tol=1e-12)
            for k in fields) for r in live),'no_timestamp_relabel':all(abs(r['time']-i*.1)<1e-8 for i,r in enumerate(live))}
    # Balances: process nodes as in the line audit; utilities add source heat, pump work, ambient heat and boundary exchange.
    def totals(r):
        m=sum(r[n+'.mass'] for n in hardware['nodes']);tr=sum(r[n+'.tracerMass'] for n in hardware['nodes'])
        e=sum(r[n+'.energy'] for n in hardware['nodes'])+sum(r[c+'.storedEnergy'] for c in ['hot','cold'])
        w=sum(r[n+'.work'] for n in hardware['pumps'])+sum(r[n+'.mechanicalExchange'] for n in hardware['nodes'] if n not in hardware['pumps'])
        w+=sum(r[c+'.'+f] for c in ['hot','cold'] for f in ['sourceHeat','pumpWork','ambientHeat','mechanicalExchange'])
        return m,tr,e-w,r['hot.waterMass']+r['cold.waterMass']
    first=totals(live[0]);residual=[max(abs(totals(r)[k]-first[k]) for r in live) for k in range(4)]
    balances={'process_mass_kg':residual[0],'tracer_kg':residual[1],'declared_energy_J':residual[2],'utility_water_kg':residual[3]}
    balances_ok=residual[0]<=1e-5 and residual[1]<=1e-10 and residual[2]<=5 and residual[3]<=1e-5
    metrics={'mass_kg':[n+'.mass' for n in hardware['nodes']]+['hot.waterMass','cold.waterMass'],'tracer_kg':[n+'.tracerMass' for n in hardware['nodes']],
        'energy_J':[n+'.energy' for n in hardware['nodes']]+[f'{c}.{f}' for c in ['hot','cold'] for f in UTILITY_FIELDS if f not in ('waterMass','reservoirTemperature')],
        'pressure_Pa':['water.pressure','stock.pressure'],'flow_kg_s':['hot.branchFlow[1]','cold.branchFlow[1]'],
        'temperature_K':['reactorTemperature[1]','hot.reservoirTemperature','cold.reservoirTemperature','hot.wall[1].T','cold.wall[1].T']}
    last=indexed(live);common=set(range(ticks+1))&ref.keys()&last.keys()
    maxima={k:max(abs(last[t][n]-ref[t][n]) for t in common for n in names) for k,names in metrics.items()}
    applied=[v for k,v in spec['receipt'].items() if k not in ('epoch','time','reject_count')]
    maxima['applied_max_abs']=max(abs(last[t][n]-ref[t][n]) for t in common-set(updates) for n in applied)
    maxima['heat_W_report_only']=max(abs(last[t][n]-ref[t][n]) for t in common for n in ['hot.heatToLoad[1]','cold.heatToLoad[1]'])
    reference_ok=len(common)==ticks+1 and maxima['applied_max_abs']==0 and all(maxima[k]<=v for k,v in LIMITS.items()) and sha(refpath)==manifest['artifact_sha256']
    receipts=result.get('transactions',{})
    receipt_ok=len(receipts)==len(updates) and all(t['status']=='consumed' and t['payload_matches'] and abs(t['receipt']['consumed_at_s']-tick*.1)<1e-8
        for tick,t in zip(sorted(updates),receipts.values()))
    # Wiring law: delivered heat equals the declared wetted contact law on the logged wall and reactor temperatures.
    law=max(abs(r[f'{c}.heatToLoad[1]']-CONTACT_G*r['jacketWetted[1]']*(r[f'{c}.wall[1].T']-r['reactorTemperature[1]']))/max(1.,abs(r[f'{c}.heatToLoad[1]']))
        for r in live for c in ['hot','cold'])
    wet=max(abs(r['jacketWetted[1]']-min(1,max(0,r['line[1].reactor.level']/.8))) for r in live)
    at=lambda s:min(live,key=lambda r:abs(r['time']-s))
    T5,T305,Tend=at(5)['reactorTemperature[1]'],at(305)['reactorTemperature[1]'],live[-1]['reactorTemperature[1]']
    heated=T305-T5;cooled=T305-Tend;trip=any(r['line[1].temperatureHigh'] for r in live)
    plausible={'heated_K':heated,'cooled_K':cooled,'heated_ge_10K':heated>=10,'cooled_ge_5K':cooled>=5,'temperature_high_never':not trip,
        'contact_law_max_rel':law,'contact_law_ok':law<=1e-6,'wetted_fraction_max_abs':wet,'wetted_ok':wet<=1e-9,
        'hot_reservoir_max_K':max(r['hot.reservoirTemperature'] for r in live),'cold_reservoir_min_K':min(r['cold.reservoirTemperature'] for r in live)}
    # Report only: lumped check of the reactor heat-up against the heat actually delivered.
    q=at(305)['hot.deliveredHeat[1]']-at(5)['hot.deliveredHeat[1]'];m=at(5)['line[1].reactor.mass']
    plausible['report_only_delivered_heat_J']=q;plausible['report_only_apparent_cp_J_kgK']=q/(m*heated) if heated else None
    full=result.get('producer_completed') is True and result.get('native_process_exit_code')==0 and transport['rows']
    passed=bool(full and all(transport.values()) and receipt_ok and balances_ok and reference_ok and plausible['heated_ge_10K'] and plausible['cooled_ge_5K']
        and plausible['temperature_high_never'] and plausible['contact_law_ok'] and plausible['wetted_ok'])
    unchanged=all(sha(Path(k))==v for k,v in hashes.items())
    report={'thermal_gate_passed':passed and unchanged,'complete':full,'transport':transport,'receipts_passed':receipt_ok,'balances':balances,
        'balances_passed':balances_ok,'reference_maxima':maxima,'reference_passed':reference_ok,'plausibility':plausible,
        'scope':'Open-loop jacketed-reactor heat/cool hardware gate (B1); not a regulated recipe hold, CIP or G0-G7 admission',
        'whole_testbed_qualified':False,'input_sha256':hashes,'inputs_unchanged':unchanged}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='input_sha256'},indent=2))


if __name__=='__main__':main()

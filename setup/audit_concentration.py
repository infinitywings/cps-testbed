"""Offline phase balances and property reconstruction independent of the FMU implementation."""
import argparse
import json
from pathlib import Path
import numpy as np
from iapws import IAPWS97


def rows(path):return [json.loads(x) for x in path.read_text().splitlines()]


def reference_properties():
    # IAPWS R7-97(2012), Tables35/36, printed pages34/36; MPa and K.
    temperatures=[(.1,372.755919),(1.,453.035632),(10.,584.149488)]
    pressures=[(300.,.00353658941),(500.,2.63889776),(600.,12.3443146)]
    checks={'table36':max(abs(IAPWS97(P=p,x=0).T-t) for p,t in temperatures)<1e-6,
            'table35':max(abs(IAPWS97(T=t,x=0).P-p)/p for t,p in pressures)<1e-8}
    checks={k:bool(v) for k,v in checks.items()}
    return {'passed':all(checks.values()),'checks':checks,
            'source':'https://iapws.org/technical-guidance/release/IF97-Rev.download','implementation':'iapws1.5.5'}


def audit_run(path,c,expect_product=False):
    result=json.loads((path/'result.json').read_text());summary=result['summary']
    manifest=json.loads((path/'manifest.json').read_text());spec=manifest['phase_parameters']
    trace=rows(path/'trace.jsonl');maximum={k:0. for k in ('mass','energy','tracer','collector','property_t','property_m','property_e')}
    valid=True
    for row in trace:
        p=row['physical'];ref_m=ref_e=0.
        for vessel,pressure,temperature,volume in [('evaporator','phaseP','phaseT','phaseEvapVL'),('condenser','phaseCondP','phaseCondT','phaseCondVL')]:
            total=spec[f'concentration.{vessel}.V_t'];metal=spec[f'concentration.{vessel}.m_D'];cp=spec[f'concentration.{vessel}.cp_D']
            valid &= c['pressure_domain_pa'][0]<=p[pressure]<=c['pressure_domain_pa'][1] and c['volume_margin_m3']<p[volume]<total-c['volume_margin_m3']
            liquid=IAPWS97(P=p[pressure]/1e6,x=0);vapour=IAPWS97(P=p[pressure]/1e6,x=1)
            ml=liquid.rho*p[volume];mv=vapour.rho*(total-p[volume])
            ref_m+=ml+mv;ref_e+=1000*(ml*liquid.u+mv*vapour.u)+metal*cp*(liquid.T-273.15)
            maximum['property_t']=max(maximum['property_t'],abs(liquid.T-p[temperature]))
        maximum['property_m']=max(maximum['property_m'],abs(ref_m-p['phaseM']))
        maximum['property_e']=max(maximum['property_e'],abs(ref_e-p['phaseE']))
        maximum['mass']=max(maximum['mass'],abs(p['phaseM']-spec['initial_total_mass_kg']-p['waterCumOutM[3]']+p['phaseProductM']))
        maximum['energy']=max(maximum['energy'],abs(p['phaseE']-spec['initial_energy_j']-p['waterCumOutE[3]']-
            p['hotCumHeat[3]']-p['coldCumHeat[3]']-p['phasePumpWork']+p['phaseProductE']))
        maximum['tracer']=max(maximum['tracer'],abs(p['phaseTracer']+p['phaseProductTracer']-spec['initial_tracer_kg']))
        maximum['collector']=max(maximum['collector'],abs(p['phaseCondM']-spec['initial_cond_total_mass_kg']-p['phaseSteamM']))
    physical=json.loads((path/'final_state.json').read_text());p=physical['modelica'];b=summary['balance']
    inventory=sum((np.array(x).sum(axis=0)[:3] for x in physical['lines'].values()),start=np.array(physical['downstream'])[:3])
    inventory += [p['waterMass']+p['hotM']+p['coldM']+p['phaseM'],0,p['waterE']+p['hotE']+p['coldE']+p['phaseE']]
    expected=np.array(b['initial'])+np.array(b['incoming'])-np.array(b['outgoing']);expected[2]+=b['modelica_boundary_j']+b['process_ambient_j']
    checks={'completed':result['completed'],'domain':bool(valid),
        'factory_balance':all(r['relative_balance'][0]<=c['factory_relative_mass_max'] and r['relative_balance'][2]<=c['factory_relative_energy_max'] for r in trace),
        'independent_factory_inventory':bool(np.allclose(inventory,b['inventory'],rtol=0,atol=1e-6)),
        'independent_factory_residual':bool(np.allclose(inventory-expected,b['residual'],rtol=0,atol=1e-6)),
        'phase_mass':maximum['mass']<=c['phase_mass_residual_kg_max'],
        'phase_energy':maximum['energy']<=c['phase_energy_residual_j_max'],
        'tracer':maximum['tracer']<=c['tracer_residual_kg_max'],
        'collector':maximum['collector']<=c['collector_mass_residual_kg_max'],
        'independent_saturation':maximum['property_t']<=c['property_temperature_k_max'],
        'independent_properties_mass':maximum['property_m']<=c['property_mass_kg_max'],
        'independent_properties_energy':maximum['property_e']<=c['property_energy_j_max'],
        'custody':summary['custody_valid'],'main_products_good':summary['rejected_kg']<1e-6}
    q=summary['concentration']
    if expect_product:
        checks.update(sequence_complete=q['phase']=='COMPLETE',
            concentrate_product=c['product_mass_kg_min']<=q['product_kg']<=c['product_mass_kg_max'],
            concentration_quality=q['product_tracer_fraction'] is not None and c['product_tracer_fraction_min']<=q['product_tracer_fraction']<=c['product_tracer_fraction_max'],
            condensate_collected=q['condensate_liquid_gain_kg']>=c['condensate_gain_kg_min'],
            product_pump_work=p['phasePumpWork']>0)
    checks={k:bool(v) for k,v in checks.items()};maximum={k:float(v) for k,v in maximum.items()}
    return {'passed':all(checks.values()),'checks':checks,'maximum_errors':maximum,'concentration':q,
            'main_shipped_kg':summary['shipped_kg'],'wall_s':result['wall_s']}


def first_heat(path):
    events=json.loads((path/'B_transitions.json').read_text())
    return next(e['time_s'] for e in events if e['machine']=='b' and e['to']=='HOLD')-next(e['time_s'] for e in events if e['machine']=='b' and e['to']=='HEAT')


def final_audit(study, output_name='audit.json'):
    if Path(output_name).name!=output_name or not output_name.endswith('.json'):
        raise ValueError('Audit output must be a JSON basename')
    plan=json.loads((study/'plan.json').read_text());c=plan['criteria'];reference=reference_properties()
    runs={r['id']:audit_run(study/r['id'],c,r['id'] in ('active','refinement','cooling_loss')) for r in plan['runs']}
    traces={name:{r['time_s']:r for r in rows(study/name/'trace.jsonl')} for name in runs}
    active=traces['active'];inactive=traces['inactive'];loss=traces['cooling_loss']
    prefix=max(abs(active[t]['physical'][k]-inactive[t]['physical'][k]) for t in active if t<400 for k in active[t]['physical'])
    cold_delta=max(active[t]['cold_c']-inactive[t]['cold_c'] for t in active)
    cond_delta=max(loss[t]['physical']['phaseCondP']-active[t]['physical']['phaseCondP'] for t in loss if 1000<=t<=1600)
    phase_events=[runs[n]['concentration']['transitions'] for n in ('active','refinement')]
    same=[(e['from'],e['to']) for e in phase_events[0]]==[(e['from'],e['to']) for e in phase_events[1]]
    event_delta=max((abs(a['time_s']-b['time_s']) for a,b in zip(*phase_events)),default=float('inf')) if same else float('inf')
    product_delta=abs(active[3600.]['physical']['phaseProductM']-traces['refinement'][3600.]['physical']['phaseProductM'])
    delay=first_heat(study/'active')-first_heat(study/'inactive')
    checks={'property_reference_tables':reference['passed'],'all_run_audits':all(r['passed'] for r in runs.values()),
        'matched_prefix':prefix<=c['prefix_abs_max'],'shared_heating_effect':delay>=c['shared_B_heat_delay_s_min'],
        'shared_cooling_effect':cold_delta>=c['shared_cold_temperature_delta_k_min'],
        'condenser_backpressure':cond_delta>=c['cooling_loss_cond_pressure_delta_pa_min'],
        'phase_refinement':event_delta<=c['refinement_phase_event_s_max'] and product_delta<=c['refinement_product_kg_max'],
        'no_heat_negative':runs['zero_heat']['concentration']['product_kg']<=c['zero_heat_product_kg_max'] and runs['zero_heat']['concentration']['steam_transferred_kg']<=c['zero_heat_steam_kg_max']}
    report={'passed':all(checks.values()),'checks':checks,'runs':runs,'reference':reference,
        'effects':{'prefix_abs_error':prefix,'B_heat_delay_s':delay,'max_cold_resource_delta_k':cold_delta,'max_condenser_pressure_delta_pa':cond_delta},
        'refinement':{'same_phase_sequence':same,'max_phase_time_delta_s':event_delta,'product_mass_delta_kg':product_delta},'scope':plan['scope']}
    (study/output_name).write_text(json.dumps(report,indent=2));return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);p.add_argument('--output-name',default='audit.json');a=p.parse_args();print(json.dumps(final_audit(a.study,a.output_name),indent=2))

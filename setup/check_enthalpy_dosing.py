"""Frozen finite source packets versus actual FMI inlet counters and stocks."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import traceback
from sim.materialflow.enthalpy_ports import EnthalpyDosing,LiquidInlet


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--fmu',type=Path,required=True);parser.add_argument('--build-manifest',type=Path,required=True);parser.add_argument('--plan',type=Path,default=Path('configs/design/upstream_enthalpy_ports_v2.json'));args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False);plan=json.loads(args.plan.read_text());build=json.loads(args.build_manifest.read_text());sha=hashlib.sha256(args.fmu.read_bytes()).hexdigest()
    if not build['passed'] or build['model']!=plan['model'] or build['artifact_sha256']!=sha:raise ValueError('Matching compiled enthalpy model required')
    root=Path(__file__).resolve().parents[1];sources=[Path(__file__),root/'sim/materialflow/enthalpy_ports.py',root/'sim/materialflow/wet_worker.py',root/'sim/processnet/model_exchange.py',root/'sim/processnet/fmi.py',root/'sim/processnet/state_domains.py',args.plan,args.build_manifest]
    hashes={}
    for source in sources:
        relative=source.resolve().relative_to(root).as_posix();hashes[relative]=hashlib.sha256(source.read_bytes()).hexdigest();target=args.output/'source'/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    reports=[]
    for dt in plan['communication_steps_s']:
        owner=None;report={'dt_s':dt,'passed':False};started=time.monotonic();source_packet=[0.,0.,0.];max_r=[0.,0.,0.];max_inlet=[0.,0.,0.];max_h_error=0.;positive=True
        try:
            owner=EnthalpyDosing(args.fmu,sha,dt);initial=owner.initial;total=round(plan['end_s']/dt)
            with (args.output/f'trace_{dt}.jsonl').open('x',encoding='utf-8') as stream:
                for k in range(total):
                    if time.monotonic()-started>plan['maximum_wall_s_per_case']:raise TimeoutError('Predeclared interface wall budget exhausted')
                    t=k*dt;flow=plan['incoming_kg_s'] if plan['incoming_interval_s'][0]<=t<plan['incoming_interval_s'][1] else 0.
                    opening=float(plan['valve_open_interval_s'][0]<=t<plan['valve_open_interval_s'][1]);inlet=LiquidInlet(flow,plan['incoming_specific_enthalpy_J_kg'],plan['incoming_passive_tracer_fraction'])
                    source_packet=[source_packet[0]+flow*dt,source_packet[1]+flow*inlet.passive_fraction*dt,source_packet[2]+flow*inlet.enthalpy_J_kg*dt]
                    current=owner.step({'A':opening,'B':opening},{'A':inlet,'B':inlet});stream.write(json.dumps({'source_cumulative_each_lane':source_packet,'snapshot':current},allow_nan=False)+'\n')
                    if abs(current['time']-(k+1)*dt)>1e-8:raise ValueError('Source/FMI clock divergence')
                    for L in ('A','B'):
                        lane=current[L];positive &= min(lane[n] for n in ('bufferMass','hoseMass','cupMass'))>0
                        for j,(stored,outgoing,incoming,work) in enumerate((('storedMass','outletMass','inletMass',None),('storedTracer','outletTracer','inletTracer',None),('storedEnergy','outletEnergy','inletEnergy','mechanicalExchange'))):
                            max_r[j]=max(max_r[j],abs(lane[stored]+lane[outgoing]-lane[incoming]-initial[L][stored]-(lane[work] if work else 0.)))
                            max_inlet[j]=max(max_inlet[j],abs(lane[incoming]-source_packet[j]))
                        if flow:max_h_error=max(max_h_error,abs(lane['receivingInletEnthalpy']-inlet.enthalpy_J_kg))
            checks={'mass':max_r[0]<=plan['mass_residual_tolerance_kg'],'physical_tracer':max_r[1]<=plan['tracer_residual_tolerance_kg'],'declared_energy':max_r[2]<=plan['energy_residual_tolerance_J'],
                    'actual_inlet_mass_equals_source':max_inlet[0]<=plan['mass_residual_tolerance_kg'],
                    'actual_inlet_tracer_equals_source':max_inlet[1]<=plan['maximum_inlet_tracer_packet_difference_kg'],
                    'actual_inlet_energy_equals_source':max_inlet[2]<=plan['maximum_inlet_energy_packet_difference_J'],
                    'actual_port_enthalpy_equals_supplied':max_h_error<=plan['maximum_roundtrip_enthalpy_error_J_kg'],'positive_finite_stocks':positive}
            report.update(passed=all(checks.values()),checks=checks,initial=initial,final=current,source_cumulative_each_lane=source_packet,maximum_residuals_kg_kg_J=max_r,maximum_inlet_packet_errors_kg_kg_J=max_inlet,maximum_actual_inlet_enthalpy_error_J_kg=max_h_error)
        except Exception as exc:report.update(error=repr(exc),traceback=traceback.format_exc())
        finally:
            if owner:owner.close()
            report['wall_s']=time.monotonic()-started;(args.output/f'result_{dt}.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8');reports.append(report)
    difference={L:max(abs(a['final'][L]['outletMass']-b['final'][L]['outletMass']) for a in reports for b in reports) if all('final' in r for r in reports) else None for L in ('A','B')}
    result={'passed':all(r['passed'] for r in reports) and all(v is not None and v<=plan['maximum_step_difference_outlet_kg'] for v in difference.values()),'runs':reports,'outlet_step_difference_kg':difference,'fmu_sha256':sha,'source_sha256':hashes,'plan':plan,'whole_testbed_qualified':False,'scope':'Conservative enthalpy boundary with prescribed finite source fixture only; no native/upstream process qualification.'}
    (args.output/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8');print(json.dumps({'passed':result['passed'],'runs':[{k:v for k,v in r.items() if k not in ('initial','final','traceback')} for r in reports],'step_difference_kg':difference},indent=2),flush=True);raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':main()

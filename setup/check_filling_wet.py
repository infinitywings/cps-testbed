"""Predeclared dosing conservation, finite-tail and communication-step checks."""
import argparse
import hashlib
import json
from pathlib import Path
import traceback
import time
from sim.materialflow.wet_worker import WetDosing


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--plan',type=Path,default=Path('configs/design/filling_commissioning_v1.json'))
    p.add_argument('--dilution',action='store_true')
    p.add_argument('--include-coupling',action='store_true')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    plan=json.loads(a.plan.read_text());reports=[]
    snapshot_name=a.plan.name+'.snapshot';(a.output/snapshot_name).write_bytes(a.plan.read_bytes())
    for path in [Path(__file__),Path('sim/materialflow/wet_worker.py'),Path('sim/processnet/model_exchange.py')]:
        (a.output/(path.name+'.snapshot')).write_bytes(path.read_bytes())
    steps=list(plan['fmi_reference_steps_s'])
    if a.include_coupling and plan['coupling_period_s'] not in steps:steps.append(plan['coupling_period_s'])
    for dt in steps:
        wet=None;rows=[];report={'dt_s':dt,'passed':False}
        try:
            started=time.monotonic();wet=WetDosing(plan['fmu'],plan['fmu_sha256'],dt);initial=wet.initial;max_r=[0.,0.,0.];at_close=None
            for tick in range(round(plan['fmi_reference_end_s']/dt)):
                if time.monotonic()-started>plan.get('maximum_wet_check_wall_s_per_run',180):raise TimeoutError('Declared wet-check wall bound; physical outcome inconclusive')
                command=float(plan['fmi_reference_open_interval_s'][0]<=tick*dt<plan['fmi_reference_open_interval_s'][1])
                incoming={L:{'kg_s':.02,'temperature_K':303.15,'fraction':0.} for L in ('A','B')} if a.dilution and 5<=tick*dt<10 else None
                row=wet.step({'A':command,'B':command},incoming);rows.append(row)
                if abs(row['time']-20)<1e-7:at_close=row
                for L in ('A','B'):
                    for j,(stock,outflow,inflow,extra) in enumerate([
                        ('storedMass','outletMass','inletMass',None),('storedTracer','outletTracer','inletTracer',None),
                        ('storedEnergy','outletEnergy','inletEnergy','mechanicalExchange')]):
                        residual=row[L][stock]+row[L][outflow]-row[L][inflow]-initial[L][stock]-(row[L][extra] if extra else 0)
                        max_r[j]=max(max_r[j],abs(residual))
                if tick%20==0:(a.output/'progress.json').write_text(json.dumps({'dt_s':dt,'sim_s':row['time'],'events':row.get('solver_events'),'wall_s':time.monotonic()-started}))
            final=rows[-1];tail={L:final[L]['outletMass']-at_close[L]['outletMass'] for L in ('A','B')}
            checks={'mass':max_r[0]<plan['mass_residual_tolerance_kg'],'tracer':max_r[1]<plan['tracer_residual_tolerance_kg'],
                'declared_energy':max_r[2]<plan['energy_residual_tolerance_J'],
                'finite_positive_stocks':all(min(r[L][n] for r in rows)>0 for L in ('A','B') for n in ('bufferMass','hoseMass','cupMass')),
                'valve_tail_exists':min(tail.values())>plan['minimum_tail_after_close_kg']}
            if a.dilution:
                checks['finite_inlet_mass']=all(abs(final[L]['inletMass']-.1)<plan['mass_residual_tolerance_kg'] for L in ('A','B'))
                checks['dilution_changes_outlet']=all(final[L]['nozzleFraction']<.999*initial[L]['nozzleFraction'] for L in ('A','B'))
            report.update(passed=all(checks.values()),checks=checks,wall_s=time.monotonic()-started,maximum_residuals_kg_kg_J=max_r,tail_after_close_kg=tail,initial=initial,final=final)
        except Exception as exc:report.update(error=repr(exc),traceback=traceback.format_exc())
        finally:
            if wet:wet.close()
            (a.output/f'trace_{dt}.json').write_text(json.dumps(rows,allow_nan=False))
            reports.append(report)
    differences={L:max(abs(a['final'][L]['outletMass']-b['final'][L]['outletMass']) for a in reports for b in reports) if all('final' in r for r in reports) else None for L in ('A','B')}
    passed=all(r['passed'] for r in reports) and all(v is not None and v<plan['fmi_reference_step_difference_kg'] for v in differences.values())
    result={'passed':passed,'runs':reports,'communication_steps_s':steps,'input_profile':'finite_carrier_dilution5..10s' if a.dilution else 'no_inlet',
        'step_difference_kg':differences,'plan_snapshot':snapshot_name,'plan_sha256':hashlib.sha256(a.plan.read_bytes()).hexdigest(),'whole_testbed_qualified':False}
    (a.output/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));raise SystemExit(0 if passed else 1)


if __name__=='__main__':main()

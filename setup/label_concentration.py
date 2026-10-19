"""Separate cause, view-specific effects and functional recovery for the cooling-loss pair."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.processnet.experiment import EffectTracker


def main():
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);a=p.parse_args();study=a.study.resolve()
    read=lambda path:[json.loads(x) for x in path.read_text().splitlines()]
    baseline={r['time_s']:r for r in read(study/'active/trace.jsonl')};changed=read(study/'cooling_loss/trace.jsonl')
    out=study/'causal_labels_v2';out.mkdir(exist_ok=False)
    shutil.copyfile(Path(__file__),out/'label_source.py')
    protocol={'scope':'Secondary label analysis of the frozen pair; not a detector evaluation or nominal-throughput recovery claim.',
        'cause_start_s':1000,'cause_end_s':1600,'telemetry_period_s':1,'resource_dwell_s':60,'module_function_dwell_s':120,
        'visibility_thresholds':{'temperature_k':.2,'pressure_pa':1000,'level_m':.005},
        'resource_function':'CONCENTRATE: evaporator18–22kPa and condenser at least1kPa lower. READY/DRAIN/COMPLETE: evaporator15–30kPa and condenser at least1kPa lower. No phase trip.',
        'module_function':'COMPLETE with >=1kg product at1.95–2.2ppm. This is successful batch completion, not restored throughput.',
        'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (out/'protocol.json').write_text(json.dumps(protocol,indent=2))
    tracker=EffectTracker(60,120);tracker.update(0,False,False,False,True,False)
    first_pressure=None;prefix=0.
    with (out/'labels.jsonl').open('w') as stream:
        for row in changed:
            t=row['time_s'];base=baseline[t];physical=row['physical'];reference=base['physical'];mode=row['concentration']['phase']
            if t<1000:prefix=max(prefix,max(abs(physical[k]-reference[k]) for k in physical))
            visible=any(abs(row['attacker_view'][k]-base['attacker_view'][k])>(1000 if k=='waterP' else .005 if k=='waterLevel' else .2) for k in row['attacker_view'])
            pressure_visible=abs(physical['phaseCondP']-reference['phaseCondP'])>1000
            if t>=1000 and pressure_visible and first_pressure is None:first_pressure=t
            band=(18000,22000) if mode=='CONCENTRATE' else (15000,30000)
            safe=not row['concentration']['protection']['latched']
            resource=band[0]<=physical['phaseP']<=band[1] and physical['phaseCondP']<physical['phaseP']-1000 and safe
            product=physical['phaseProductM'];quality=physical['phaseProductTracer']/product if product>1e-12 else 0.
            restored=mode=='COMPLETE' and product>=1. and 1.95e-6<=quality<=2.2e-6
            violation=physical['phaseP']>40000 or physical['phaseLiquidM']<.2
            label=tracker.update(t,1000<=t<1600,visible,violation,resource,restored)
            label['module_function_recovery_pending']=label.pop('production_recovery_pending')
            stream.write(json.dumps({'time_s':t,**label,'observable_on_condenser_pressure_channel':pressure_visible,
                                     'phase':mode,'module_function_restored':restored})+'\n')
    summary=tracker.summary();summary['module_function_recovered']=summary.pop('production_recovered')
    summary['module_function_recovery_censored']=summary.pop('production_recovery_censored')
    summary.update(first_observable_on_condenser_pressure=first_pressure,
        first_observable_with_augmented_view=min(t for t in (summary['first_observable'],first_pressure) if t is not None),prefix_abs_error=prefix,
        physical_violation_scope='Evaporator high-pressure/low-liquid limits; process delay is separate.',
        scope=protocol['scope'])
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))


if __name__=='__main__':main()

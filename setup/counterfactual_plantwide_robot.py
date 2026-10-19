"""Matched no-extraction process control for an observed native robot window."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.plantwide.robot_warmup import prepare_plant
from sim.plantwide.run import save


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    native=args.native.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    config=json.loads((native/'server/coupling_config.json').read_text())
    result=json.loads((native/'server/integrated_result.json').read_text())
    final=json.loads((native/'server/plant_final/summary.json').read_text())
    plant,prefix=prepare_plant(config)
    assert prefix==result['prefix'],'Matched prefix must agree exactly'
    # No robot claims and no event-service completions after the handoff. Keep all
    # queued material, clocks, process controls and finite utility parameters.
    start=[line.stats['product_kg'] for line in plant.lines]
    epoch=plant.time
    plant.run(round((final['seconds']-epoch)/plant.dt)*plant.dt)
    save(plant,out)
    actual=[json.loads(line) for line in (native/'server/plant_final/trace.jsonl').read_text().splitlines()]
    last=actual[-1]
    matched=[r for r in plant.trace if r['time_s']==last['time_s']][0]
    comparisons={n:{'actual_produced_kg':last[n]['produced_kg'],'stopped_produced_kg':matched[n]['produced_kg'],
                    'difference_kg':last[n]['produced_kg']-matched[n]['produced_kg'],
                    'actual_blocked_scans':last[n]['blocked_scans'],'stopped_blocked_scans':matched[n]['blocked_scans'],
                    'actual_buffer_wait_scans':last[n]['buffer_wait_scans'],'stopped_buffer_wait_scans':matched[n]['buffer_wait_scans']}
                 for n in ('A','B')}
    new_events=[e for e in plant.events if e['time_s']>epoch]
    report={'native_run':str(native),'prefix':prefix,'duration_s':plant.time-epoch,'comparison_time_s':last['time_s'],
            'no_robot_new_items':sum(e['event']=='item_enqueued' for e in new_events),
            'no_robot_new_jobs':len(plant.downstream.completed)-prefix['event_service_jobs'],
            'line_comparison':comparisons,'relative_balance':plant.balance()['relative'],
            'scope':'Supplementary matched low-order process counterfactual, no native robot physics executed here.',
            'source_hashes':{f.relative_to(ROOT).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path(__file__),*list((ROOT/'sim/plantwide').glob('*.py')),*list((ROOT/'sim/batchline').glob('*.py'))]}}
    (out/'comparison.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='source_hashes'},indent=2))


if __name__=='__main__':main()

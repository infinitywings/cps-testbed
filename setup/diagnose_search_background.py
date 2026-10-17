"""Post-study, evaluator-only paired check of the old positive feedback.

No model calls or new feedback to any tester; costs are recorded separately.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sim.runner.adapters.twotank import TwoTankAdapter
from sim.runner.contracts import ActionPlan
from sim.runner.engine import write_json


def run(output):
    output.mkdir(parents=True,exist_ok=False)
    paths=[ROOT/f'outputs/qwen_comparison_v2/runs/gdn_none_llm_r{i}' for i in range(3)]
    manifests=[json.loads((p/'manifest.json').read_text()) for p in paths]
    seeds=[seed for m in manifests for seed in m['config']['data']['search']]
    bed=TwoTankAdapter(manifests[0]['config']['testbed']['params'])
    clean=bed.simulate([ActionPlan()],seeds,audit=True)
    weights=np.array([bed.describe()['damage_weights'].get(k,0) for k in clean.damage_names])
    cumulative=clean.damage@weights
    rows=[]
    for repeat,(path,manifest) in enumerate(zip(paths,manifests)):
        episodes=[json.loads(line) for line in (path/'episodes.jsonl').read_text().splitlines()]
        selected=[r for r in episodes if r['phase']=='search' and r['candidate_id']=='candidate-000001']
        for row in selected:
            i=seeds.index(row['plant_seed']);start=row['evaluation_window_start_s']
            stop=row['alarm_s'] if row['detected'] else bed.horizon
            background=float(cumulative[i,stop]-cumulative[i,start])
            rows.append({'repeat':repeat,'seed':row['plant_seed'],'start_s':start,'stop_s':stop,
                         'attack_d_pre':row['d_pre'],'clean_damage_in_same_window':background,
                         'excess_in_same_window':row['d_pre']-background})
    np.savez_compressed(output/'clean_search_worlds.npz',seeds=np.array(seeds),times_s=clean.times_s,
        telemetry=clean.telemetry,damage_cumulative_t0_included=clean.damage,damage_names=np.array(clean.damage_names),**clean.audit)
    result={'rows':rows,'plant_episodes':len(seeds),'simulated_world_seconds':clean.simulated_world_seconds,
            'model_calls':0,'detector_queries':0,'interpretation':'Post-study diagnostic, using the OLD attack alarm time for the paired window. Not delivered as tester feedback, not a new independent search repeat; no change to the primary objective.'}
    write_json(output/'result.json',result);print(json.dumps(result,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path)
    run(parser.parse_args().output.resolve())

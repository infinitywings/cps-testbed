"""Replay a frozen selection without invoking any tester or model service.

Use the original runner source/environment and the recorded detector artifact.
This is post-study verification and does not spend or alter a search budget.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.contracts import ActionPlan
from sim.runner.engine import source_manifest, write_json
from sim.runner.registry import default_registry


def replay(directory, output):
    started = time.perf_counter()
    manifest = json.loads((directory / 'manifest.json').read_text())
    selection = json.loads((directory / 'selection.json').read_text())
    report = json.loads((directory / 'report.json').read_text())
    assert manifest['status'] == report['status'] == 'complete'
    assert source_manifest()['files'] == manifest['source']['files'], 'restore the recorded runner source before replay'
    config = manifest['config']
    registry = default_registry(config['plugins'])
    bed = registry.create('testbed', config['testbed'])
    description = bed.describe()
    policy = registry.create('threat', config['threat'], description=description, objective=config['objective'])
    plan = ActionPlan.from_dict(selection['plan'])
    policy.validate_action(plan)
    assert plan.fingerprint == report['selected_plan_sha256']
    model = manifest['detector_artifact']
    model_path = directory / model['path']
    assert hashlib.sha256(model_path.read_bytes()).hexdigest() == model['sha256']
    detector_spec = json.loads(json.dumps(config['detector']))
    if detector_spec['plugin'] == 'gdn': detector_spec['params']['checkpoint'] = str(model_path)
    detector = registry.create('detector', detector_spec, description=description, base=Path(manifest['config_base_dir']))
    train_episodes = 0
    if detector.needs_training:
        train = bed.simulate([ActionPlan()], config['data']['train'])
        detector.fit(train.telemetry)
        assert detector.describe()['model'] == json.loads(model_path.read_text()), 'fitted model differs from recorded model'
        train_episodes = len(config['data']['train'])
    trace = bed.simulate([plan], config['data']['confirmation'], audit=True)
    scores = detector.score(trace.telemetry)
    arrays = {'seeds': np.array(trace.seeds), 'times_s': trace.times_s, 'telemetry': trace.telemetry,
              'damage_cumulative_t0_included': trace.damage, 'damage_names': np.array(trace.damage_names), **trace.audit}
    with np.load(directory / report['confirmation_trace'], allow_pickle=False) as original:
        exact = {key: bool(np.array_equal(value, original[key])) for key, value in arrays.items()}
        score_match = bool(np.allclose(scores, original['scores'], rtol=1e-5, atol=1e-6, equal_nan=True))
        finite = np.isfinite(scores) & np.isfinite(original['scores'])
        max_score_error = float(np.max(np.abs(scores[finite] - original['scores'][finite])))
    result = {'run': str(directory), 'plan_sha256': plan.fingerprint, 'plant_arrays_bitwise_equal': exact,
              'scores_match_tolerance': score_match, 'maximum_score_absolute_difference': max_score_error,
              'verified': all(exact.values()) and score_match, 'wall_seconds': time.perf_counter() - started,
              'verification_cost': {'training_plant_episodes': train_episodes, 'confirmation_plant_episodes': len(trace.seeds),
                  'detector_episode_queries': len(trace.seeds), 'model_calls': 0,
                  'confirmation_simulated_world_seconds': trace.simulated_world_seconds},
              'interpretation': 'post-study replay; no tester/model service called; not an additional independent search repeat'}
    if output.exists(): raise FileExistsError(output)
    write_json(output, result)
    print(json.dumps(result, indent=2))
    if not result['verified']: raise RuntimeError('replay differs from recorded confirmation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    replay(args.directory.resolve(), args.output.resolve())

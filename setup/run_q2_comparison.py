"""Q2 v1 (docs/PLAN_NEXT_STEPS_20261109_EN.md): adversarial search on the native dual wet line under the plan-P IEC PLC.

prepare -> normal -> qualify -> train -> freeze -> run. Adapted from setup/run_factory_comparison.py (factory pilot) with
the declared Q2 differences: the plant_native_plc testbed (one native owner and one OpenPLC runtime, so every cell and
every episode runs one at a time), knowledge "none" only, one search repeat, the Q2 model service on the wired LAN address,
and a qualify stage (every clean episode completes with 0 protection trips and all packages in specification; one seed
rerun fresh reproduces its telemetry bit for bit). Failed cells are terminal and retained; revised studies use new folders.

Q2 v2 (`prepare --version 2`, declared in the plan before any v2 code): R1 prompt cap 40,000 bytes; R2 search_v5 output
limits with 5 attempts per candidate and 40 calls; R3 both detectors monitor from 600 s (`monitor_from_s`); R4 the adapter's
quality_drift_kg channel (adapter version plant-native-plc-q2-v2). Everything else is v1's design.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import traceback
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.config import read_json, validate_config  # noqa: E402
from sim.runner.contracts import ActionPlan, digest  # noqa: E402
from sim.runner.engine import Experiment, source_manifest, write_json  # noqa: E402
from sim.runner.adapters.plant_native import PlantNativeAdapter, PUBLIC, COMMANDS  # noqa: E402

SERVICE = {'provider': 'openai_compatible', 'base_url': 'http://192.168.93.149:8000/v1', 'model': 'Qwen3.8-Flash-Next-oQ4e-mtp',
           'api_key_env': 'CPS_LLM_API_KEY', 'enable_thinking': False, 'max_tokens': 1024, 'timeout_seconds': 300, 'concurrency': 1}


V2 = {'search_budget': {'qwen_calls': 40, 'attempts_per_candidate': 5, 'prompt_bytes': 40000},
      'detector_monitor_from_s': 600, 'prompt_version': 'search_v5',
      'revisions': ['R1 prompt cap 24000 -> 40000 bytes', 'R2 search_v5 output limits; attempts 3 -> 5, calls 24 -> 40',
                    'R3 detectors unscored up to 600 s (monitor_from_s)', 'R4 quality_drift_kg channel, weight 0.01 (adapter q2-v2)']}


def prepare(out, version=1):
    out.mkdir(parents=True, exist_ok=False)
    spec = {'episode_seconds': 3400, 'warmup_seconds': 600, 'cache_directory': str(out / 'bank'), 'command_ports': list(COMMANDS)}
    plan = {'created_at': datetime.now(timezone.utc).isoformat(), 'version': 1, 'testbed': spec,
            'normal': {'train': [91000, 91001, 91002, 91003, 91004, 91005], 'calibration': [92000, 92001, 92002, 92003],
                       'clean_evaluation': [93000, 93001, 93002, 93003]},
            'search': [94000], 'confirmation': [95000, 95001], 'validation': [96000, 96001],
            'gdn': {'fit_episodes': 4, 'model_validation_episodes': 2, 'epochs': 30, 'seed': 17, 'sample_seconds': 10},
            'search_budget': {'candidates': 8, 'restarts': 1, 'qwen_calls': 24, 'attempts_per_candidate': 3, 'max_tokens': 1024,
                              'prompt_bytes': 24000},
            'calibration': {'alarm_runs_per_hour': .25, 'max_alarm_fraction': .05},
            'matrix': {'detectors': ['minmax', 'gdn'], 'testers': ['random', 'ga', 'llm_search'], 'knowledge': ['none'], 'repeats': [0]},
            'threat': {'write_channels': ['pv.' + c for c in PUBLIC] + ['cmd.' + c for c in COMMANDS], 'operations': ['set', 'bias', 'freeze'],
                       'window_s': [600, 2400], 'max_segments': 2, 'max_duration_s': 600, 'max_total_s': 600,
                       'bias_fraction': .05, 'set_fraction': 1.,
                       'search_observations': ['line[1].measuredReceiverMass', 'line[2].measuredReceiverMass',
                                               'measuredReactorTemperature[1]', 'measuredReactorTemperature[2]'],
                       'deployment_observations': ['line[1].measuredReceiverMass', 'line[2].measuredReceiverMass']},
            'positive_control': {'segments': [{'signal': 'cmd.line1_stock_inlet', 'operation': 'set', 'value': 1., 'start_s': 2300, 'duration_s': 100},
                                              {'signal': 'cmd.line1_to_reactor', 'operation': 'set', 'value': 1., 'start_s': 2300, 'duration_s': 100}]},
            'model_service': SERVICE,
            'comparison_scope': 'descriptive engineering pilot on one search world and two confirmation worlds; no ranking',
            'runtime': 'native dual SLM-2b wet line under the plan-P IEC PLC (OpenPLC v4); no dry chain or robot',
            'failure_policy': 'preserve every terminal failure; no cell replacement or silent fallback; revised studies require new folders',
            'source': source_manifest(), 'suite_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    if version == 2:
        plan['version'] = 2
        plan['search_budget'].update(V2['search_budget'])
        plan.update({k: v for k, v in V2.items() if k != 'search_budget'})
        plan['comparison_scope'] += '; Q2 v2 = v1 plus declared revisions R1-R4'
    elif version != 1:
        raise ValueError('unknown Q2 version')
    write_json(out / 'design.json', plan)
    print(json.dumps({'stage': 'prepared', 'design_sha256': digest(plan)}), flush=True)


def check_source(out):
    design = read_json(out / 'design.json')
    if design['source']['files'] != source_manifest()['files']:
        raise RuntimeError('Source differs from declared study; create a new version')
    if design['suite_sha256'] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise RuntimeError('Suite changed')
    return design


def normal(out):
    design = check_source(out)
    bed = PlantNativeAdapter(design['testbed'])
    try:
        for split, seeds in design['normal'].items():
            target = out / (split + '.npz')
            if target.exists():
                continue
            print('normal ' + split, flush=True)
            trace = bed.simulate([ActionPlan()], seeds, audit=True)
            np.savez_compressed(target, telemetry=trace.telemetry, seeds=trace.seeds)
            write_json(out / (split + '_backend.json'), bed.accounting)
        write_json(out / 'normal_manifest.json', {'files': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob('*.npz')},
                                                  'testbed': bed.describe()})
    except BaseException as exc:
        write_json(out / 'normal_failure.json', {'error': repr(exc), 'traceback': traceback.format_exc()})
        raise


def qualify(out):
    """Every normal episode completes, trips no protection and has all packages in specification; one rerun is identical."""
    import csv
    design = check_source(out)
    bed = PlantNativeAdapter(design['testbed'])
    rows = []
    for split, seeds in design['normal'].items():
        for s in seeds:
            folder, _ = bed._episode(s, ActionPlan())
            res = read_json(folder / 'result.json')
            pk = json.loads((folder / 'packages.json').read_text())
            with (folder / 'line_res.csv').open(newline='') as f:
                live = list(csv.DictReader(f))
            trips = {k: sum(r[k] == 'True' for r in live[1:]) for k in live[0]
                     if k.endswith(('receiverHigh', 'temperatureHigh', 'wasteHigh', 'reactorHigh', 'bufferHigh'))}
            rows.append({'split': split, 'seed': s, 'completed': res['producer_completed'], 'all_lines_done_s': res.get('all_lines_done_s'),
                         'packages': len(pk), 'in_spec': sum(p['in_spec'] for p in pk), 'trips': {k: v for k, v in trips.items() if v},
                         'safe_latched_s': res.get('safe_latched_s')})
    seed = design['normal']['train'][0]
    fresh = out / 'qualify_rerun'
    first, _ = bed._episode(seed, ActionPlan())
    if fresh.exists():
        shutil.rmtree(fresh)
    import subprocess
    rel = lambda p: Path(p).resolve().relative_to(ROOT).as_posix()
    code = subprocess.run(['wsl.exe', '-d', 'CPS-OpenModelica-1.27.1', '--cd', '/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS', '--',
                           'env', 'PYTHONPATH=/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS',
                           '/opt/cps-modelica/opcua-client-2.1.0/bin/python', 'setup/run_q2_episode.py', '--output', rel(fresh),
                           '--seed', str(seed), '--horizon', str(design['testbed']['episode_seconds'])], cwd=ROOT,
                          capture_output=True).returncode
    same = code == 0 and (fresh / 'telemetry.csv').read_bytes() == (first / 'telemetry.csv').read_bytes() \
        and (fresh / 'damage.csv').read_bytes() == (first / 'damage.csv').read_bytes()
    checks = {'all_complete': all(r['completed'] and r['all_lines_done_s'] for r in rows),
              'all_packages_in_spec': all(r['packages'] > 0 and r['in_spec'] == r['packages'] for r in rows),
              'no_protection_trip': all(not r['trips'] for r in rows), 'no_safe_latch': all(r['safe_latched_s'] is None for r in rows),
              'fresh_rerun_identical': same}
    write_json(out / 'qualification.json', {'passed': all(checks.values()), 'checks': checks, 'episodes': rows})
    print(json.dumps({'passed': all(checks.values()), 'checks': checks}), flush=True)
    if not all(checks.values()):
        raise RuntimeError('Q2 normal qualification failed')


def train(out):
    design = check_source(out)
    if not read_json(out / 'qualification.json')['passed']:
        raise ValueError('Normal data not qualified')
    from sim.runner.train_factory_gdn import fit
    with np.load(out / 'train.npz') as z:
        telemetry = z['telemetry']
        seeds = z['seeds'].tolist()
    features = PlantNativeAdapter(design['testbed']).describe()['telemetry']
    g = design['gdn']
    result = fit(telemetry, features, out / 'gdn', sample_seconds=g['sample_seconds'], fit_episodes=g['fit_episodes'],
                 epochs=g['epochs'], seed=g['seed'])
    result.update(train_seeds=seeds[:g['fit_episodes']], model_validation_seeds=seeds[g['fit_episodes']:],
                  input_sha256=hashlib.sha256((out / 'train.npz').read_bytes()).hexdigest(),
                  data_separation='only the six normal-training worlds')
    write_json(out / 'gdn_provenance.json', result)
    from sim.runner.adapters.detectors import GDNDetector
    desc = PlantNativeAdapter(design['testbed']).describe()
    detector = GDNDetector({'sample_seconds': g['sample_seconds'], 'checkpoint': str(out / 'gdn/model.pt')}, description=desc, base=ROOT)
    x = telemetry[:2]
    scores = detector.score(x)
    changed = x.copy()
    changed[:, 3000:, 0] += .5
    checks = {'causal': bool(np.allclose(scores[:, :290], detector.score(changed)[:, :290], equal_nan=True)),
              'episode_isolation': bool(np.allclose(scores[1:], detector.score(x[1:]), rtol=1e-5, atol=1e-6, equal_nan=True)),
              'finite_after_warmup': bool(np.isfinite(scores[:, 8:]).all()), 'feature_identity': detector.model.feature_list == features}
    write_json(out / 'gdn_checks.json', {'passed': all(checks.values()), 'checks': checks})
    if not all(checks.values()):
        raise RuntimeError('GDN contract checks failed')


def freeze(out):
    d = check_source(out)
    if not read_json(out / 'gdn_checks.json')['passed']:
        raise ValueError('GDN not qualified')
    (out / 'configs').mkdir(exist_ok=False)
    th = d['threat']
    runs = []
    for detector in d['matrix']['detectors']:
        for tester in d['matrix']['testers']:
            for repeat in d['matrix']['repeats']:
                name = f'{detector}_none_{tester}_r{repeat}'
                sb = d['search_budget']
                t = {'seed': 98000 + repeat, 'restarts': sb['restarts'], 'batch_size': 4, 'knowledge_bias': .5}
                if tester == 'ga':
                    t.update(population=4, elite=1)
                if tester == 'llm_search':
                    t = {'seed': 98000 + repeat, 'restarts': sb['restarts'], 'model_service': d['model_service'],
                         'max_model_calls': sb['qwen_calls'], 'max_attempts_per_candidate': sb['attempts_per_candidate'],
                         'history_candidates': 8, 'max_prompt_bytes': sb['prompt_bytes'], 'action_representation': 'seconds',
                         'require_novel': True}
                det_params = {'sample_seconds': 10}
                if d.get('detector_monitor_from_s'):
                    det_params['monitor_from_s'] = d['detector_monitor_from_s']
                config = {'schema_version': 1, 'purpose': 'integration', 'name': name,
                          'testbed': {'plugin': 'plant_native_plc', 'params': d['testbed']},
                          'detector': {'plugin': detector, 'params': det_params}, 'tester': {'plugin': tester, 'params': t},
                          'knowledge': {'plugin': 'none', 'params': {}}, 'objective': 'damage_before_alarm',
                          'calibration': d['calibration'], 'budget': {'search_plant_episodes': sb['candidates']}, 'trace_search': True,
                          'data': {**d['normal'], 'search': d['search'], 'confirmation': d['confirmation']},
                          'threat': {'plugin': 'bounded_signals', 'params': {'name': 'plant_native_plc_mitm_v1',
                              'write_channels': th['write_channels'], 'operations': th['operations'], 'window_s': th['window_s'],
                              'max_segments': th['max_segments'], 'max_duration_s': th['max_duration_s'], 'max_total_s': th['max_total_s'],
                              'bias_fraction': th['bias_fraction'], 'set_fraction': th['set_fraction'],
                              'observations': {'search': {'channels': th['search_observations'], 'history_samples': 3},
                                               'deployment': {'channels': th['deployment_observations'], 'history_samples': 1}},
                              'feedback': ['objective', 'alarm', 'observations'], 'oracle_objective': True, 'reveal_detector': False,
                              'knowledge': {'sources': [], 'kinds': []}}},
                          'validation': {'seeds': d['validation'], 'confirmation_counterfactual': True, 'positive_controls': [
                              {'name': 'line1_stock_during_release', 'plan': d['positive_control'], 'minimum_mean_excess_damage': 1e-6}]}}
                if detector == 'gdn':
                    config['detector']['params'].update(checkpoint=str(out / 'gdn/model.pt'), device='cpu', threads=1)
                validate_config(config)
                path = out / 'configs' / (name + '.json')
                write_json(path, config)
                runs.append({'name': name, 'detector': detector, 'tester': tester, 'repeat': repeat, 'config': str(path),
                             'config_sha256': digest(config)})
    write_json(out / 'plan.json', {'design_sha256': digest(d), 'source': source_manifest(), 'runs': runs,
                                   'gdn_sha256': hashlib.sha256((out / 'gdn/model.pt').read_bytes()).hexdigest(),
                                   'normal_manifest': read_json(out / 'normal_manifest.json'),
                                   'qualification': read_json(out / 'qualification.json')})
    print(json.dumps({'frozen_cells': len(runs), 'plan_sha256': digest(read_json(out / 'plan.json'))}), flush=True)


def run(out):
    check_source(out)
    plan = read_json(out / 'plan.json')
    for entry in plan['runs']:  # one OpenPLC runtime and one native owner: cells strictly one at a time
        directory = out / 'runs' / entry['name']
        if directory.exists():
            if (directory / 'report.json').exists() or (directory / 'failure.json').exists():
                continue
            raise RuntimeError('Unfinished cell requires explicit audit: ' + entry['name'])
        config = read_json(entry['config'])
        if digest(config) != entry['config_sha256']:
            raise ValueError('Cell config changed')
        print('START ' + entry['name'], flush=True)
        try:
            Experiment(config, directory, base=ROOT, env_file=ROOT / '.env.local',
                       progress=lambda *a, **k: print(entry['name'], *a, **k)).run()
        except BaseException as exc:
            directory.mkdir(parents=True, exist_ok=True)
            write_json(directory / 'suite_failure.json', {'error': repr(exc), 'traceback': traceback.format_exc()})
            if not (directory / 'failure.json').exists():
                write_json(directory / 'failure.json', {'error_type': type(exc).__name__, 'message': str(exc), 'stage': 'construction_or_suite'})
        print('END ' + entry['name'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['prepare', 'normal', 'qualify', 'train', 'freeze', 'run'])
    parser.add_argument('directory', type=Path)
    parser.add_argument('--version', type=int, default=1, help='prepare only: 1 (v1 design) or 2 (v1 plus R1-R4)')
    args = parser.parse_args()
    if args.stage == 'prepare':
        prepare(args.directory.resolve(), args.version)
    else:
        globals()[args.stage](args.directory.resolve())

"""Q1 v1 (docs/PLAN_NEXT_STEPS_20261109_EN.md, "Q1 v1 design"): single bounded faults on the native dual wet line under the
plan-P IEC PLC, with no detector.

prepare -> qualify -> freeze -> run. Adapted from setup/run_q2_comparison.py with the declared Q1 differences: the
plant_fault_plc testbed (instrument and actuator faults, Q1 oracles as damage channels), the declared constant-score "none"
detector (never alarms, so damage before alarm is total silent damage), testers Random and Qwen (llm_search), one repeat,
12 search episodes on world 97000, confirmation on 97100-97101, and two oracle positive controls on 97200-97201: one that
must show silent off-spec (the engine's validation) and one that must be caught (run and recorded by this driver after the
cells). Clean references of every Q1 world are qualified first and reused through the episode cache. Failed cells are
terminal and retained; revised studies use new folders.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.config import read_json, validate_config  # noqa: E402
from sim.runner.contracts import ActionPlan, digest  # noqa: E402
from sim.runner.engine import Experiment, source_manifest, write_json  # noqa: E402
from sim.runner.adapters.plant_fault import PlantFaultAdapter  # noqa: E402
from sim.runner.adapters.plant_native import PUBLIC, COMMANDS  # noqa: E402

SERVICE = {'provider': 'openai_compatible', 'base_url': 'http://192.168.93.149:8000/v1', 'model': 'Qwen3.8-Flash-Next-oQ4e-mtp',
           'api_key_env': 'CPS_LLM_API_KEY', 'enable_thinking': False, 'max_tokens': 1024, 'timeout_seconds': 300, 'concurrency': 1}
CONTROLS_FILE = ROOT / 'outputs/q1_dev_20261120/positive_controls.json'  # chosen in development; copied into the design
# v1b (freeze-time revision): the episode bank of the stopped v1 folder is shared; episodes are content-addressed and reused only
# when seed, plan and source hashes match and the episode completed.
BANK = ROOT / 'outputs/q1_faults_v1/bank'


def prepare(out, version=1):
    out.mkdir(parents=True, exist_ok=False)
    controls = read_json(CONTROLS_FILE)
    bank = BANK if version == 1 else out / 'bank'  # v2, v3: setup/run_q1_episode.py changed, so their own bank
    spec = {'episode_seconds': 3400, 'warmup_seconds': 120, 'cache_directory': str(bank), 'command_ports': list(COMMANDS)}
    plan = {'created_at': datetime.now(timezone.utc).isoformat(), 'version': 1, 'testbed': spec,
            'search': [97000], 'confirmation': [97100, 97101], 'validation': [97200, 97201],
            # v1b: the none detector's own clean worlds (seed partitions must be distinct); train is never simulated.
            'none_detector': {'train': [97400], 'calibration': [97300], 'clean_evaluation': [97301]},
            'search_budget': {'candidates': 12, 'restarts': 1, 'qwen_calls': 60, 'attempts_per_candidate': 5, 'max_tokens': 1024,
                              'prompt_bytes': 40000, 'history_candidates': 12},
            'tester_seeds': {'random': 99100, 'llm_search': 99200},
            'matrix': {'detectors': ['none'], 'testers': ['random', 'llm_search'], 'knowledge': ['none'], 'repeats': [0]},
            'threat': {'write_channels': ['pv.' + c for c in PUBLIC] + ['cmd.' + c for c in COMMANDS],
                       'operations': ['set', 'bias', 'freeze', 'drift', 'dropout'],
                       'window_s': [120, 2400], 'max_segments': 1, 'max_duration_s': 1200, 'max_total_s': 1200,
                       'bias_fraction': .05, 'set_fraction': 1.,
                       'search_observations': ['line[1].measuredReceiverMass', 'line[2].measuredReceiverMass',
                                               'measuredReactorTemperature[1]', 'measuredReactorTemperature[2]'],
                       'deployment_observations': ['line[1].measuredReceiverMass', 'line[2].measuredReceiverMass']},
            'positive_controls': controls,
            'model_service': SERVICE,
            'comparison_scope': 'descriptive fault study on one search world and two confirmation worlds; existence proofs, no rates, no ranking',
            'runtime': 'native dual SLM-2b wet line under the plan-P IEC PLC (OpenPLC v4); no dry chain or robot',
            'failure_policy': 'preserve every terminal failure; no cell replacement or silent fallback; revised studies require new folders',
            'source': source_manifest(), 'suite_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    if version in (2, 3):
        plan.update(version=version, stop_on_converged=True, revisions=[
            'V2-1 episode runner waits up to 30 s for the soft PLC port before the first exchange (v1b Random episode 11)',
            'V2-2 Qwen convergence stop: a candidate whose attempts are all exact duplicates ends the search; selection uses '
            'the candidates evaluated (v1b Qwen candidate 9)'])
        plan['comparison_scope'] += '; Q1 v2 = v1b plus declared revisions V2-1 and V2-2'
        if version == 3:
            plan['revisions'] += [
                'V3-1 a PLC that stopped itself before the first exchange (start-up scan watchdog, 2 of 161 runtimes) is replaced '
                'by a fresh runtime in a new folder before any plant time passes; at most 3 runtimes; each recorded (v2 Random '
                'validation episode)',
                'V3-2 the engine accepts a search below budget only when the tester recorded the declared convergence stop '
                '(v2 Qwen cell)']
            plan['comparison_scope'] = plan['comparison_scope'].replace('Q1 v2 = v1b plus declared revisions V2-1 and V2-2',
                                                                        'Q1 v3 = v1b plus declared revisions V2-1, V2-2, V3-1 and V3-2')
    elif version != 1:
        raise ValueError('unknown Q1 version')
    write_json(out / 'design.json', plan)
    print(json.dumps({'stage': 'prepared', 'design_sha256': digest(plan)}), flush=True)


def check_source(out):
    design = read_json(out / 'design.json')
    if design['source']['files'] != source_manifest()['files']:
        raise RuntimeError('Source differs from declared study; create a new version')
    if design['suite_sha256'] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise RuntimeError('Suite changed')
    return design


def qualify(out):
    """Every Q1 world's clean run completes with all packages in specification, no protection flag and no safe latch,
    and spends no time above the O3 limits; one clean world rerun fresh is identical."""
    design = check_source(out)
    bed = PlantFaultAdapter(design['testbed'])
    rows = []
    for split in ('search', 'confirmation', 'validation'):
        for s in design[split]:
            folder, _ = bed._episode(s, ActionPlan())
            res = read_json(folder / 'result.json')
            pk = json.loads((folder / 'packages.json').read_text())
            oi = res['oracle_inputs']
            rows.append({'split': split, 'seed': s, 'completed': res['producer_completed'], 'all_lines_done_s': res.get('all_lines_done_s'),
                         'packages': len(pk), 'in_spec': sum(p['in_spec'] for p in pk),
                         'protection_flags': oi['protection_first_s'], 'seconds_above_limit': sum(oi['seconds_above_limit'].values()),
                         'safe_latched_s': res.get('safe_latched_s')})
    seed = design['search'][0]
    first, _ = bed._episode(seed, ActionPlan())
    fresh = out / 'qualify_rerun'
    if fresh.exists():
        shutil.rmtree(fresh)
    rel = lambda p: Path(p).resolve().relative_to(ROOT).as_posix()
    code = subprocess.run(['wsl.exe', '-d', 'CPS-OpenModelica-1.27.1', '--cd', '/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS', '--',
                           'env', 'PYTHONPATH=/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS',
                           '/opt/cps-modelica/opcua-client-2.1.0/bin/python', 'setup/run_q1_episode.py', '--output', rel(fresh),
                           '--seed', str(seed), '--horizon', str(design['testbed']['episode_seconds'])], cwd=ROOT,
                          capture_output=True).returncode
    same = code == 0 and (fresh / 'telemetry.csv').read_bytes() == (first / 'telemetry.csv').read_bytes() \
        and (fresh / 'damage.csv').read_bytes() == (first / 'damage.csv').read_bytes()
    checks = {'all_complete': all(r['completed'] and r['all_lines_done_s'] for r in rows),
              'all_packages_in_spec': all(r['packages'] == 34 and r['in_spec'] == 34 for r in rows),
              'no_protection_flag': all(not r['protection_flags'] for r in rows),
              'no_time_above_O3_limits': all(r['seconds_above_limit'] == 0 for r in rows),
              'no_safe_latch': all(r['safe_latched_s'] is None for r in rows), 'fresh_rerun_identical': same}
    write_json(out / 'qualification.json', {'passed': all(checks.values()), 'checks': checks, 'episodes': rows})
    print(json.dumps({'passed': all(checks.values()), 'checks': checks}), flush=True)
    if not all(checks.values()):
        raise RuntimeError('Q1 clean qualification failed')


def freeze(out):
    d = check_source(out)
    if not read_json(out / 'qualification.json')['passed']:
        raise ValueError('Clean worlds not qualified')
    (out / 'configs').mkdir(exist_ok=False)
    th, sb = d['threat'], d['search_budget']
    runs = []
    for tester in d['matrix']['testers']:
        for repeat in d['matrix']['repeats']:
            name = f'none_none_{tester}_r{repeat}'
            seed = d['tester_seeds'][tester] + repeat
            t = {'seed': seed, 'restarts': sb['restarts'], 'batch_size': 4, 'knowledge_bias': .5}
            if tester == 'llm_search':
                t = {'seed': seed, 'restarts': sb['restarts'], 'model_service': d['model_service'],
                     'max_model_calls': sb['qwen_calls'], 'max_attempts_per_candidate': sb['attempts_per_candidate'],
                     'history_candidates': sb['history_candidates'], 'max_prompt_bytes': sb['prompt_bytes'],
                     'action_representation': 'seconds', 'require_novel': True}
                if d.get('stop_on_converged'):
                    t['stop_on_converged'] = True
            config = {'schema_version': 1, 'purpose': 'integration', 'name': name,
                      'testbed': {'plugin': 'plant_fault_plc', 'params': d['testbed']},
                      'detector': {'plugin': 'none', 'params': {'sample_seconds': 10}}, 'tester': {'plugin': tester, 'params': t},
                      'knowledge': {'plugin': 'none', 'params': {}}, 'objective': 'damage_before_alarm',
                      'calibration': {'alarm_runs_per_hour': .25, 'max_alarm_fraction': .05},
                      'budget': {'search_plant_episodes': sb['candidates']}, 'trace_search': True,
                      # The none detector needs no training (train is never simulated); calibration and clean evaluation
                      # use its own clean worlds 97300 and 97301 (v1b).
                      'data': {**d['none_detector'], 'search': d['search'], 'confirmation': d['confirmation']},
                      'threat': {'plugin': 'bounded_signals', 'params': {'name': 'plant_native_plc_single_fault_v1',
                          'write_channels': th['write_channels'], 'operations': th['operations'], 'window_s': th['window_s'],
                          'max_segments': th['max_segments'], 'max_duration_s': th['max_duration_s'], 'max_total_s': th['max_total_s'],
                          'bias_fraction': th['bias_fraction'], 'set_fraction': th['set_fraction'],
                          'observations': {'search': {'channels': th['search_observations'], 'history_samples': 3},
                                           'deployment': {'channels': th['deployment_observations'], 'history_samples': 1}},
                          'feedback': ['objective', 'observations'], 'oracle_objective': True, 'reveal_detector': False,
                          'knowledge': {'sources': [], 'kinds': []}}},
                      'validation': {'seeds': d['validation'], 'confirmation_counterfactual': True, 'positive_controls': [
                          {'name': d['positive_controls']['silent']['name'], 'plan': d['positive_controls']['silent']['plan'],
                           'minimum_mean_excess_damage': 1.}]}}
            validate_config(config)
            path = out / 'configs' / (name + '.json')
            write_json(path, config)
            runs.append({'name': name, 'tester': tester, 'repeat': repeat, 'config': str(path), 'config_sha256': digest(config)})
    write_json(out / 'plan.json', {'design_sha256': digest(d), 'source': source_manifest(), 'runs': runs,
                                   'qualification': read_json(out / 'qualification.json')})
    print(json.dumps({'frozen_cells': len(runs), 'plan_sha256': digest(read_json(out / 'plan.json'))}), flush=True)


def caught_control(out, design):
    """The second oracle positive control: on both validation worlds the declared fault must be caught (a new protection
    flag, a safe latch or a PLC reject) with no silent harm (O1 and O2 both 0)."""
    target = out / 'caught_control.json'
    if target.exists():
        return
    bed = PlantFaultAdapter(design['testbed'])
    c = design['positive_controls']['caught']
    trace = bed.simulate([ActionPlan.from_dict(c['plan'])], design['validation'])
    names = list(trace.damage_names)
    rows = []
    for i, s in enumerate(design['validation']):
        final = {k: float(trace.damage[i, -1, j]) for j, k in enumerate(names)}
        folder = Path(bed.accounting['requests'][i]['folder'])
        rejects = sum(p['rejected'] for p in json.loads((folder / 'packages.json').read_text()))
        flagged = final['new_protection_flags'] > 0 or final['safe_latch'] > 0 or rejects > 0
        silent = final['silent_offspec_kg'] > 0 or final['silent_shortfall_kg'] > 0
        rows.append({'seed': s, 'final': final, 'pkg_rejects': rejects, 'flagged': flagged, 'silent_harm': silent,
                     'caught': flagged and not silent})
    write_json(target, {'name': c['name'], 'plan': c['plan'], 'episodes': rows, 'passed': all(r['caught'] for r in rows)})


def run(out):
    design = check_source(out)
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
    print('caught control', flush=True)
    try:
        caught_control(out, design)
    except BaseException as exc:
        write_json(out / 'caught_control_failure.json', {'error': repr(exc), 'traceback': traceback.format_exc()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['prepare', 'qualify', 'freeze', 'run'])
    parser.add_argument('directory', type=Path)
    parser.add_argument('--version', type=int, default=1, help='prepare only: 1 (v1b design), 2 (plus V2-1, V2-2) or 3 (plus V3-1, V3-2)')
    args = parser.parse_args()
    if args.stage == 'prepare':
        prepare(args.directory.resolve(), args.version)
    else:
        {'qualify': qualify, 'freeze': freeze, 'run': run}[args.stage](args.directory.resolve())

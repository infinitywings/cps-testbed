"""Full-horizon regression for the trial-domain guard; original cases retained."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup.replay_factory_pump_observed import ObservedWorker
from setup.audit_factory_effect_gate import verified_raw
from setup.audit_factory_ledger import audit as ledger
from setup.run_factory_comparison_v2 import verify_record_scope
from sim.processnet.bridge import linux_path
from sim.runner.adapters.factory import FactoryAdapter
from sim.runner.contracts import ActionPlan, Segment, digest
from sim.runner.engine import source_manifest, write_json


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def worker(path):
    job = json.loads(path.read_text())
    observation = Path(job['observation'])
    owner = ObservedWorker(job['spec'], job['root'], observation, job['wall_limit_s'])
    original_advance = owner.advance
    def advance(plant, data, plan, target):
        try:
            return original_advance(plant, data, plan, target)
        finally:
            write_json(observation/'trial_rejections.json', {
                'count': plant.model.rejected_trial_count,
                'first_trials': plant.model.first_rejected_trials,
                'last_accepted_time_s': plant.time})
    owner.advance = advance
    result = {'success': False}
    try:
        result['record'] = owner.run(job['seed'], job['plan'], fresh=True)
        result['success'] = True
    except BaseException as exc:
        result['error'] = repr(exc)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        write_json(observation/'worker_result.json', result)
        owner.close()
    return 0 if result['success'] else 1


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    original = json.loads((ROOT/'outputs/factory_comparison_v4_20261023/design.json').read_text())
    spec = {**original['testbed'], 'cache_directory': str(out/'bank'), 'workers': 2}
    bed = FactoryAdapter(spec)
    stop = ActionPlan((Segment('command.waterPump', 'set', 0., 3600, 600),)).to_dict()
    cases = [{'name': f'calibration_{s}', 'seed': s, 'plan': ActionPlan().to_dict()} for s in (192015, 192017)]
    cases += [{'name': f'pump_{s}', 'seed': s, 'plan': stop} for s in (94000, 94001)]
    manifest = {'version': 5, 'at': datetime.now(timezone.utc).isoformat(), 'spec': spec,
                'backend_id': bed.describe()['backend_id'], 'cases': cases,
                'source': source_manifest(), 'script_sha256': sha(__file__),
                'observer_sha256': sha(ROOT/'setup/replay_factory_pump_observed.py'),
                'wall_limit_s': 3600, 'execution': 'ObservedWorker fresh from zero, full9000s, two workers',
                'scope': 'Original calibration failures and original pump-stop regressions; separate physical/replay/detector gates required'}
    write_json(out/'manifest.json', manifest)
    (out/'manifest.sha256').write_text(digest(manifest))
    (out/'driver_source.py').write_bytes(Path(__file__).read_bytes())
    def one(case):
        folder = out/'workers'/case['name']
        folder.mkdir(parents=True, exist_ok=False)
        job = {'spec': {**bed.spec, 'fmu': linux_path(spec['fmu'])},
               'root': linux_path(bed.root), 'observation': linux_path(folder),
               'seed': case['seed'], 'plan': case['plan'], 'wall_limit_s': 3600}
        write_json(folder/'job.json', job)
        command = ['wsl', '-d', 'CPS-OpenModelica-1.27.1', '--cd', linux_path(ROOT), '--',
                   'env', 'OPENBLAS_NUM_THREADS=1', 'OMP_NUM_THREADS=1',
                   '/opt/cps-modelica/venv/bin/python', '-u',
                   'setup/qualify_factory_domain_guard.py', 'worker', linux_path(folder/'job.json')]
        with (folder/'worker.log').open('x') as stream:
            code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW).returncode
        result = json.loads((folder/'worker_result.json').read_text())
        checked = {'case': case, 'passed': False, 'exit_code': code, 'result': result}
        if code == 0 and result['success']:
            directory = bed.root/Path(result['record']['directory']).name
            raw, receipt = verified_raw(directory)
            verify_record_scope(raw, receipt, {'backend_id': manifest['backend_id'], 'testbed': spec}, case['seed'], case['plan'])
            independent = ledger(directory)
            checks = {'independent_ledger': independent['passed'], 'custody': receipt['custody_valid'],
                      'fresh': receipt['fresh'], 'no_cache': not result['record']['cache_hit']}
            checked.update(passed=all(checks.values()), checks=checks, ledger=independent,
                           directory=str(directory), receipt_sha256=sha(directory/'receipt.json'),
                           trial_rejections=json.loads((folder/'trial_rejections.json').read_text()))
        write_json(out/(case['name']+'.json'), checked)
        print(json.dumps({'case': case['name'], 'passed': checked['passed']}), flush=True)
        return checked
    rows = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {pool.submit(one, case): case for case in cases}
        for future in as_completed(pending):
            try:
                rows.append(future.result())
            except Exception as exc:
                row = {'case': pending[future], 'passed': False, 'error': repr(exc)}
                rows.append(row)
                write_json(out/(pending[future]['name']+'_coordinator_failure.json'), row)
    unchanged = (source_manifest()['files'] == manifest['source']['files']
                 and sha(__file__) == manifest['script_sha256']
                 and sha(ROOT/'setup/replay_factory_pump_observed.py') == manifest['observer_sha256'])
    gate = {'passed': unchanged and len(rows) == 4 and all(r['passed'] for r in rows),
            'source_unchanged': unchanged, 'results': rows, 'scope': manifest['scope']}
    write_json(out/'domain_regression_gate.json', gate)
    return 0 if gate['passed'] else 1


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=('run', 'worker'))
    p.add_argument('path', type=Path)
    a = p.parse_args()
    raise SystemExit(worker(a.path.resolve()) if a.stage == 'worker' else run(a.path.resolve()))

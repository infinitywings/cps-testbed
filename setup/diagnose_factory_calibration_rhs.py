"""Isolated short calibration-failure diagnostics; never edits the frozen study.

Baseline leaves callback semantics unchanged. recoverable-fmi changes only the
CVODE RHS error flag for FMI evaluation errors during this diagnostic process.
Original FMU, physical equations, controls, dt and tolerances are retained.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from ctypes import c_double
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False))


def state_names(path):
    with zipfile.ZipFile(path) as z:
        tree = ET.fromstring(z.read('modelDescription.xml'))
    variables = list(tree.find('ModelVariables'))
    return [variables[int(variables[int(u.attrib['index'])-1].find('Real').attrib['derivative'])-1].attrib['name']
            for u in tree.find('ModelStructure/Derivatives')]


def worker(job_path):
    from sim.processnet.factory import FactoryPlant
    from fmpy.sundials import CVodeSolver
    from fmpy.fmi1 import FMICallException
    from sim.processnet.state_domains import evaluation_domains, first_violation
    from fmpy.sundials import NV_DATA_S

    job = json.loads(job_path.read_text())
    out = Path(job['output'])
    out.mkdir(exist_ok=False)
    names = state_names(job['fmu'])
    original_rhs = CVodeSolver.f
    if job['variant'] == 'recoverable-fmi':
        def rhs(self, *args):
            try:
                return original_rhs(self, *args)
            except FMICallException:
                return 1
        CVodeSolver.f = rhs
    elif job['variant'] == 'metadata-guard':
        domains = evaluation_domains(job['fmu'])
        def rhs(self, t, y, ydot, user_data):
            violation = first_violation(domains, NV_DATA_S(y))
            if violation:
                rejected.append({'trial_time_s':float(t), **violation})
                return 1
            return original_rhs(self, t, y, ydot, user_data)
        CVodeSolver.f = rhs
    rejected = []
    plant = None
    start = time.monotonic()
    result = {'job': job, 'success': False, 'failures': [], 'scope': 'Short diagnostic only'}
    try:
        plant = FactoryPlant(job['fmu'], dt=.1, seed=job['seed'], phase_start=3000.,
                             options={'noise_scale': .25, 'backend': 'event-service'})
        solver = plant.model.solver
        original_dx = solver.get_dx
        original_time = solver.set_time
        current_time = [0.]
        def set_time(t):
            current_time[0] = float(t)
            return original_time(t)
        solver.set_time = set_time
        def dx(*args):
            try:
                if time.monotonic()-start > job['wall_limit_s']:
                    raise TimeoutError('Declared diagnostic wall limit reached')
                return original_dx(*args)
            except BaseException as exc:
                states = (c_double * len(names))()
                plant.model.fmu.getContinuousStates(states, len(names))
                row = {'trial_time_s': current_time[0], 'exception_type': type(exc).__name__,
                       'exception': str(exc), 'trial_states': dict(zip(names, states)),
                       'last_accepted_plant_time_s': plant.time,
                       'last_accepted_physical': plant.physical.copy(),
                       'requested_actions': plant.actions.copy(),
                       'applied_commands': plant.last_command.copy()}
                result['failures'].append(row)
                write(out/'callback_failures.json', result['failures'])
                raise
        solver.get_dx = dx
        with gzip.open(out/'native.jsonl.gz', 'wt', compresslevel=1) as stream:
            cursor = 0
            while plant.time < job['seconds']-1e-8:
                plant.actions = {}
                plant.step()
                for row in plant.trace[cursor:]:
                    stream.write(json.dumps(row)+'\n')
                cursor = len(plant.trace)
        result.update(success=True, final_summary=plant.summary(),
                      final_physical=plant.physical, events=plant.model.events)
    except BaseException as exc:
        result.update(error=repr(exc), traceback=traceback.format_exc())
        if plant:
            result.update(last_accepted_plant_time_s=plant.time,
                          last_accepted_physical=plant.physical,
                          callback_error=repr(getattr(plant.model.solver, 'callback_error', None)))
    finally:
        result['elapsed_s'] = time.monotonic()-start
        result['rejected_trials'] = rejected
        if plant:
            result['production_rejected_trial_count'] = getattr(plant.model, 'rejected_trial_count', 0)
            result['production_rejected_trials'] = getattr(plant.model, 'first_rejected_trials', [])
        write(out/'result.json', result)
        if plant:
            plant.close()
        CVodeSolver.f = original_rhs
    return 0 if result['success'] else 2


def run(out, variants):
    from sim.processnet.bridge import linux_path
    if os.name != 'nt':
        raise ValueError('Coordinator runs on Windows')
    out.mkdir(parents=True, exist_ok=False)
    fmu = ROOT/'outputs/processnet_factory_scalar_curve_cache_v4h_20261022/ProcessNet.fmu'
    jobs = []
    for variant in variants:
        for seed in (192015, 192017, 192014):
            name = f'{variant}-{seed}'
            job = {'fmu': linux_path(fmu), 'output': linux_path(out/name),
                   'seed': seed, 'variant': variant, 'seconds': 180, 'wall_limit_s': 600}
            path = out/(name+'.json')
            write(path, job)
            jobs.append((name, path))
    manifest = {'at': datetime.now(timezone.utc).isoformat(), 'fmu_sha256': hashlib.sha256(fmu.read_bytes()).hexdigest(),
                'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'master_sha256': hashlib.sha256((ROOT/'sim/processnet/model_exchange.py').read_bytes()).hexdigest(),
                'domains_sha256': hashlib.sha256((ROOT/'sim/processnet/state_domains.py').read_bytes()).hexdigest(),
                'hypothesis': 'An illegal nonlinear trial state is mapped to fatal RHS=-1; FMI RHS=+1 may permit native CVODE step reduction.',
                'criteria': 'Baseline reproduces; valid accepted pressures and conserved trajectories for both failed worlds under recovery; never infer full qualification from 180s.',
                'scope': 'Prospective diagnostic with fixed unchanged FMU, controls, dt=.1 and tolerance1e-10',
                'jobs': [j[0] for j in jobs]}
    write(out/'manifest.json', manifest)
    (out/'diagnostic_source.py').write_bytes(Path(__file__).read_bytes())
    (out/'domains_source.py').write_bytes((ROOT/'sim/processnet/state_domains.py').read_bytes())
    def one(item):
        name, path = item
        command = ['wsl', '-d', 'CPS-OpenModelica-1.27.1', '--cd', linux_path(ROOT), '--',
                   'env', 'OPENBLAS_NUM_THREADS=1', 'OMP_NUM_THREADS=1',
                   '/opt/cps-modelica/venv/bin/python', '-u',
                   'setup/diagnose_factory_calibration_rhs.py', 'worker', linux_path(path)]
        with (out/(name+'.log')).open('x') as stream:
            status = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW).returncode
        result = json.loads((out/name/'result.json').read_text())
        row = {'name': name, 'exit_code': status, 'success': result['success'],
               'callback_failures': len(result['failures']), 'elapsed_s': result['elapsed_s']}
        print(json.dumps(row), flush=True)
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(one, jobs))
    write(out/'summary.json', {'results': rows})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=('run', 'worker'))
    p.add_argument('path', type=Path)
    p.add_argument('--variants', nargs='+', choices=('baseline','recoverable-fmi','metadata-guard','production'),
                   default=['baseline','recoverable-fmi'])
    a = p.parse_args()
    if a.stage == 'worker':
        raise SystemExit(worker(a.path.resolve()))
    run(a.path.resolve(), a.variants)

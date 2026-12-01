"""Run several native gate jobs concurrently, each native owner on its own local OPC UA port.

A job is one native run (a run_native_* runner; the pool appends `--port <p>`) followed by post steps that need no port
(replay generation, replay-reference build, reader). The native step holds a port slot; post steps hold a post slot,
so a job's replay and reader overlap with the next job's native run (pipelining).

    python setup/run_native_pool.py --jobs <jobs.json> --output <new dir>

jobs.json:
    {"native_slots": 4, "post_slots": 4, "ports": [4851, 4852, 4853, 4854],
     "jobs": [{"name": "tr1", "native": ["python", "setup/run_native_line_pilot.py", ...],
               "post": [["python", "setup/make_replay_reference.py", ...], ...]}]}

- Tokens `{end:<case dir>}` in a post step are replaced, when the step starts, by the case's physical end time rounded
  up (as the sequential launch scripts did).
- A step that exits non-zero ends its job; the rest of the job is skipped and recorded as skipped.
- A port that answers on 127.0.0.1 is not used (the native owner would refuse it anyway).
- The output directory gets one log file per step and summary.json: per step the command, port, UTC start and end,
  wall seconds and exit code, plus the peak number of concurrent native owners.

Wall times measured under concurrency are not comparable with sequential runs; the summary says so.
"""
import argparse
import datetime
import json
import math
import queue
import socket
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
END_TOKEN = '{end:'


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def port_busy(port):
    try:
        socket.create_connection(('127.0.0.1', port), timeout=.5).close()
        return True
    except OSError:
        return False


def case_end(case):
    r = json.loads((Path(case) / 'result.json').read_text())
    return str(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))


def expand(command, cwd):
    out = []
    for token in command:
        while END_TOKEN in token:
            i = token.index(END_TOKEN)
            j = token.index('}', i)
            case = token[i + len(END_TOKEN):j]
            token = token[:i] + case_end(cwd / case if not Path(case).is_absolute() else case) + token[j + 1:]
        out.append(token)
    return out


class Pool:
    def __init__(self, spec, output, cwd=ROOT, poll_s=.5):
        self.jobs = spec['jobs']
        names = [j['name'] for j in self.jobs]
        if len(set(names)) != len(names) or not all(n.replace('_', '').replace('-', '').isalnum() for n in names):
            raise ValueError('Job names must be unique and plain')
        slots = int(spec.get('native_slots', 1))
        ports = list(spec.get('ports') or range(4851, 4851 + slots))
        if len(ports) < slots or len(set(ports)) != len(ports) or not all(1024 < p < 65536 for p in ports):
            raise ValueError('Need one distinct port per native slot')
        self.ports = queue.Queue()
        for p in ports[:slots]:
            self.ports.put(p)
        self.post = threading.Semaphore(int(spec.get('post_slots', slots)))
        self.output, self.cwd, self.poll_s = output, cwd, poll_s
        self.lock = threading.Lock()
        self.active_native = 0
        self.peak_native = 0
        self.steps = []

    def acquire_port(self):
        while True:
            p = self.ports.get()
            if not port_busy(p):
                return p
            self.ports.put(p)  # held by something outside the pool: wait, then try the next one
            time.sleep(self.poll_s)

    def run_step(self, job, k, kind, command, port=None):
        entry = {'job': job, 'step': k, 'kind': kind, 'port': port, 'start_utc': now()}
        log = self.output / f'{job}_{k}_{kind}.txt'
        try:
            command = expand(command, self.cwd)
        except (OSError, KeyError, ValueError) as e:
            entry.update(command=command, exit_code=None, error=f'expand: {e}', end_utc=now(), wall_s=0.)
            with self.lock:
                self.steps.append(entry)
            return False
        entry['command'] = command
        started = time.monotonic()
        with log.open('w') as f:
            code = subprocess.run(command, cwd=self.cwd, stdout=f, stderr=subprocess.STDOUT).returncode
        entry.update(exit_code=code, end_utc=now(), wall_s=round(time.monotonic() - started, 3), log=log.name)
        with self.lock:
            self.steps.append(entry)
        return code == 0

    def run_job(self, job):
        name = job['name']
        port = self.acquire_port()
        with self.lock:
            self.active_native += 1
            self.peak_native = max(self.peak_native, self.active_native)
        try:
            ok = self.run_step(name, 0, 'native', list(job['native']) + ['--port', str(port)], port)
        finally:
            with self.lock:
                self.active_native -= 1
            self.ports.put(port)
        for k, command in enumerate(job.get('post', []), 1):
            if not ok:
                with self.lock:
                    self.steps.append({'job': name, 'step': k, 'kind': 'post', 'command': command, 'skipped': True})
                continue
            with self.post:
                ok = self.run_step(name, k, 'post', command)
        return ok

    def run(self):
        started = now()
        threads = []
        for job in self.jobs:  # started in the listed order, so the first-listed jobs take the first ports
            t = threading.Thread(target=self.run_job, args=(job,), name=job['name'])
            t.start()
            threads.append(t)
            time.sleep(.05)
        for t in threads:
            t.join()
        steps = sorted(self.steps, key=lambda s: (s['job'], s['step']))
        jobs = {j['name']: all(s.get('exit_code') == 0 for s in steps if s['job'] == j['name']) for j in self.jobs}
        return {'started_utc': started, 'ended_utc': now(), 'jobs_completed': jobs, 'peak_concurrent_native': self.peak_native,
                'steps': steps,
                'note': 'Wall times under concurrency are not comparable with sequential runs; physical results must not '
                        'depend on them (checked separately by a determinism run).'}


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--jobs', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    spec = json.loads(a.jobs.read_text())
    (out / 'jobs.json').write_text(json.dumps(spec, indent=2) + '\n')
    summary = Pool(spec, out).run()
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in ('started_utc', 'ended_utc', 'jobs_completed', 'peak_concurrent_native')}, indent=2))
    raise SystemExit(0 if all(summary['jobs_completed'].values()) else 1)


if __name__ == '__main__':
    main()

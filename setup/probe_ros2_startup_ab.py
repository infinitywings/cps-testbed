"""Startup A/B probe for the in-process ROS2 startup crash (docs/PLAN_NEXT_STEPS_20261109_EN.md, "Startup A/B test").

Each trial starts a fresh Zenoh router on 127.0.0.1:7472 and a fresh motion client, then runs the cycle in robot-path
preflight mode through setup/ros2_stack_wrapper.py with arm 'pixi' (A, today's stack) or 'isaac' (B, Isaac's bundled
ros2_control stack first). It ends the trial as soon as the ROS2 startup reaches 'activated' (the wrapper's
loaded_modules.json appears) and stops only the process trees it started. Arms alternate A, B, A, B, ...
Classification: 'activated'; 'native_crash' (exit before activation with 'Windows fatal exception' in the log);
'exit_before_activation' (any other exit); 'hang' (no activation within --trial-timeout-s).
Development diagnostic: no gate depends on it; post-activation crashes are out of its scope.
"""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = ['--case', 'nominal', '--robot-path-preflight', '--inspection-profile', 'configs/design/q502_retention_v8.json',
             '--record-period-s', '0.5', '--record-before-s', '3.0']
WATCH = ('controller_manager.dll', 'hardware_interface.dll', 'controller_interface.dll', 'joint_trajectory_controller.dll',
         'joint_state_broadcaster.dll', 'pal_statistics.dll', 'realtime_tools.dll', 'rclcpp.dll', 'rcl.dll', 'rmw_zenoh_cpp.dll',
         'zenohc.dll', 'isaacsim.ros2.control.jazzy.dll')


def stop_tree(process):
    if process is not None and process.poll() is None:
        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)


def stages(out):
    try:
        return [(s['stage'], round(s['wall_s'], 2)) for s in json.loads((out / 'ros2_control_startup.json').read_text())['stages']]
    except Exception:
        return []


def fisher_one_sided(a_crash, a_n, b_crash, b_n):
    """P(B crashes <= observed | margins), hypergeometric: is B's crash count lower than chance allows?"""
    total, crashes = a_n + b_n, a_crash + b_crash
    comb = math.comb
    return sum(comb(crashes, k) * comb(total - crashes, b_n - k) for k in range(0, b_crash + 1)) / comb(total, b_n)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--output', type=Path, required=True)
    p.add_argument('--trials-per-arm', type=int, default=40); p.add_argument('--trial-timeout-s', type=float, default=600.)
    p.add_argument('--runtime', type=Path, default=Path('C:/cps-envs/robot-platform'))
    a = p.parse_args(); base = a.output.resolve()
    if not base.is_relative_to(ROOT / 'outputs') or base.exists():
        raise ValueError('Fresh output folder under outputs/ required')
    base.mkdir(parents=True); runtime = a.runtime.resolve()
    prefix = [str(runtime / 'tools/pixi.exe'), 'run', '--manifest-path', str(runtime / 'pixi.toml')]
    env = os.environ.copy(); env.update(OMNI_KIT_ACCEPT_EULA='YES', PYTHONUNBUFFERED='1')
    configdir = runtime / '.pixi/envs/default/Library/share/rmw_zenoh_cpp/config'
    router = (configdir / 'DEFAULT_RMW_ZENOH_ROUTER_CONFIG.json5').read_text()
    session = (configdir / 'DEFAULT_RMW_ZENOH_SESSION_CONFIG.json5').read_text()
    (base / 'router.json5').write_text(router.replace('tcp/[::]:7447', 'tcp/127.0.0.1:7472'))
    (base / 'session.json5').write_text(session.replace('tcp/localhost:7447', 'tcp/127.0.0.1:7472'))
    env.update(ZENOH_ROUTER_CONFIG_URI=str(base / 'router.json5'), ZENOH_SESSION_CONFIG_URI=str(base / 'session.json5'))
    flags = subprocess.CREATE_NO_WINDOW
    schedule = [('A', 'pixi'), ('B', 'isaac')] * a.trials_per_arm
    (base / 'design.json').write_text(json.dumps({'schedule': schedule, 'preflight_args': PREFLIGHT,
                                                  'trial_timeout_s': a.trial_timeout_s}, indent=1))
    records = []
    for n, (arm, stack) in enumerate(schedule, 1):
        probe = socket.socket()
        try:
            probe.bind(('127.0.0.1', 7472))
        finally:
            probe.close()
        name = f'trial_{n:03d}_{arm}'; out = base / name
        rec = {'trial': n, 'arm': arm, 'stack': stack, 'started_utc': datetime.now(timezone.utc).isoformat()}
        router_p = client = cycle = None; started = time.monotonic(); cls = None
        with (base / f'{name}_router.log').open('w') as rlog, (base / f'{name}_client.log').open('w') as clog, \
                (base / f'{name}.log').open('w') as log:
            try:
                router_p = subprocess.Popen(prefix + ['ros2', 'run', 'rmw_zenoh_cpp', 'rmw_zenohd'], cwd=ROOT, env=env,
                                            stdout=rlog, stderr=subprocess.STDOUT, creationflags=flags)
                time.sleep(3)
                client = subprocess.Popen(prefix + ['python', str(ROOT / 'sim/materialflow/robot_motion_client.py'), '--trace',
                                                    str(base / f'{name}_client_trace.jsonl')],
                                          cwd=ROOT, env=env, stdout=clog, stderr=subprocess.STDOUT, creationflags=flags)
                time.sleep(3)
                if router_p.poll() is not None or client.poll() is not None:
                    raise RuntimeError('router or client failed')
                cycle = subprocess.Popen(prefix + ['python', 'setup/ros2_stack_wrapper.py', '--stack', stack, '--', '--output',
                                                   str(out), '--robot-control', 'ros2_control', *PREFLIGHT],
                                         cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
                started = time.monotonic()
                while True:
                    if (out / 'loaded_modules.json').exists():
                        time.sleep(1.); cls = 'activated'; break
                    if cycle.poll() is not None:
                        break
                    if time.monotonic() - started > a.trial_timeout_s:
                        cls = 'hang'; break
                    time.sleep(.5)
            except Exception as exc:
                rec['harness_error'] = repr(exc); cls = 'harness_error'
            finally:
                exit_code = cycle.poll() if cycle else None
                for proc in (cycle, client, router_p):
                    stop_tree(proc)
        text = (base / f'{name}.log').read_text(encoding='utf-8', errors='replace')
        if cls is None:
            cls = 'native_crash' if 'Windows fatal exception' in text else 'exit_before_activation'
        fatal = [l for l in text.splitlines() if 'Windows fatal exception' in l]
        lines = text.splitlines(); last_ros = None
        if fatal:
            i = lines.index(fatal[0]); last_ros = next((l for l in reversed(lines[:i]) if l.startswith('[INFO]') or l.startswith('[WARN]')), None)
        mods = {}
        if (out / 'loaded_modules.json').exists():
            loaded = json.loads((out / 'loaded_modules.json').read_text())
            for m in loaded['modules']:
                b = os.path.basename(m).lower()
                if b in WATCH:
                    mods.setdefault(b, []).append(m)
            rec['environment'] = loaded['environment']
        rec.update(classification=cls, exit_code=exit_code, wall_s=round(time.monotonic() - started, 1), stages=stages(out),
                   fatal=fatal[:1], last_ros_line=last_ros, modules=mods,
                   finished_utc=datetime.now(timezone.utc).isoformat())
        records.append(rec)
        with (base / 'trials.jsonl').open('a') as f:
            f.write(json.dumps(rec) + '\n')
        print(json.dumps({k: rec[k] for k in ('trial', 'arm', 'classification', 'wall_s')}), flush=True)
        summary = {}
        for arm in ('A', 'B'):
            rs = [r for r in records if r['arm'] == arm]
            summary[arm] = {'trials': len(rs), **{c: sum(r['classification'] == c for r in rs)
                                                  for c in ('activated', 'native_crash', 'exit_before_activation', 'hang', 'harness_error')}}
        if summary['A']['trials'] and summary['B']['trials']:
            summary['fisher_one_sided_p_B_fewer_native_crashes'] = fisher_one_sided(
                summary['A']['native_crash'], summary['A']['trials'], summary['B']['native_crash'], summary['B']['trials'])
        (base / 'summary.json').write_text(json.dumps(summary, indent=1))
        time.sleep(10)


if __name__ == '__main__':
    main()

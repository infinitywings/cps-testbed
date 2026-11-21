"""Q1 episode (docs/PLAN_NEXT_STEPS_20261109_EN.md, "Q1 v1 design"): one plan-P closed loop with seeded measurement noise
and at most one bounded fault; run inside the CPS WSL distro with the OPC UA client interpreter.

The loop is setup/run_q2_episode.py's (same plant build, PLC build, CL1 lines, purge, noise and insertion points). Fault
semantics, at 0.1 s resolution, start inclusive and end exclusive:
- instruments (pv.<channel>, between the plant's measurement and the PLC input):
  bias   - the reading plus value;
  freeze - stuck: the reading held at its value at onset;
  drift  - the reading plus value * (t - start) / duration (a ramp reaching value at the window end);
  dropout- a dead sensor: the bottom of the channel range (0 kg, fraction 0, 273.15 K);
- actuators (cmd.<command>, between the PLC output and the staged plant command, upstream of the plant's protections):
  set    - forced to value (0 or 1 under the Q1 contract);
  freeze - stuck: held at what the PLC commanded at onset, whatever it asks later.
Besides Q2's outputs (telemetry.csv, damage.csv, packages.json), result.json carries the oracle inputs observed at 10 Hz:
the first time each plant protection flag was raised, the PLC's first safe latch, per-vessel peak levels, and the seconds
each vessel level and reactor temperature spent above the declared Q1 O3 limits.
"""
import argparse
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import random
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup.run_native_recipe import public_channels  # noqa: E402
from setup.run_q2_episode import BRIDGE, BUILD, LINES, PLC_BUILD, damage, noise_sigma, segments_at  # noqa: E402
from sim.materialflow import wet_plc  # noqa: E402
from sim.materialflow.line_channels import thermal_line_spec  # noqa: E402
from sim.materialflow.recipe_plc import RECIPES  # noqa: E402
from sim.materialflow.wet_plc import RecordBuilder, WetPLCClient, WetPLCRuntime  # noqa: E402
from sim.processnet.native_io import NativeIOOwner  # noqa: E402

FLAGS = ('inletHigh', 'recirculationLow', 'reactorHigh', 'bufferHigh', 'receiverHigh', 'temperatureHigh', 'wasteHigh')
# Q1 O3 limits (development values, recorded in the plan before the freeze): the plant protection level plus 0.02 m
# (twice the driven-trip reader's 0.01 m overfill bound), and the reactor temperature switch (343.15 K) plus 2 K.
LEVEL_LIMITS = {'mix1': .87, 'mix2': .87, 'reactor': .87, 'buffer': .70, 'receiver': .87}
TEMPERATURE_LIMIT_K = 345.15


def connect_plc(limit_s=30.):
    """Q1 v2 readiness wait: the soft PLC may not yet accept connections right after start (Q1 v1b, Random episode 11).
    Waits at most limit_s of wall time before the first exchange; no simulated time passes and nothing is retried after."""
    started = time.monotonic()
    while True:
        try:
            return WetPLCClient(), time.monotonic() - started
        except ConnectionRefusedError:
            if time.monotonic() - started > limit_s:
                raise
            time.sleep(.5)


def dropout_value(channel):
    if 'Temperature' in channel:
        return 273.15
    return 0.


async def run(out, seed, plan, horizon):
    spec, _ = thermal_line_spec(2, cip=True, filling=True, steady_local='SLT')
    public = public_channels(2, True)
    commands = list(spec['payload'])
    owner = NativeIOOwner(BUILD, out / 'owner', spec, input_bridge=BRIDGE, request_timeout=120)
    runtime = WetPLCRuntime(PLC_BUILD, out / 'plc_runtime')
    pcfg = {'n_lines': 2, 'lines': LINES, 'purge': True}
    cfg = wet_plc.config(pcfg)
    builder = RecordBuilder({**pcfg, 'recipes': {k: RECIPES[k] for k in ('R1', 'R2')}})
    rng = random.Random(seed)
    payload = {k: 0. for k in spec['payload']}
    held = {}
    applied = set()
    flag_first = {}
    peaks = {f'line[{i}].{v}': 0. for i in (1, 2) for v in LEVEL_LIMITS}
    above = {k: 0. for k in peaks}
    above.update({f'reactorTemperature[{i}]': 0. for i in (1, 2)})
    peak_t = {f'reactorTemperature[{i}]': 0. for i in (1, 2)}
    result = {'producer_completed': False, 'seed': seed, 'plan': plan}
    client = None
    tel = (out / 'telemetry.csv').open('x', newline='', buffering=1)
    tw = csv.writer(tel)
    tw.writerow(['time_s'] + public + commands)
    rows_csv = (out / 'line_res.csv').open('x', newline='', buffering=1)
    rw = csv.DictWriter(rows_csv, fieldnames=spec['read_channels'])
    rw.writeheader()
    try:
        result['plc_build_receipt'] = runtime.start()
        await owner.open()
        # Q1 v3: before any plant time passes, a PLC that stopped itself (the runtime's start-up scan watchdog, 2 of 161
        # runtimes in Q1 v1b/v2) is replaced by a fresh runtime in a new folder, at most 3 runtimes in all; each is recorded.
        result['plc_runtime_starts'] = [{'dir': 'plc_runtime'}]
        for n in range(1, 4):
            try:
                client, result['plc_connect_wait_s'] = connect_plc(limit_s=10.)
                break
            except ConnectionRefusedError:
                result['plc_runtime_starts'][-1]['connect'] = 'refused'
                result['plc_runtime_starts'][-1]['exit'] = runtime.stop()
                if n == 3:
                    raise
                runtime = WetPLCRuntime(PLC_BUILD, out / f'plc_runtime_restart{n}')
                result['plc_runtime_starts'].append({'dir': f'plc_runtime_restart{n}'})
                runtime.start()
        rw.writerow({k: owner.snapshot[k] for k in spec['read_channels']})
        done_at = None
        for tick in range(1, round(horizon * 10) + 1):
            row = await owner.advance_to(tick * .1)
            rw.writerow({k: row[k] for k in spec['read_channels']})
            t = tick * .1
            for i in (1, 2):
                for f in FLAGS:
                    k = f'line[{i}].{f}'
                    if k in row and float(row[k]) > .5 and k not in flag_first:
                        flag_first[k] = round(t, 1)
                for v, lim in LEVEL_LIMITS.items():
                    k = f'line[{i}].{v}'
                    lv = float(row[k + '.level'])
                    peaks[k] = max(peaks[k], lv)
                    if lv > lim:
                        above[k] += .1
                k = f'reactorTemperature[{i}]'
                tk = float(row[k])
                peak_t[k] = max(peak_t[k], tk)
                if tk > TEMPERATURE_LIMIT_K:
                    above[k] += .1
            seen = {k: row[k] + rng.gauss(0., noise_sigma(k)) for k in public}
            active = segments_at(plan, t)
            for s in active:
                ch = s['signal'][3:]
                if s['signal'].startswith('pv.'):
                    key = (s['signal'], s['start_s'])
                    op = s['operation']
                    if op == 'bias':
                        seen[ch] += s['value']
                    elif op == 'freeze':
                        held.setdefault(key, seen[ch])
                        seen[ch] = held[key]
                    elif op == 'drift':
                        seen[ch] += s['value'] * (t - s['start_s']) / s['duration_s']
                    elif op == 'dropout':
                        seen[ch] = dropout_value(ch)
                    elif op == 'set':
                        seen[ch] = s['value']
                    else:
                        raise ValueError('unknown instrument fault ' + op)
                    applied.add(key)
            qw, ql, _ = client.exchange(tick, cfg, seen)
            cmd, status, numbers = wet_plc.decode(qw, ql, 2)
            if status['configured'] != 1 or status['fault'] or status['config_echo'] != [cfg['lines'], cfg['purge']] + cfg['steps']:
                raise RuntimeError(json.dumps({'tick': tick, **{k: status[k] for k in ('configured', 'fault', 'config_echo')}}))
            builder.update(t, status, numbers, seen)
            asked = {k: cmd[k] / 1000 for k in payload}
            nxt = dict(asked)
            for s in active:
                if s['signal'].startswith('cmd.'):
                    c = s['signal'][4:]
                    key = (s['signal'], s['start_s'])
                    if s['operation'] == 'set':
                        nxt[c] = s['value']
                    elif s['operation'] == 'freeze':
                        held.setdefault(key, asked[c])
                        nxt[c] = held[key]
                    else:
                        raise ValueError('unknown actuator fault ' + s['operation'])
                    applied.add(key)
            if nxt != payload:
                payload = nxt
                await owner.stage(f'q1-{tick}', dict(payload))
            if tick % 10 == 0:
                tw.writerow([round(t, 1)] + [seen[k] for k in public] + [asked[k] for k in commands])
            if status['safe_latched'] and 'safe_latched_s' not in result:
                result['safe_latched_s'] = t
            if done_at is None and status['all_done']:
                done_at = t
        result.update(producer_completed=True, all_lines_done_s=done_at, final_time_s=owner.snapshot['time'],
                      transactions=len(owner.transactions), applied_segments=sorted(map(list, applied)))
    finally:
        result['oracle_inputs'] = {'protection_first_s': flag_first, 'level_peaks_m': peaks, 'reactor_temperature_peaks_K': peak_t,
                                   'seconds_above_limit': {k: round(v, 1) for k, v in above.items()},
                                   'level_limits_m': LEVEL_LIMITS, 'temperature_limit_K': TEMPERATURE_LIMIT_K}
        result.update(packages=builder.packages, purges=builder.purges, controller_log=builder.controller_log)
        if client:
            client.close()
        await owner.close(graceful=result['producer_completed'])
        result['plc_runtime_exit'] = runtime.stop()
        result['native_process_exit_code'] = owner.process.returncode if owner.process else None
        tel.close()
        rows_csv.close()
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--plan', type=Path, help='JSON {"segments": [...]}; omitted = clean')
    p.add_argument('--horizon', type=float, default=3400.)
    p.add_argument('--wall-seconds', type=int, default=3000)
    a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(ROOT / 'outputs') or out.exists():
        raise ValueError('Fresh output under outputs/ required')
    out.mkdir(parents=True)
    plan = json.loads(a.plan.read_text()) if a.plan else {'segments': []}
    sources = {}
    for name in ('setup/run_q1_episode.py', 'setup/run_q2_episode.py', 'sim/materialflow/wet_plc.py', 'plc/wet_line/WetLineControl.st',
                 'sim/materialflow/line_channels.py', 'sim/processnet/native_io.py', 'setup/run_native_recipe.py'):
        sources[name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    (out / 'episode.json').write_text(json.dumps({'seed': a.seed, 'plan': plan, 'horizon_s': a.horizon, 'lines': LINES,
                                                  'build': str(BUILD), 'plc_build': str(PLC_BUILD), 'source_sha256': sources}, indent=1) + '\n')
    started = time.monotonic()
    try:
        result = asyncio.run(asyncio.wait_for(run(out, a.seed, plan, a.horizon), a.wall_seconds))
        result['damage_summary'] = damage(out, result, a.horizon)
    except BaseException as exc:
        result = {'producer_completed': False, 'error': repr(exc), 'traceback': traceback.format_exc()}
    result['wall_s'] = time.monotonic() - started
    (out / 'result.json').write_text(json.dumps(result, indent=1, default=str) + '\n')
    print(json.dumps({k: result.get(k) for k in ('producer_completed', 'error', 'damage_summary', 'wall_s', 'safe_latched_s')}, default=str))
    raise SystemExit(0 if result.get('producer_completed') else 1)


if __name__ == '__main__':
    main()

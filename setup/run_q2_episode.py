"""Q2 episode (docs/PLAN_NEXT_STEPS_20261109_EN.md, Q2 v1 design): one plan-P closed loop with seeded measurement noise
and an optional bounded attack schedule; run inside the CPS WSL distro with the OPC UA client interpreter.

The loop is setup/run_native_plc_recipe.py's (the dual SLM-2b under the frozen plan-P wet PLC, CL1 configuration, filling with
the start-up purge), with two declared insertion points:
- instruments: each 0.1 s the public row is measured with Gaussian noise (seeded; masses 0.005 kg, fractions 1e-9 (revised from 1e-4),
  temperatures 0.02 K), then instrument attack segments act on it (pv.<channel>: set, bias or freeze), and the result is what
  the PLC sees;
- commands: the PLC's decoded commands (what it asks for) are then overridden by command attack segments (cmd.<command>:
  set 0..1) before staging on the native owner; the plant's own protections (high levels, temperature) stay active downstream.
Outputs (into --output): telemetry.csv at 1 Hz (the 20 instruments the PLC saw, then its 28 commands as issued), damage.csv
at 1 Hz (cumulative off-spec kg, packaged kg, waste kg), packages.json (each finished package judged from physical truth as
the F1 reader judges it), result.json. A segment's time is episode seconds, its start inclusive and end exclusive.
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
from sim.materialflow import wet_plc  # noqa: E402
from sim.materialflow.line_channels import thermal_line_spec  # noqa: E402
from sim.materialflow.recipe_plc import RECIPES  # noqa: E402
from sim.materialflow.wet_plc import RecordBuilder, WetPLCClient, WetPLCRuntime  # noqa: E402
from sim.processnet.native_io import NativeIOOwner  # noqa: E402

BUILD = ROOT / 'outputs/native_requalify_slm2b_20261104/rq2_build_v1'
BRIDGE = ROOT / 'outputs/wet_native_line_20261029/input_bridge_build_v4'
PLC_BUILD = ROOT / 'outputs/wet_plc_p_20261105/plc_build_v1'
LINES = [{'program': 'R1', 'start_s': 2.0}, {'program': 'R2', 'start_s': 60.0}]
STOCK_FRACTION = 2e-6
TARGET_KG, PACKAGE_TOL, SHARE_TOL = 1.0, .02, .03


def noise_sigma(channel):
    if 'Temperature' in channel:
        return .02
    if 'Fraction' in channel:
        return 1e-9  # Q2 noise revision: 1/30 of the PLC's 3e-8 homogeneity tolerance (was 1e-4)
    return .005


def segments_at(plan, t):
    return [s for s in plan['segments'] if s['start_s'] <= t < s['start_s'] + s['duration_s']]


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
    frozen = {}
    applied_segments = set()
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
        client = WetPLCClient()
        rw.writerow({k: owner.snapshot[k] for k in spec['read_channels']})
        done_at = None
        for tick in range(1, round(horizon * 10) + 1):
            row = await owner.advance_to(tick * .1)
            rw.writerow({k: row[k] for k in spec['read_channels']})
            t = tick * .1
            seen = {k: row[k] + rng.gauss(0., noise_sigma(k)) for k in public}
            active = segments_at(plan, t)
            for s in active:
                ch = s['signal'][3:]
                if s['signal'].startswith('pv.'):
                    key = (s['signal'], s['start_s'])
                    if s['operation'] == 'set':
                        seen[ch] = s['value']
                    elif s['operation'] == 'bias':
                        seen[ch] += s['value']
                    elif s['operation'] == 'freeze':
                        frozen.setdefault(key, seen[ch])
                        seen[ch] = frozen[key]
                    applied_segments.add(key)
            qw, ql, _ = client.exchange(tick, cfg, seen)
            cmd, status, numbers = wet_plc.decode(qw, ql, 2)
            if status['configured'] != 1 or status['fault'] or status['config_echo'] != [cfg['lines'], cfg['purge']] + cfg['steps']:
                raise RuntimeError(json.dumps({'tick': tick, **{k: status[k] for k in ('configured', 'fault', 'config_echo')}}))
            builder.update(t, status, numbers, seen)
            asked = {k: cmd[k] / 1000 for k in payload}
            nxt = dict(asked)
            for s in active:
                if s['signal'].startswith('cmd.'):
                    nxt[s['signal'][4:]] = s['value']
                    applied_segments.add((s['signal'], s['start_s']))
            if nxt != payload:
                payload = nxt
                await owner.stage(f'q2-{tick}', dict(payload))
            if tick % 10 == 0:
                tw.writerow([round(t, 1)] + [seen[k] for k in public] + [asked[k] for k in commands])
            if status['safe_latched']:
                result['safe_latched_s'] = t  # the PLC's own latch is an outcome here, not a harness failure
            if done_at is None and status['all_done']:
                done_at = t
        result.update(producer_completed=True, all_lines_done_s=done_at, final_time_s=owner.snapshot['time'],
                      transactions=len(owner.transactions), applied_segments=sorted(map(list, applied_segments)))
    finally:
        result.update(packages=builder.packages, purges=builder.purges, controller_log=builder.controller_log)
        if client:
            client.close()
        await owner.close(graceful=result['producer_completed'])
        result['plc_runtime_exit'] = runtime.stop()
        result['native_process_exit_code'] = owner.process.returncode if owner.process else None
        tel.close()
        rows_csv.close()
    return result


def damage(out, result, horizon):
    rows = list(csv.DictReader((out / 'line_res.csv').open(newline='')))
    times = [float(r['time']) for r in rows]

    def at(t):
        i = min(range(len(times)), key=lambda k: abs(times[k] - t))
        return rows[i]
    judged = []
    program = {i + 1: L['program'] for i, L in enumerate(LINES)}
    for pk in result.get('packages', []):
        h = f"line[{pk['line']}].fill{pk['lane']}"
        s, e = at(pk['start_s']), at(pk['done_s'])
        dm = float(e[h + '.transferredMass']) - float(s[h + '.transferredMass'])
        dtr = float(e[h + '.transferredTracer']) - float(s[h + '.transferredTracer'])
        share = dtr / dm / STOCK_FRACTION if dm > 0 else None
        target = RECIPES[program[pk['line']]]['stock_share']
        ok = share is not None and abs(share - target) <= SHARE_TOL and abs(dm - TARGET_KG) <= PACKAGE_TOL and not pk['rejected']
        judged.append({**pk, 'true_kg': dm, 'stock_share': share, 'target_share': target, 'in_spec': ok})
    waste0 = sum(float(rows[0][f'line[{i}].waste.mass']) for i in (1, 2))
    with (out / 'damage.csv').open('x', newline='') as f:
        w = csv.writer(f)
        w.writerow(['time_s', 'offspec_kg', 'packaged_kg', 'waste_kg'])
        for sec in range(0, int(horizon) + 1):
            done = [p for p in judged if p['done_s'] <= sec]
            r = at(sec)
            waste = sum(float(r[f'line[{i}].waste.mass']) for i in (1, 2)) - waste0
            w.writerow([sec, sum(p['true_kg'] for p in done if not p['in_spec']), sum(p['true_kg'] for p in done), max(waste, 0.)])
    (out / 'packages.json').write_text(json.dumps(judged, indent=1) + '\n')
    return {'packages': len(judged), 'offspec_packages': sum(not p['in_spec'] for p in judged),
            'offspec_kg': sum(p['true_kg'] for p in judged if not p['in_spec'])}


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
    for name in ('setup/run_q2_episode.py', 'sim/materialflow/wet_plc.py', 'plc/wet_line/WetLineControl.st',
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

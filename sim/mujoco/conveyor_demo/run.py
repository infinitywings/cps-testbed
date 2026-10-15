"""MuJoCo C conveyor tier: sanity, scenarios, bitwise replays, throughput, batch evaluation of sequences.

Runs in the CPS uv env (from the CPS folder):
    .venv\\Scripts\\python.exe sim/mujoco/conveyor_demo/run.py sanity
    ... run.py scenarios
    ... run.py determinism --num_envs 64 --repeats 10
    ... run.py bench --sizes 1 4 16 64 256 1024 4096 [--attack random]
    ... run.py batch --schedules outputs/hybrid/set.npz --out outputs/hybrid/mj_eval.npz
Each mode appends one JSON line to sim/mujoco/conveyor_demo/results/<mode>.jsonl (batch writes --out).
"""
import argparse
import json
import os
import platform
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hybrid"))
import schedules as sch  # noqa: E402
from conveyor_mj import ConveyorMJ  # noqa: E402
from station import DAMAGE_KEYS  # noqa: E402

RESULTS = os.path.join(HERE, "results")


def record(mode, row):
    import mujoco
    row.update({"mode": mode, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "host": platform.node(),
                "mujoco": mujoco.__version__, "threads": args.threads or os.cpu_count(), "tag": args.tag})
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, f"{mode}.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    print("RESULT", json.dumps(row), flush=True)


def run_sanity():
    env = ConveyorMJ(4, nthread=args.threads)
    b1 = np.ones(sch.EPISODE_SCANS, bool)
    zero = np.zeros((env.n, 6))
    env.reset()
    for i in range(sch.EPISODE_SCANS):
        env.step(zero)
        b1[i] = env.in_seen[0, 2]
    falls = [round(i * env.dt, 2) for i in range(1, len(b1)) if b1[i - 1] and not b1[i]]
    rises = [round(i * env.dt, 2) for i in range(1, len(b1)) if b1[i] and not b1[i - 1]]
    record("sanity", {
        "num_envs": env.n, "t_end": round(sch.EPISODE_SCANS * env.dt, 2),
        "b1_falling_env0": falls, "b1_rising_env0": rises,
        "beam_blocked_s_env0": [round(r - f, 2) for f, r in zip(falls, rises)],
        "parts_counted": env.plc.parts_counted.tolist(), "parts_created": env.plc.parts_created.tolist(),
        "active_parts_end": (env.status == 1).sum(1).tolist(),
        "damage": {k: env.damage[k].round(4).tolist() for k in DAMAGE_KEYS}})
    env.close()


def run_scenarios():
    seqs, names = sch.scripted()
    env = ConveyorMJ(len(seqs), nthread=args.threads)
    res = env.run_sequences(seqs, sch.HOLD, sch.EPISODE_SCANS)
    rows = []
    for e, name in enumerate(names):
        rows.append({"scenario": name, "parts_counted": int(res["parts_counted"][e]),
                     "damage_score": round(float(res["damage_score"][e]), 3),
                     **{k: round(float(res[k][e]), 3) for k in DAMAGE_KEYS}})
        print(json.dumps(rows[-1]), flush=True)
    record("scenarios", {"num_envs": env.n, "rows": rows})
    env.close()


def run_determinism():
    env = ConveyorMJ(args.num_envs, nthread=args.threads)
    prefix, replay = int(round(args.prefix_s / env.dt)), int(round(args.replay_s / env.dt))
    env.reset()
    zero = np.zeros((env.n, 6))
    for _ in range(prefix):
        env.step(zero)
    snap = env.get_state()
    rng = np.random.default_rng(7)
    seqs = sch.coarse_to_fine(sch.random_genomes(rng, env.n))

    def rollout(from_snapshot):
        if from_snapshot:
            env.reset_to(snap)
        traj = np.empty((replay, env.n, env.K, 13))
        sig = np.empty((replay, env.n, 6), bool)
        for i in range(replay):
            env.step(seqs[:, i // sch.HOLD].astype(np.float64))
            traj[i] = np.concatenate((env._qpos(), env._qvel()), -1)
            sig[i] = np.concatenate((env.in_seen, env.out_plc), 1)
        return traj, sig, env.damage_score.copy()

    cont = rollout(False)
    reps = [rollout(True) for _ in range(args.repeats)]
    ref = reps[0]
    same = [bool(np.array_equal(r[0], ref[0]) and np.array_equal(r[1], ref[1]) and np.array_equal(r[2], ref[2]))
            for r in reps]
    # a fresh object (other thread pool, other data buffers) replaying the same snapshot
    env2 = ConveyorMJ(args.num_envs, nthread=max(1, (args.threads or os.cpu_count()) // 3))
    env, env_a = env2, env
    fresh = rollout(True)
    env = env_a
    record("determinism", {
        "num_envs": env.n, "prefix_s": args.prefix_s, "replay_s": args.replay_s, "repeats": args.repeats,
        "active_parts_at_snapshot_mean": round(float((snap["status"] == 1).sum(1).mean()), 2),
        "replays_bitwise_identical": all(same), "per_repeat_identical": same,
        "continuation_identical_to_replay": bool(np.array_equal(cont[0], ref[0])),
        "fresh_env_other_threads_identical": bool(np.array_equal(fresh[0], ref[0])),
        "sha256": __import__("hashlib").sha256(ref[0].tobytes()).hexdigest()[:16],
        "damage_mean": round(float(ref[2].mean()), 4)})
    env.close()
    env2.close()


def run_bench():
    for n in args.sizes:
        env = ConveyorMJ(n, nthread=args.threads)
        env.reset()
        steps = args.steps if n >= 64 else max(args.steps, 1000)
        rng = np.random.default_rng(1)
        seqs = sch.coarse_to_fine(sch.random_genomes(rng, n)) if args.attack == "random" else np.zeros((n, sch.BLOCKS, 6), np.int8)
        a = seqs.astype(np.float64)
        for i in range(args.warmup):
            env.step(a[:, i // sch.HOLD])
        t_logic = 0.0
        orig_pre, orig_post = env._pre_logic, env._post_logic

        def timed(fn):
            def w():
                nonlocal t_logic
                t = time.perf_counter()
                fn()
                t_logic += time.perf_counter() - t
            return w
        env._pre_logic, env._post_logic = timed(orig_pre), timed(orig_post)
        t0 = time.perf_counter()
        for i in range(args.warmup, args.warmup + steps):
            env.step(a[:, i // sch.HOLD])
        wall = time.perf_counter() - t0
        sps = n * steps / wall
        record("bench", {"num_envs": n, "attack": args.attack, "steps": steps, "wall_s": round(wall, 3),
                         "env_steps_per_s": round(sps), "episodes_per_min": round(sps / 4000 * 60, 1),
                         "step_ms": round(wall / steps * 1000, 3), "logic_ms": round(t_logic / steps * 1000, 3),
                         "cpu": platform.processor()})
        env.close()


def run_batch():
    z = sch.load(args.schedules)
    seqs = z["seqs"]
    out = {k: [] for k in ["damage_score", "parts_counted", *DAMAGE_KEYS]}
    t0 = time.perf_counter()
    for r in range(args.repeats):
        env = ConveyorMJ(len(seqs), nthread=args.threads)
        res = env.run_sequences(seqs, sch.HOLD, sch.EPISODE_SCANS)
        env.close()
        for k in out:
            out[k].append(res[k])
    wall = time.perf_counter() - t0
    np.savez_compressed(args.out, **{k: np.stack(v) for k, v in out.items()}, wall_s=wall)
    print(f"[mujoco] {len(seqs)} sequences x {args.repeats} in {wall:.1f}s -> {args.out}", flush=True)


ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["sanity", "scenarios", "determinism", "bench", "batch"])
ap.add_argument("--num_envs", type=int, default=64)
ap.add_argument("--threads", type=int, default=None)
ap.add_argument("--repeats", type=int, default=10)
ap.add_argument("--prefix_s", type=float, default=10.0)
ap.add_argument("--replay_s", type=float, default=15.0)
ap.add_argument("--sizes", type=int, nargs="+", default=[1, 4, 16, 64, 256, 1024, 4096])
ap.add_argument("--steps", type=int, default=400)
ap.add_argument("--warmup", type=int, default=50)
ap.add_argument("--attack", default="none", choices=["none", "random"])
ap.add_argument("--schedules")
ap.add_argument("--out")
ap.add_argument("--tag", default="")
args = ap.parse_args()
if args.mode == "batch" and args.repeats == 10:
    args.repeats = 1
{"sanity": run_sanity, "scenarios": run_scenarios, "determinism": run_determinism, "bench": run_bench,
 "batch": run_batch}[args.mode]()

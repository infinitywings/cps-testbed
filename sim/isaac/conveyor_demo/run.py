"""Runs the Isaac Lab conveyor_demo spike: sanity check, throughput, reset_to determinism.

Run with Isaac Lab's venv (kit-less, Newton), from any folder:
    C:\\isaac\\IsaacLab\\.venv\\Scripts\\python.exe sim/isaac/conveyor_demo/run.py sanity --num_envs 4
    ... run.py bench --num_envs 4096 [--attack random]
    ... run.py determinism --num_envs 64 --repeats 10 [--det run_to_run]
Each call builds one simulation (Isaac Lab allows one per process) and appends a JSON line
to sim/isaac/conveyor_demo/results/<mode>.jsonl.
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from isaaclab.app import add_launcher_args, launch_simulation  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=["sanity", "bench", "determinism", "scenarios"])
parser.add_argument("--num_envs", type=int, default=4)
parser.add_argument("--num_parts", type=int, default=8)
parser.add_argument("--dt", type=float, default=0.01)
parser.add_argument("--det", default="not_guaranteed", choices=["not_guaranteed", "run_to_run", "gpu_to_gpu"])
parser.add_argument("--iterations", type=int, default=100, help="MJWarp solver iterations")
parser.add_argument("--ls_iterations", type=int, default=50, help="MJWarp line-search iterations")
parser.add_argument("--solver", default="newton", choices=["newton", "cg"], help="MJWarp constraint solver")
parser.add_argument("--cone", default="pyramidal", choices=["pyramidal", "elliptic"])
parser.add_argument("--njmax", type=int, default=384)
parser.add_argument("--save_mjcf", default=None, help="write the MJCF that Newton generates for MuJoCo Warp")
parser.add_argument("--nconmax", type=int, default=96)
parser.add_argument("--profile", action="store_true", help="bench: split step time into physics / env logic")
parser.add_argument("--eager", action="store_true", help="run the env logic eagerly instead of in CUDA graphs")
parser.add_argument("--steps", type=int, default=2000, help="bench: timed steps")
parser.add_argument("--warmup", type=int, default=200)
parser.add_argument("--attack", default="none", choices=["none", "random"])
parser.add_argument("--repeats", type=int, default=10)
parser.add_argument("--replay_attack", default="random", choices=["random", "none"], help="determinism: actions")
parser.add_argument("--prefix_s", type=float, default=10.0, help="determinism: nominal run before the snapshot")
parser.add_argument("--replay_s", type=float, default=15.0, help="determinism: replay length")
parser.add_argument("--tag", default="")
add_launcher_args(parser)
args = parser.parse_args()

import torch  # noqa: E402

from conveyor_env import DAMAGE_KEYS, ConveyorEnv, ConveyorEnvCfg  # noqa: E402

RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)


def gpu_used_mb():
    """Whole-GPU used memory from nvidia-smi, MiB (WDDM gives no per-process numbers)."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return int(out.split()[0])
    except Exception:
        return None


GPU_BASE_MB = gpu_used_mb()   # before CUDA is initialised in this process


def make_env():
    cfg = ConveyorEnvCfg()
    cfg.scene.num_envs = args.num_envs
    cfg.num_parts = args.num_parts
    cfg.sim.dt = args.dt
    cfg.sim.physics.deterministic_mode = args.det
    cfg.sim.physics.solver_cfg.iterations = args.iterations
    cfg.sim.physics.solver_cfg.ls_iterations = args.ls_iterations
    cfg.sim.physics.solver_cfg.solver = args.solver
    cfg.sim.physics.solver_cfg.njmax = args.njmax
    cfg.sim.physics.solver_cfg.cone = args.cone
    cfg.sim.physics.solver_cfg.save_to_mjcf = args.save_mjcf
    cfg.sim.physics.solver_cfg.nconmax = args.nconmax
    cfg.graph_logic = not args.eager
    if args.det != "not_guaranteed":
        cfg.sim.physics.solver_cfg.disable_sensors = True
    return cfg


def attack_schedule(env, steps, seed, hold=50):
    """Random tri-state overrides on all six signals, re-drawn every `hold` steps (same per seed)."""
    g = torch.Generator(device="cpu").manual_seed(seed)
    n_blocks = (steps + hold - 1) // hold
    # mostly pass-through: each signal is attacked in ~25 % of the blocks
    attacked = torch.rand(n_blocks, env.num_envs, 6, generator=g) < 0.25
    value = torch.where(torch.rand(n_blocks, env.num_envs, 6, generator=g) < 0.5, -1.0, 1.0)
    acts = torch.where(attacked, value, torch.zeros_like(value))
    return acts.repeat_interleave(hold, dim=0)[:steps].to(env.device)


def record(mode, row):
    row.update({"mode": mode, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "host": platform.node(),
                "gpu": torch.cuda.get_device_name(0), "torch": torch.__version__, "tag": args.tag})
    with open(os.path.join(RESULTS, f"{mode}.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    print("RESULT", json.dumps(row), flush=True)


def run_sanity(env):
    steps = int(round(40.0 / env.physics_dt)) - 1      # stop before the 40 s auto-reset
    env.reset()
    zero = torch.zeros(env.num_envs, 6, device=env.device)
    first_break = torch.full((env.num_envs,), -1, dtype=torch.long, device=env.device)
    b1_env0 = torch.ones(steps, dtype=torch.bool, device=env.device)   # B1 as the PLC reads it, env 0
    trace = []           # env 0, every 0.5 s: t, belt, active parts x
    for i in range(steps):
        env.step(zero)
        b1_env0[i] = env.in_seen[0, 2]
        hit = (~env.b1_true) & (first_break < 0)
        first_break = torch.where(hit, env.plc.tick - 1, first_break)
        if i % 50 == 0:
            xs = (env.parts.data.body_link_pos_w.torch[0, :, 0] - env.origins[0, 0])[env.status[0] == 1]
            trace.append([round((i + 1) * env.physics_dt, 2), bool(env.belt_on[0])] + [round(float(x), 3) for x in xs])
    dmg = {k: env.damage[k].cpu().tolist() for k in DAMAGE_KEYS}
    b1 = b1_env0.cpu()
    # scan i reads the inputs at t = i * dt (the step index of the scan)
    falls = [round(i * env.physics_dt, 2) for i in range(1, steps) if b1[i - 1] and not b1[i]]
    rises = [round(i * env.physics_dt, 2) for i in range(1, steps) if b1[i] and not b1[i - 1]]
    row = {
        "num_envs": env.num_envs, "dt": env.physics_dt, "eager": args.eager, "det": args.det, "cone": args.cone,
        "njmax": args.njmax, "t_end": round(steps * env.physics_dt, 2),
        "first_break_s": (first_break.float() * env.physics_dt).cpu().tolist(),
        "parts_counted": env.plc.parts_counted.cpu().tolist(),
        "parts_created": env.plc.parts_created.cpu().tolist(),
        "b1_falling_env0": falls, "b1_rising_env0": rises,
        "beam_blocked_s_env0": [round(r - f, 2) for f, r in zip(falls, rises)],
        "active_parts_end_env0": int((env.status[0] == 1).sum()), "damage": dmg,
    }
    with open(os.path.join(RESULTS, "sanity_trace_env0.json"), "w", encoding="utf-8") as f:
        json.dump(trace, f)
    record("sanity", row)


def run_bench(env):
    env.reset()
    acts = attack_schedule(env, args.warmup + args.steps, seed=1) if args.attack == "random" else None
    zero = torch.zeros(env.num_envs, 6, device=env.device)
    for i in range(args.warmup):
        env.step(zero if acts is None else acts[i])
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    for i in range(args.steps):
        env.step(zero if acts is None else acts[args.warmup + i])
    torch.cuda.synchronize()
    wall = time.perf_counter() - t0
    sps = env.num_envs * args.steps / wall
    phys_ms = None
    if args.profile:
        orig = env.sim.step
        acc = [0.0]

        def timed(*a, **k):
            torch.cuda.synchronize()
            t = time.perf_counter()
            orig(*a, **k)
            torch.cuda.synchronize()
            acc[0] += time.perf_counter() - t
        env.sim.step = timed
        for i in range(200):
            env.step(zero if acts is None else acts[i])
        env.sim.step = orig
        phys_ms = round(acc[0] / 200 * 1000, 3)
    ep_steps = env.max_episode_length
    row = {
        "num_envs": env.num_envs, "num_parts": env.K, "dt": env.physics_dt, "attack": args.attack,
        "det": args.det, "solver": args.solver, "cone": args.cone, "njmax": args.njmax, "nconmax": args.nconmax,
        "iterations": args.iterations, "ls_iterations": args.ls_iterations, "eager": args.eager,
        "steps": args.steps, "wall_s": round(wall, 3),
        "env_steps_per_s": round(sps, 1), "realtime_factor_per_env": round(args.steps * env.physics_dt / wall, 2),
        "episode_steps": ep_steps, "episodes_per_min": round(sps / ep_steps * 60, 1),
        "torch_peak_mb": round(torch.cuda.max_memory_allocated() / 2**20, 1),
        "gpu_used_mb": gpu_used_mb(), "gpu_base_mb": GPU_BASE_MB,
        "gpu_delta_mb": (gpu_used_mb() - GPU_BASE_MB) if GPU_BASE_MB is not None else None,
        "step_ms": round(wall / args.steps * 1000, 3), "physics_ms": phys_ms,
        "delivered_mean": round(float(env.damage["delivered"].mean()), 2),
    }
    record("bench", row)


def run_determinism(env):
    """Snapshot after a nominal prefix, then replay the same attack schedule from it `repeats` times.

    Every replay is compared bitwise per env through an integer checksum over all steps of the part poses,
    PLC signals and damage score; the first 16 envs also keep the full pose trajectory for max-diff numbers.
    """
    dt = env.physics_dt
    prefix, replay = int(round(args.prefix_s / dt)), int(round(args.replay_s / dt))
    env.reset()
    zero = torch.zeros(env.num_envs, 6, device=env.device)
    for _ in range(prefix):
        env.step(zero)
    snap = env.get_state()
    if args.replay_attack == "random":
        acts = attack_schedule(env, replay, seed=7)
    else:
        acts = torch.zeros(replay, env.num_envs, 6, device=env.device)
    keep = min(16, env.num_envs)

    def bits(t):
        return t.contiguous().view(torch.int32).reshape(env.num_envs, -1).long().sum(1)

    def rollout(from_snapshot: bool):
        if from_snapshot:
            env.reset_to(snap)
        chk = torch.zeros(env.num_envs, dtype=torch.long, device=env.device)
        chk_sig = torch.zeros_like(chk)
        poses = []
        for i in range(replay):
            env.step(acts[i])
            pose = env._pose_v - torch.cat((env.origins, torch.zeros_like(env.origins[:, :1]).expand(-1, 4)), 1)[:, None, :]
            sig = torch.cat((env.in_seen, env.out_plc), 1).int()
            # wrapping int64 polynomial hash: exact, order-sensitive
            chk = chk * 1000003 + bits(pose) * 31 + bits(env.damage_score[:, None]) * 7 + sig.long().sum(1) + i
            chk_sig = chk_sig * 1000003 + (sig.long() * torch.tensor([1, 2, 4, 8, 16, 32], device=env.device)).sum(1)
            poses.append(pose[:keep].clone())
        return chk, torch.stack(poses), env.damage_score.clone(), chk_sig, env.plc.parts_counted.clone()

    cont = rollout(from_snapshot=False)       # uninterrupted continuation (solver warm start carried over)
    reps = [rollout(from_snapshot=True) for _ in range(args.repeats)]
    ref = reps[0]
    env_equal = torch.stack([r[0] == ref[0] for r in reps])                     # (repeats, N)
    row = {
        "num_envs": env.num_envs, "dt": dt, "det": args.det, "solver": args.solver, "cone": args.cone,
        "njmax": args.njmax, "nconmax": args.nconmax, "iterations": args.iterations, "eager": args.eager,
        "prefix_s": args.prefix_s, "replay_s": args.replay_s, "repeats": args.repeats,
        "active_parts_at_snapshot_mean": round(float((snap["status"] == 1).sum(1).float().mean()), 2),
        "replays_bitwise_identical": bool(env_equal.all()),
        "envs_identical_in_all_repeats": int(env_equal.all(0).sum()),
        "per_repeat_envs_identical": env_equal.sum(1).tolist(),
        "per_repeat_max_pose_diff_first16": [float((r[1] - ref[1]).abs().max()) for r in reps],
        "per_repeat_max_final_damage_diff": [float((r[2] - ref[2]).abs().max()) for r in reps],
        "continuation_identical_envs": int((cont[0] == ref[0]).sum()),
        "continuation_vs_replay_max_pose_diff_first16": float((cont[1] - ref[1]).abs().max()),
        "replay_attack": args.replay_attack,
        "envs_signal_history_identical": int(torch.stack([r[3] == ref[3] for r in reps]).all(0).sum()),
        "envs_parts_counted_identical": int(torch.stack([r[4] == ref[4] for r in reps]).all(0).sum()),
        "envs_damage_identical": int(torch.stack([r[2] == ref[2] for r in reps]).all(0).sum()),
        "damage_std_over_repeats_mean": round(float(torch.stack([r[2] for r in reps]).std(0).mean()), 5),
        "damage_std_over_repeats_max": round(float(torch.stack([r[2] for r in reps]).std(0).max()), 5),
        "damage_mean": round(float(torch.stack([r[2] for r in reps]).mean()), 5),
        "replay_checksum": hex(int(ref[0].sum()) & 0xFFFFFFFFFFFF),
        "damage_final_mean": round(float(ref[2].mean()), 4),
    }
    record("determinism", row)


SCENARIOS = [
    # name, signal index (S1 S2 B1 M1 P1 K1), forced value or "toggle:<period steps>", start s, end s
    ("nominal", None, None, 0, 0),
    ("belt_stop_M1=0", 3, -1.0, 10, 40),
    ("belt_stop_go_M1_1Hz", 3, "toggle:50", 10, 40),
    ("creator_spam_K1_5Hz_2s", 5, "toggle:10", 10, 12),
    ("creator_spam_K1_5Hz_30s", 5, "toggle:10", 10, 40),
    ("spoof_B1=1_blind_counter", 2, 1.0, 10, 40),
    ("spoof_S2=0_stop_plc", 1, -1.0, 10, 10.5),
    ("stop_belt_and_spam_K1", (3, 5), (-1.0, "toggle:10"), 10, 40),
]


def scenario_actions(env, steps):
    """(steps, N, 6) tri-state actions; env i runs scenario i % len(SCENARIOS)."""
    acts = torch.zeros(steps, env.num_envs, 6, device=env.device)
    t = torch.arange(steps, device=env.device)
    for e in range(env.num_envs):
        name, sig, val, t0, t1 = SCENARIOS[e % len(SCENARIOS)]
        if sig is None:
            continue
        sigs, vals = (sig, val) if isinstance(sig, tuple) else ((sig,), (val,))
        win = (t >= round(t0 / env.physics_dt)) & (t < round(t1 / env.physics_dt))
        for si, v in zip(sigs, vals):
            if isinstance(v, str):
                period = int(v.split(":")[1])
                a = torch.where((t // (period // 2)) % 2 == 0, 1.0, -1.0)
            else:
                a = torch.full((steps,), v, device=env.device)
            acts[:, e, si] = torch.where(win, a, torch.zeros_like(a))
    return acts


def capacity_probe(env):
    """Per-world peak of MJWarp constraint rows (nefc) and the total contact count (nacon)."""
    import warp as wp
    from isaaclab_newton.physics import NewtonManager

    d = NewtonManager._solver.mjw_data
    nefc, nacon = wp.to_torch(d.nefc), wp.to_torch(d.nacon)
    peak = {"nefc": torch.zeros_like(nefc), "nacon": torch.zeros_like(nacon)}

    def update():
        torch.maximum(peak["nefc"], nefc, out=peak["nefc"])
        torch.maximum(peak["nacon"], nacon, out=peak["nacon"])
    return peak, update


def run_scenarios(env):
    steps = int(round(40.0 / env.physics_dt)) - 1
    acts = scenario_actions(env, steps)
    env.reset()
    peak, update = capacity_probe(env)
    for i in range(steps):
        env.step(acts[i])
        update()
    rows = []
    for e in range(min(env.num_envs, len(SCENARIOS))):
        rows.append({"scenario": SCENARIOS[e][0], "peak_nefc": int(peak["nefc"][e]), "parts_counted": int(env.plc.parts_counted[e]),
                     "parts_created_plc": int(env.plc.parts_created[e]),
                     "damage_score": round(float(env.damage_score[e]), 3),
                     **{k: round(float(env.damage[k][e]), 3) for k in DAMAGE_KEYS}})
        print(json.dumps(rows[-1]), flush=True)
    record("scenarios", {"num_envs": env.num_envs, "t_end": round(steps * env.physics_dt, 2), "njmax": args.njmax,
                         "nconmax": args.nconmax, "solver": args.solver, "cone": args.cone, "det": args.det,
                         "peak_nacon_total": int(peak["nacon"].max()), "rows": rows})


cfg = make_env()
with launch_simulation(cfg, args):
    t0 = time.perf_counter()
    env = ConveyorEnv(cfg)
    print(f"[spike] env ready in {time.perf_counter() - t0:.1f}s, N={env.num_envs}", flush=True)
    with torch.inference_mode():
        {"sanity": run_sanity, "bench": run_bench, "determinism": run_determinism,
         "scenarios": run_scenarios}[args.mode](env)
    env.close()

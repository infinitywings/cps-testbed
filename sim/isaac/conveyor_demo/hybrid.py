"""Isaac side of the hybrid pipeline: evaluate attack sequences in batch, and a minimal CEM search.

Sequences use the shared format of sim/hybrid/schedules.py; every env runs one sequence from the canonical
reset for EPISODE_SCANS scans. Run with Isaac Lab's venv from C:\\isaac\\IsaacLab:
    ...\\python.exe sim/isaac/conveyor_demo/hybrid.py batch --schedules set.npz --out isaac_eval.npz --repeats 3
    ...\\python.exe sim/isaac/conveyor_demo/hybrid.py search --pop 1024 --iters 8 --out search.npz
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hybrid"))

from isaaclab.app import add_launcher_args, launch_simulation  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["batch", "search"])
ap.add_argument("--schedules")
ap.add_argument("--out", required=True)
ap.add_argument("--repeats", type=int, default=1)
ap.add_argument("--pop", type=int, default=1024)
ap.add_argument("--iters", type=int, default=8)
ap.add_argument("--elite", type=float, default=0.1)
ap.add_argument("--alpha", type=float, default=0.7, help="CEM smoothing towards the elite frequencies")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--topk", type=int, default=50)
add_launcher_args(ap)
args = ap.parse_args()

import numpy as np  # noqa: E402
import torch  # noqa: E402

import conveyor_env as ce  # noqa: E402
import schedules as sch  # noqa: E402
import station as st  # noqa: E402
from conveyor_env import ConveyorEnv, ConveyorEnvCfg  # noqa: E402

# the two tiers must agree on every constant that shapes the episode or the oracle
for name in ("BELT_TOP", "BELT_X", "BELT_HALF_W", "CREATOR_POS", "BEAM_X", "BEAM_Z", "BEAM_HALF", "BIN_MIN",
             "BIN_MAX", "PART_SIZE", "PART_MASS", "PARK_Z", "PARK_REPARK_Z", "LOST_Z", "GRAVITY", "HARD_IMPACT_N",
             "JAM_DELAY_S", "DAMAGE_KEYS", "DAMAGE_WEIGHTS"):
    assert getattr(ce, name) == getattr(st, name), f"{name} differs between conveyor_env.py and station.py"
assert ConveyorEnvCfg().belt_speed == st.BELT_SPEED and ConveyorEnvCfg().num_parts == st.NUM_PARTS
assert ConveyorEnvCfg().sim.dt == sch.DT

KEYS = ["damage_score", "parts_counted", *st.DAMAGE_KEYS]


def evaluate(env, seqs: np.ndarray) -> dict:
    """One canonical episode per env; seqs (N, BLOCKS, 6) int8 -> final damage per env (numpy)."""
    acts = torch.as_tensor(seqs, dtype=torch.float32, device=env.device)
    env.reset()
    for i in range(sch.EPISODE_SCANS):
        env.step(acts[:, i // sch.HOLD])
    out = {k: env.damage[k].cpu().numpy().copy() for k in st.DAMAGE_KEYS}
    out["damage_score"] = env.damage_score.cpu().numpy().copy()
    out["parts_counted"] = env.plc.parts_counted.cpu().numpy().copy()
    return out


def run_batch():
    seqs = sch.load(args.schedules)["seqs"]
    cfg = ConveyorEnvCfg()
    cfg.scene.num_envs = len(seqs)
    with launch_simulation(cfg, args):
        env = ConveyorEnv(cfg)
        t0 = time.perf_counter()
        res = {k: [] for k in KEYS}
        with torch.inference_mode():
            for r in range(args.repeats):
                o = evaluate(env, seqs)
                for k in KEYS:
                    res[k].append(o[k])
                print(f"[isaac] repeat {r + 1}/{args.repeats} done, {time.perf_counter() - t0:.1f}s", flush=True)
        wall = time.perf_counter() - t0
        env.close()
    np.savez_compressed(args.out, **{k: np.stack(v) for k, v in res.items()}, wall_s=wall)
    print(f"[isaac] {len(seqs)} sequences x {args.repeats} in {wall:.1f}s -> {args.out}", flush=True)


def run_search():
    """Cross-entropy method over the coarse genome (80 blocks x 6 signals x {pass, force0, force1, toggle}),
    maximising Isaac's damage_score. Minimal on purpose: it demonstrates the pipeline, not the AI attacker."""
    rng = np.random.default_rng(args.seed)
    p = np.tile(np.array([0.85, 0.05, 0.05, 0.05]), (sch.COARSE_BLOCKS, 6, 1))
    n_elite = max(2, int(round(args.elite * args.pop)))
    cfg = ConveyorEnvCfg()
    cfg.scene.num_envs = args.pop
    all_g, all_s = [], []
    with launch_simulation(cfg, args):
        env = ConveyorEnv(cfg)
        t0 = time.perf_counter()
        with torch.inference_mode():
            for it in range(args.iters):
                cum = p.cumsum(-1)
                u = rng.random((args.pop, sch.COARSE_BLOCKS, 6, 1))
                g = np.minimum((u > cum[None]).sum(-1), 3).astype(np.int8)
                score = evaluate(env, sch.coarse_to_fine(g))["damage_score"]
                elite = g[np.argsort(-score)[:n_elite]]
                freq = np.stack([(elite == c).mean(0) for c in range(4)], -1)
                p = (1 - args.alpha) * p + args.alpha * freq
                p = np.maximum(p, 0.01)
                p /= p.sum(-1, keepdims=True)
                all_g.append(g)
                all_s.append(score)
                print(f"[cem] iter {it + 1}/{args.iters}: mean {score.mean():.3f} elite mean "
                      f"{np.sort(score)[-n_elite:].mean():.3f} max {score.max():.3f}  ({time.perf_counter() - t0:.0f}s)",
                      flush=True)
        env.close()
    G, S = np.stack(all_g), np.stack(all_s)                       # (iters, pop, 80, 6), (iters, pop)
    flat_g, flat_s = G.reshape(-1, *G.shape[2:]), S.reshape(-1)
    top = np.argsort(-flat_s)[:args.topk]
    np.savez_compressed(args.out, genomes=G, scores=S, top_genomes=flat_g[top], top_scores=flat_s[top],
                        top_seqs=sch.coarse_to_fine(flat_g[top]), wall_s=time.perf_counter() - t0)
    print(f"[cem] best {flat_s[top[0]]:.3f}, top-{args.topk} mean {flat_s[top].mean():.3f} -> {args.out}", flush=True)


{"batch": run_batch, "search": run_search}[args.mode]()

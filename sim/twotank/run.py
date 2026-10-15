"""Checks for the two-tank station; each mode appends one JSON line to results/<mode>.jsonl.

    .venv/Scripts/python.exe sim/twotank/run.py sanity        # 1 h nominal: recipe cycles, ranges, no damage
    .venv/Scripts/python.exe sim/twotank/run.py attacks       # scripted library -> damage channels
    .venv/Scripts/python.exe sim/twotank/run.py determinism   # reset_to replays, batch independence
    .venv/Scripts/python.exe sim/twotank/run.py bench         # world-seconds per wall-second vs N
"""
import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import attacks  # noqa: E402
from env import NS, TwoTankEnv  # noqa: E402
from station import MODES, TELEMETRY  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["sanity", "attacks", "determinism", "bench"])
ap.add_argument("--seed", type=int, default=7)
args = ap.parse_args()
RESULTS = os.path.join(HERE, "results")


def emit(obj):
    obj = {"mode": args.mode, "time": time.strftime("%Y-%m-%d %H:%M:%S"), **obj}
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, f"{args.mode}.jsonl"), "a") as f:
        f.write(json.dumps(obj) + "\n")
    print("RESULT", json.dumps(obj))


def random_attack(n, seconds, rng):
    """Dense random analog/boolean overrides, for the replay tests."""
    mode, val = attacks.empty(n, seconds)
    m = rng.integers(0, 5, mode.shape) * (rng.random(mode.shape) < 0.05)
    mode[:] = m.astype(np.int8)
    val[:] = rng.normal(0, 20, val.shape)
    return mode, val


if args.mode == "sanity":
    e = TwoTankEnv([args.seed, args.seed + 1])
    r = e.run(3600)
    tel = r["telemetry"]
    col = {n: i for i, n in enumerate(TELEMETRY)}
    out = {"worlds": 2, "seconds": 3600}
    for w in range(2):
        mode = tel[w, :, col["MODE"]].astype(int)
        ch = np.flatnonzero(np.diff(mode)) + 1
        out[f"w{w}_timeline"] = [(int(i), MODES[mode[i]]) for i in ch]
        out[f"w{w}_batches"] = int(np.sum(mode[ch] == 0))
        out[f"w{w}_ranges"] = {n: [float(tel[w, :, col[n]].min()), float(tel[w, :, col[n]].max())] for n in TELEMETRY}
        out[f"w{w}_damage"] = {k: float(v[w]) for k, v in r["damage"].items()}
    emit(out)

elif args.mode == "attacks":
    names = ["nominal"] + list(attacks.SCRIPTED)
    T = 1800
    mode, val = attacks.empty(len(names), T)
    for w, name in enumerate(names[1:], 1):
        mv, t0, t1 = attacks.SCRIPTED[name]
        attacks.apply(mode, val, w, mv, t0, t1)
    e = TwoTankEnv([args.seed] * len(names))           # same plant for every row, only the attack differs
    r = e.run(T, mode, val, log=False)
    emit({"seconds": T, "seed": args.seed, "rows": [
        {"attack": n, "score": round(float(r["damage_score"][w]), 3),
         **{k: round(float(v[w]), 3) for k, v in r["damage"].items()}} for w, n in enumerate(names)]})

elif args.mode == "determinism":
    rng = np.random.default_rng(0)
    n, prefix, replay, reps = 16, 600, 300, 5
    e = TwoTankEnv(np.arange(100, 100 + n))
    e.run(prefix, log=False)
    snap = e.get_state()
    mode, val = random_attack(n, replay, rng)
    ref = e.run(replay, mode, val)
    same = []
    for _ in range(reps):
        e.reset_to(snap)
        o = e.run(replay, mode, val)
        same.append(bool(np.array_equal(o["telemetry"], ref["telemetry"]) and all(
            np.array_equal(o["damage"][k], ref["damage"][k]) for k in o["damage"])))
    # batch independence: world 3 alone (its own seed and attack) equals world 3 in the batch
    solo = TwoTankEnv([103])
    solo.run(prefix, log=False)
    o1 = solo.run(replay, mode[3:4], val[3:4])
    alone = bool(np.array_equal(o1["telemetry"][0], ref["telemetry"][3]))
    # permuted restore: world i takes world j's state
    perm = rng.permutation(n)
    e2 = TwoTankEnv(np.arange(100, 100 + n)[perm])
    snap_p = {k: (v[perm] if isinstance(v, np.ndarray) else {kk: vv[perm] for kk, vv in v.items()})
              for k, v in snap.items()}
    e2.reset_to(snap_p)
    o2 = e2.run(replay, mode[perm], val[perm])
    permuted = bool(np.array_equal(o2["telemetry"], ref["telemetry"][perm]))
    emit({"worlds": n, "prefix_s": prefix, "replay_s": replay, "repeats": reps, "replays_bitwise": same,
          "batch_independent": alone, "permuted_restore": permuted, "attack_cells": int((mode != 0).sum()),
          "damage_mean": float(ref["damage_score"].mean())})

elif args.mode == "bench":
    rows = []
    for n in (1, 16, 64, 256, 1024, 4096):
        e = TwoTankEnv(np.arange(n))
        e.run(30, log=False)
        t0 = time.perf_counter()
        e.run(120, log=False)
        wall = time.perf_counter() - t0
        rows.append({"n": n, "scan_ms": round(wall / 1200 * 1000, 3), "world_s_per_wall_s": round(n * 120 / wall, 1),
                     "world_h_per_wall_min": round(n * 120 / wall * 60 / 3600, 1)})
        print(rows[-1], flush=True)
    emit({"rows": rows})

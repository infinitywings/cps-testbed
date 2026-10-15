"""Generate a GDN dataset (upstream layout: list.txt, train.csv, test.csv) from the two-tank ODE tier.

    .venv/Scripts/python.exe sim/twotank/generate.py --out outputs/twotank_gdn/v1

train.csv: clean operation of --train-worlds stations for --train-hours each, concatenated (world boundaries
listed in meta.json). test.csv: other stations (different seeds) with scripted attacks from attacks.SCRIPTED
inserted every --attack-every seconds (random type, start jitter, duration capped), column `attack` = 1 while
any override is active. meta.json records every attack instance with the damage it caused; damage.npz holds
the cumulative damage score per test row. Rows are 1 Hz telemetry in station.TELEMETRY order (HMI view).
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
from env import TwoTankEnv  # noqa: E402
from station import TELEMETRY  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--train-worlds", type=int, default=16)
ap.add_argument("--train-hours", type=float, default=3.0)
ap.add_argument("--test-worlds", type=int, default=8)
ap.add_argument("--test-hours", type=float, default=3.0)
ap.add_argument("--attack-every", type=float, default=1800.0)
ap.add_argument("--max-attack-s", type=float, default=600.0)
ap.add_argument("--seed", type=int, default=0)
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)
rng = np.random.default_rng(args.seed)
FMT = ["%d"] + ["%.3f"] * len(TELEMETRY) + ["%d"]


def write(path, tel, lab):
    rows = tel.reshape(-1, tel.shape[-1])
    data = np.column_stack((np.arange(len(rows)), rows, lab.reshape(-1).astype(int)))
    np.savetxt(path, data, delimiter=",", fmt=FMT, header=",".join(("timestamp",) + TELEMETRY + ("attack",)),
               comments="")


t0 = time.perf_counter()
# ---- train: clean
tr_seeds = np.arange(args.train_worlds) + 10_000 * (args.seed + 1)
e = TwoTankEnv(tr_seeds)
r = e.run(args.train_hours * 3600)
write(os.path.join(args.out, "train.csv"), r["telemetry"], r["attack"])
train_damage = float(r["damage_score"].max())
print(f"train: {r['telemetry'].shape} in {time.perf_counter() - t0:.0f}s, max damage {train_damage}", flush=True)

# ---- test: scripted attacks at random times
te_seeds = np.arange(args.test_worlds) + 10_000 * (args.seed + 1) + 5_000
T = args.test_hours * 3600
mode, val = attacks.empty(args.test_worlds, T)
names = list(attacks.SCRIPTED)
instances = []
for w in range(args.test_worlds):
    start = 600.0
    while start + 60 < T:
        name = names[rng.integers(len(names))]
        moves, a0, a1 = attacks.SCRIPTED[name]
        t0a = start + float(rng.uniform(0, args.attack_every / 3))
        t1a = min(t0a + min(a1 - a0, args.max_attack_s), T)
        attacks.apply(mode, val, w, moves, t0a, t1a)
        instances.append({"world": w, "attack": name, "t0": t0a, "t1": t1a})
        start += args.attack_every
e = TwoTankEnv(te_seeds)
r = e.run(T, mode, val)
write(os.path.join(args.out, "test.csv"), r["telemetry"], r["attack"])
dmg = r["damage_score_t"]
rows_per_world = r["telemetry"].shape[1]
for inst in instances:
    w, i0, i1 = inst["world"], int(inst["t0"]), min(int(inst["t1"]) + 300, rows_per_world - 1)   # +5 min aftermath
    inst["damage"] = round(float(dmg[w, i1] - dmg[w, max(i0 - 1, 0)]), 3)
    inst["row0"], inst["row1"] = w * rows_per_world + int(inst["t0"]), w * rows_per_world + int(inst["t1"])
np.savez_compressed(os.path.join(args.out, "damage.npz"), damage_score_t=dmg)

with open(os.path.join(args.out, "list.txt"), "w") as f:
    f.write("\n".join(TELEMETRY) + "\n")
meta = {"train_seeds": tr_seeds.tolist(), "test_seeds": te_seeds.tolist(), "rows_per_train_world":
        int(args.train_hours * 3600), "rows_per_test_world": rows_per_world, "train_max_damage": train_damage,
        "attack_rows_fraction": float(r["attack"].mean()), "instances": instances, "args": vars(args)}
json.dump(meta, open(os.path.join(args.out, "meta.json"), "w"), indent=1)
print(f"test: {r['telemetry'].shape}, {len(instances)} attacks, {100 * r['attack'].mean():.1f} % attacked rows, "
      f"total {time.perf_counter() - t0:.0f}s -> {args.out}", flush=True)

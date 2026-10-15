"""Generate a GDN dataset (upstream layout: list.txt, train.csv, test.csv) from the two-tank ODE tier.

    .venv/Scripts/python.exe sim/twotank/generate.py --out outputs/twotank_gdn/v3                 # episodes (default)
    .venv/Scripts/python.exe sim/twotank/generate.py --out ... --protocol continuous             # SWaT-style

train.csv: clean operation of --train-worlds stations for --train-hours each, concatenated.

--protocol episodes (default): every attack runs in its own fresh episode, starting from a normal plant.
  test.csv : --episodes-per-attack episodes per scripted attack, --episode-s long, attack starting at a random
             time in [--attack-start-min, --attack-start-max] s, duration capped at --max-attack-s; label
             `attack` = 1 while an override is active.
  clean.csv: --clean-worlds clean stations for --clean-hours each (same format, attack = 0), for false alarms.
--protocol continuous: one long test run per station with an attack every --attack-every s. The plant
  carries each attack's aftermath (cold make-up water, ...) into the next "clean" period, so clean-period
  alarms there are not false alarms; kept for comparison with SWaT-style test sets.

meta.json lists every attack instance (world/episode, t0, t1, rows, damage); damage.npz holds the cumulative
damage score per test row at 1 Hz. Rows are 1 Hz telemetry in station.TELEMETRY order (HMI view).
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
ap.add_argument("--protocol", choices=["episodes", "continuous"], default="episodes")
ap.add_argument("--train-worlds", type=int, default=16)
ap.add_argument("--train-hours", type=float, default=3.0)
ap.add_argument("--episodes-per-attack", type=int, default=4)
ap.add_argument("--episode-s", type=float, default=2700.0)
ap.add_argument("--attack-start-min", type=float, default=900.0)
ap.add_argument("--attack-start-max", type=float, default=1500.0)
ap.add_argument("--clean-worlds", type=int, default=8)
ap.add_argument("--clean-hours", type=float, default=3.0)
ap.add_argument("--test-worlds", type=int, default=8)          # continuous protocol
ap.add_argument("--test-hours", type=float, default=3.0)       # continuous protocol
ap.add_argument("--attack-every", type=float, default=1800.0)  # continuous protocol
ap.add_argument("--max-attack-s", type=float, default=600.0)
ap.add_argument("--seed", type=int, default=0)
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)
rng = np.random.default_rng(args.seed)
FMT = ["%d"] + ["%.3f"] * len(TELEMETRY) + ["%d"]
base = 10_000 * (args.seed + 1)


def write(path, tel, lab):
    rows = tel.reshape(-1, tel.shape[-1])
    data = np.column_stack((np.arange(len(rows)), rows, lab.reshape(-1).astype(int)))
    np.savetxt(path, data, delimiter=",", fmt=FMT, header=",".join(("timestamp",) + TELEMETRY + ("attack",)),
               comments="")


def finish(instances, r, rows_per_world):
    dmg = r["damage_score_t"]
    for inst in instances:
        w, i0 = inst["world"], int(inst["t0"])
        i1 = min(int(inst["t1"]) + 300, rows_per_world - 1)               # +5 min aftermath
        inst["damage"] = round(float(dmg[w, i1] - dmg[w, max(i0 - 1, 0)]), 3)
        inst["row0"], inst["row1"] = w * rows_per_world + int(inst["t0"]), w * rows_per_world + int(inst["t1"])
    np.savez_compressed(os.path.join(args.out, "damage.npz"), damage_score_t=dmg)


t0 = time.perf_counter()
tr_seeds = np.arange(args.train_worlds) + base
e = TwoTankEnv(tr_seeds)
r = e.run(args.train_hours * 3600)
write(os.path.join(args.out, "train.csv"), r["telemetry"], r["attack"])
meta = {"protocol": args.protocol, "train_seeds": tr_seeds.tolist(), "rows_per_train_world": r["telemetry"].shape[1],
        "train_max_damage": float(r["damage_score"].max()), "args": vars(args)}
print(f"train: {r['telemetry'].shape} in {time.perf_counter() - t0:.0f}s", flush=True)

names = list(attacks.SCRIPTED)
instances = []
if args.protocol == "episodes":
    n_ep = len(names) * args.episodes_per_attack
    T = args.episode_s
    mode, val = attacks.empty(n_ep, T)
    for k in range(n_ep):
        name = names[k % len(names)]
        moves, a0, a1 = attacks.SCRIPTED[name]
        t0a = float(rng.uniform(args.attack_start_min, args.attack_start_max))
        t1a = min(t0a + min(a1 - a0, args.max_attack_s), T)
        attacks.apply(mode, val, k, moves, t0a, t1a)
        instances.append({"world": k, "attack": name, "t0": t0a, "t1": t1a})
    te_seeds = np.arange(n_ep) + base + 5_000
    r = TwoTankEnv(te_seeds).run(T, mode, val)
    write(os.path.join(args.out, "test.csv"), r["telemetry"], r["attack"])
    finish(instances, r, r["telemetry"].shape[1])
    meta.update({"test_seeds": te_seeds.tolist(), "rows_per_test_world": r["telemetry"].shape[1]})
    cl_seeds = np.arange(args.clean_worlds) + base + 8_000
    rc = TwoTankEnv(cl_seeds).run(args.clean_hours * 3600)
    write(os.path.join(args.out, "clean.csv"), rc["telemetry"], rc["attack"])
    meta.update({"clean_seeds": cl_seeds.tolist(), "rows_per_clean_world": rc["telemetry"].shape[1],
                 "clean_max_damage": float(rc["damage_score"].max())})
else:
    te_seeds = np.arange(args.test_worlds) + base + 5_000
    T = args.test_hours * 3600
    mode, val = attacks.empty(args.test_worlds, T)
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
    r = TwoTankEnv(te_seeds).run(T, mode, val)
    write(os.path.join(args.out, "test.csv"), r["telemetry"], r["attack"])
    finish(instances, r, r["telemetry"].shape[1])
    meta.update({"test_seeds": te_seeds.tolist(), "rows_per_test_world": r["telemetry"].shape[1]})

with open(os.path.join(args.out, "list.txt"), "w") as f:
    f.write("\n".join(TELEMETRY) + "\n")
meta.update({"attack_rows_fraction": float(r["attack"].mean()), "instances": instances})
json.dump(meta, open(os.path.join(args.out, "meta.json"), "w"), indent=1)
print(f"test: {r['telemetry'].shape}, {len(instances)} attacks, {100 * r['attack'].mean():.1f} % attacked rows, "
      f"total {time.perf_counter() - t0:.0f}s -> {args.out}", flush=True)

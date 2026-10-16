"""Data validity check (Turrin et al., CPSIoTSec 2020): clean data from different seed ranges must look alike.

    .venv/Scripts/python.exe sim/twotank/check_data.py [--hours 3] [--worlds 8]

Generates clean 10 s data for the GDN-training seeds (10000+), the clean evaluation seeds (18000+), the
threshold-calibration seeds (19000+) and the attack-search plants after warm-up (21000+), and reports per
feature the two-sample Kolmogorov-Smirnov statistic of every set against training. A shift here is a
simulator or scenario bug (like the missing make-up water was), not a detector failure. Constant features
are listed too, since they can leak labels or break scalers.
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy.stats import ks_2samp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from env import TwoTankEnv  # noqa: E402
from station import TELEMETRY  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--hours", type=float, default=3.0)
ap.add_argument("--worlds", type=int, default=8)
ap.add_argument("--warn", type=float, default=0.1, help="KS statistic above which a feature is flagged")
ap.add_argument("--out", default=os.path.join(HERE, "results", "check_data.json"))
args = ap.parse_args()

SETS = {"train": 10000, "clean_eval": 18000, "calibration": 19000, "search_plants": 21000}


def clean(base):
    tel = TwoTankEnv(np.arange(args.worlds) + base).run(args.hours * 3600)["telemetry"]
    p, t, f = tel.shape
    n = t // 10
    x = np.median(tel[:, : n * 10].reshape(p, n, 10, f), axis=2)
    return x.reshape(-1, f)


data = {k: clean(b) for k, b in SETS.items()}
ref = data["train"]
out = {"hours_per_world": args.hours, "worlds": args.worlds, "sets": {}}
for k, x in data.items():
    if k == "train":
        continue
    ks = {n: float(ks_2samp(ref[:, j], x[:, j]).statistic) for j, n in enumerate(TELEMETRY)}
    flagged = {n: round(v, 3) for n, v in ks.items() if v > args.warn}
    out["sets"][k] = {"ks": ks, "max": max(ks.values()), "flagged": flagged}
    print(f"{k:14s} max KS {max(ks.values()):.3f}  flagged > {args.warn}: {flagged or 'none'}")
const = [n for j, n in enumerate(TELEMETRY) if np.ptp(ref[:, j]) == 0]
out["constant_in_train"] = const
print("constant in clean training data:", const)
json.dump(out, open(args.out, "w"), indent=1)

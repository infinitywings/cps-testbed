"""Fit the baseline detectors on the GDN training data and calibrate their thresholds like calibrate.py.

    .venv/Scripts/python.exe sim/bench/calibrate_baselines.py [--train outputs/twotank_gdn/v3_ds10/train.csv]

Same calibration plants (seeds 19000+, 8 x 3 h clean, 10 s medians) and budgets as the GDN thresholds, so all
detectors are compared at equal false-alarm rates. Writes sim/bench/results/thresholds_baselines.json.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "twotank"))
import baselines as bl  # noqa: E402
from env import TwoTankEnv  # noqa: E402
from station import TELEMETRY  # noqa: E402

CAL_SEEDS = np.arange(8) + 19000
CAL_HOURS = 3.0
BUDGETS = (0.125, 0.25, 0.5)
KINDS = ("simple", "minmax", "gradient", "steadytime", "histogram", "meandist", "random")

ap = argparse.ArgumentParser()
ap.add_argument("--train", default="outputs/twotank_gdn/v3_ds10/train.csv")
ap.add_argument("--rows-per-world", type=int, default=1080)
ap.add_argument("--out", default=os.path.join(HERE, "results", "thresholds_baselines.json"))
args = ap.parse_args()


def downsample(tel, every=10):
    p, t, f = tel.shape
    n = t // every
    return np.median(tel[:, : n * every].reshape(p, n, every, f), axis=2)


def runs(s, thr):
    a = np.nan_to_num(s, nan=-np.inf) > thr
    return int((a & ~np.concatenate((np.zeros((a.shape[0], 1), bool), a[:, :-1]), 1)).sum())


def threshold_for_budget(s, hours, per_hour):
    cand = np.unique(np.nan_to_num(s[~np.isnan(s)]))[::-1]
    lo, hi, best = 0, len(cand) - 1, float(cand[0]) + 1e-9
    while lo <= hi:
        mid = (lo + hi) // 2
        if runs(s, float(cand[mid])) <= per_hour * hours:
            best, lo = float(cand[mid]), mid + 1
        else:
            hi = mid - 1
    return best


def load_train(path, rpw):
    a = np.loadtxt(path, delimiter=",", skiprows=1)[:, 1:1 + len(TELEMETRY)]
    return a[: len(a) // rpw * rpw].reshape(-1, rpw, len(TELEMETRY))


train = load_train(args.train, args.rows_per_world)
X = downsample(TwoTankEnv(CAL_SEEDS).run(CAL_HOURS * 3600)["telemetry"])
hours = len(CAL_SEEDS) * CAL_HOURS
out = {"train": args.train, "calibration_seeds": CAL_SEEDS.tolist(), "clean_hours": hours, "models": {}}
for kind in KINDS:
    det = bl.fit(kind, train)
    s = bl.score(det, X)
    row = {"kind": kind, "max_clean": float(np.nanmax(s))}
    for b in BUDGETS:
        t = threshold_for_budget(s, hours, b)
        row[f"thr_{b}"] = t
        row[f"runs_per_h_at_{b}"] = runs(s, t) / hours
    out["models"][kind] = row
    print(kind, {k: round(v, 4) for k, v in row.items() if k != "kind"}, flush=True)
os.makedirs(os.path.dirname(args.out), exist_ok=True)
json.dump(out, open(args.out, "w"), indent=1)
print("->", args.out)

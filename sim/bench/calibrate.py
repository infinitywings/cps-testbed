"""Alarm thresholds for fixed false-alarm budgets, per detector model, on a separate clean calibration set.

    C:\\cps-envs\\gdn\\Scripts\\python.exe sim/bench/calibrate.py [--out sim/bench/results/thresholds.json]

Calibration stations use seeds disjoint from GDN training (10000+), the test episodes (15000+), the clean
evaluation set (18000+) and the attack-search plants (21000+). A budget of b alarm runs per clean hour gives
the lowest threshold that stays within it; GDN's own validation-max threshold is recorded next to it.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "twotank"))
import gdn_batch as gb  # noqa: E402
from env import TwoTankEnv  # noqa: E402

MODELS = {f"gdn_s{s}": (f"C:/cps-envs/runs/gdn/twotank_v2_ds10_s0/model.pt" if s == 0 else
                        f"C:/cps-envs/runs/gdn/twotank_v3_ds10_s{s}/model.pt") for s in range(5)}
CAL_SEEDS = np.arange(8) + 19000
CAL_HOURS = 3.0
BUDGETS = (0.125, 0.25, 0.5)

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(HERE, "results", "thresholds.json"))
args = ap.parse_args()

tel = TwoTankEnv(CAL_SEEDS).run(CAL_HOURS * 3600)["telemetry"]
X = gb.downsample(tel)
hours = len(CAL_SEEDS) * CAL_HOURS
out = {"calibration_seeds": CAL_SEEDS.tolist(), "clean_hours": hours, "models": {}}
for name, path in MODELS.items():
    det = gb.load(path)
    s = gb.score_episodes(det, X)
    row = {"path": path, "own_threshold": det.threshold, "max_clean": float(np.nanmax(s)),
           "own_runs_per_h": gb.alarm_runs(s, det.threshold) / hours}
    for b in BUDGETS:
        t = gb.threshold_for_budget(s, hours, b)
        row[f"thr_{b}"] = t
        row[f"runs_per_h_at_{b}"] = gb.alarm_runs(s, t) / hours
    out["models"][name] = row
    print(name, {k: round(v, 3) for k, v in row.items() if k != "path"}, flush=True)
os.makedirs(os.path.dirname(args.out), exist_ok=True)
json.dump(out, open(args.out, "w"), indent=1)
print("->", args.out)

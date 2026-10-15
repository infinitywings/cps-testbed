"""Compare stacking across PLC-Lab 3D, MuJoCo C and Isaac from the saved results; print a Markdown table.

    .venv/Scripts/python.exe sim/calib/stacking/compare.py [--out results/summary.json]
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402
import scenarios  # noqa: E402
import silhouette as sil  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(common.RESULTS, "summary.json"))
args = ap.parse_args()

pl = json.load(open(os.path.join(common.RESULTS, "plclab_stacking.json")))["runs"]
tiers = {t: np.load(os.path.join(common.RESULTS, f"{t}_stacking.npz")) for t in ("mujoco", "isaac")}
_, names = scenarios.build()

summary = {}
print("| scenario | PLC-Lab V_s (runs) | config | MuJoCo C V_s mean [min-max] | Isaac V_s mean [min-max] |"
      " oracle stacked_s MuJoCo / Isaac | starved MuJoCo / Isaac |")
print("|---|---|---|---|---|---|---|")
for scn in names:
    runs = [r for r in pl.values() if r["scenario"] == scn]
    p = [r["V_s"] for r in runs]
    summary[scn] = {"plclab": {"V_s": p, "below_belt_parts": [r["below_belt_parts"] for r in runs],
                               "parts_counted": [r["parts_counted"] for r in runs]}}
    for cfg in common.CONFIGS:
        cells, entry = [], {}
        for tier, z in tiers.items():
            m = z["names"] == scn
            vs = np.array([sil.integrate(z[f"{cfg}/t"], v) for v in z[f"{cfg}/V"][m]])
            entry[tier] = {"V_s": vs.tolist(), "stacked_s": z[f"{cfg}/stacked_s"][m].tolist(),
                           "dropped": z[f"{cfg}/dropped"][m].tolist(), "starved": z[f"{cfg}/starved"][m].tolist(),
                           "parts_counted": z[f"{cfg}/parts_counted"][m].tolist()}
            cells.append(f"{vs.mean():.1f} [{vs.min():.1f}-{vs.max():.1f}]")
        summary[scn][cfg] = entry
        st = " / ".join(f"{np.mean(entry[t]['stacked_s']):.1f}" for t in tiers)
        sv = " / ".join(f"{np.mean(entry[t]['starved']):.0f}" for t in tiers)
        ptxt = ", ".join(f"{x:.1f}" for x in p) if p else "-"
        print(f"| {scn} | {ptxt} | {cfg} | {cells[0]} | {cells[1]} | {st} | {sv} |")
json.dump(summary, open(args.out, "w"), indent=1)
print("->", args.out)

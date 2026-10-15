"""Measure the PLC-Lab runs captured by run_plclab.sh: V(t), V_s, parts below the belt at the end.

    .venv/Scripts/python.exe sim/calib/stacking/measure_plclab.py <runs_dir> [--out results/plclab_stacking.json]

<runs_dir>/<scenario>[_rN]/ holds plc.log (soft-PLC log with t0_epoch) and frames/f_<unix ms>.png.
The pixel <-> world calibration comes from the first nominal frame (rail band and light-barrier emitter).
"""
import argparse
import glob
import json
import os
import re
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import silhouette as sil  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("runs_dir")
ap.add_argument("--out", default=os.path.join(HERE, "results", "plclab_stacking.json"))
args = ap.parse_args()

nominal = sorted(glob.glob(os.path.join(args.runs_dir, "nominal", "frames", "*.png")))
cal = sil.calibrate(np.asarray(Image.open(nominal[5]).convert("RGB")))
print("calibration", cal)


def below_belt(rgb: np.ndarray) -> float:
    """Part-equivalents lying below the belt (0 < z < 0.12, not over the bin): a lower bound on dropped parts,
    since parts beyond the capture window or behind the panel are not seen."""
    m = sil.part_mask(rgb, cal)
    z = 0.19 - (np.arange(m.shape[0]) - cal["row_z019"]) / cal["ppm"]
    x = 0.6 - (np.arange(m.shape[1]) - cal["col_xmax"]) / cal["ppm"]
    low = m & (z[:, None] < 0.12) & (z[:, None] > 0.0) & (x[None, :] < 0.6)
    return float(low.sum() / cal["ppm"] ** 2 / sil.PART ** 2), int(ndimage.label(low)[1])


runs = {}
for run in sorted(os.listdir(args.runs_dir)):
    log_path = os.path.join(args.runs_dir, run, "plc.log")
    if not os.path.exists(log_path):
        continue
    log = open(log_path).read()
    t0 = float(re.search(r"t0_epoch ([0-9.]+)", log).group(1))
    scenario = re.search(r"scenario (\S+)", log).group(1)
    counted = int(re.search(r"'parts_counted': (\d+)", log).group(1))
    r = sil.frames_metric(os.path.join(args.runs_dir, run), t0, cal)
    last = sorted(glob.glob(os.path.join(args.runs_dir, run, "frames", "*.png")))
    times = np.array([int(os.path.basename(f)[2:-4]) / 1000 - t0 for f in last])
    area, blobs = below_belt(np.asarray(Image.open(last[int(np.argmin(abs(times - 39.8)))]).convert("RGB")))
    runs[run] = {"scenario": scenario, "parts_counted": counted, "V_s": sil.integrate(r["t"], r["V"]),
                 "V_max": float(r["V"].max()), "below_belt_parts": area, "below_belt_blobs": blobs,
                 "t": np.round(r["t"], 3).tolist(), "V": np.round(r["V"], 3).tolist()}
    print(f"{run:28s} V_s {runs[run]['V_s']:6.1f}  V_max {runs[run]['V_max']:4.2f}  below belt {area:4.1f}  "
          f"counted {counted}", flush=True)

os.makedirs(os.path.dirname(args.out), exist_ok=True)
json.dump({"calibration": cal, "runs": runs}, open(args.out, "w"), indent=1)
print("->", args.out)

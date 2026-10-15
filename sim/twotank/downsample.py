"""Downsample a generated dataset like the GDN paper did for SWaT/WADI: median per window, attack = max.

    .venv/Scripts/python.exe sim/twotank/downsample.py <src_dir> <dst_dir> [--every 10]

Windows never straddle two worlds (the per-world row counts come from meta.json).
"""
import argparse
import json
import os
import shutil

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("dst")
ap.add_argument("--every", type=int, default=10)
args = ap.parse_args()
os.makedirs(args.dst, exist_ok=True)
meta = json.load(open(os.path.join(args.src, "meta.json")))
k = args.every


def down(name, rows_per_world):
    path = os.path.join(args.src, name)
    header = open(path).readline().strip()
    a = np.loadtxt(path, delimiter=",", skiprows=1)
    w = len(a) // rows_per_world
    a = a[: w * rows_per_world].reshape(w, rows_per_world, -1)
    n = rows_per_world // k
    a = a[:, : n * k].reshape(w, n, k, -1)
    feat = np.median(a[..., 1:-1], axis=2)
    att = a[..., -1].max(axis=2)
    rows = np.concatenate((feat, att[..., None]), -1).reshape(w * n, -1)
    out = np.column_stack((np.arange(len(rows)), rows))
    np.savetxt(os.path.join(args.dst, name), out, delimiter=",", header=header, comments="",
               fmt=["%d"] + ["%.3f"] * (out.shape[1] - 2) + ["%d"])
    return w, n


tw, tn = down("train.csv", meta["rows_per_train_world"])
ew, en = down("test.csv", meta["rows_per_test_world"])
shutil.copy(os.path.join(args.src, "list.txt"), args.dst)
meta.update({"downsampled_every": k, "rows_per_train_world": tn, "rows_per_test_world": en, "source": args.src})
if os.path.exists(os.path.join(args.src, "clean.csv")):
    cw, cn = down("clean.csv", meta["rows_per_clean_world"])
    meta["rows_per_clean_world"] = cn
json.dump(meta, open(os.path.join(args.dst, "meta.json"), "w"), indent=1)
print(f"train {tw}x{tn}, test {ew}x{en} rows -> {args.dst}")

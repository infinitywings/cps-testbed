"""Event-level evaluation of a detector on a generated two-tank test set: consequence and alarm, separately.

    .venv/Scripts/python.exe sim/twotank/eval_events.py <dataset_dir> <scores.csv> [--grace-s 300] [--out x.json]

<scores.csv>: one row per test row (index = timestamp), a score column (default gdn_score) and optionally an
alarm column (gdn_alarm, the detector's own threshold). Per attack instance (meta.json):
  detected     alarm in [start, end + grace]
  delay_s      first alarm - start
  damage_before_alarm / damage_total   from damage.npz (1 Hz cumulative score per world)
False alarms: alarm runs (contiguous alarm rows) that start outside every attack window (+ grace), per hour.
Also a threshold sweep (Urbina-style trade-off): detection rate, damage prevented share and false alarms/hour.
"""
import argparse
import csv
import json
import os

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("dataset")
ap.add_argument("scores")
ap.add_argument("--score-col", default="gdn_score")
ap.add_argument("--alarm-col", default="gdn_alarm")
ap.add_argument("--grace-s", type=float, default=300.0)
ap.add_argument("--out")
args = ap.parse_args()

meta = json.load(open(os.path.join(args.dataset, "meta.json")))
every = meta.get("downsampled_every", 1)
rpw = meta["rows_per_test_world"]
dmg = np.load(os.path.join(args.dataset, "damage.npz") if os.path.exists(os.path.join(args.dataset, "damage.npz"))
              else os.path.join(meta["source"], "damage.npz"))["damage_score_t"]       # (W, 1 Hz rows)

with open(args.scores) as f:
    rows = list(csv.DictReader(f))
score = np.array([float(r[args.score_col]) if r[args.score_col] not in ("", "nan") else np.nan for r in rows])
alarm_own = np.array([int(float(r[args.alarm_col])) for r in rows]) if args.alarm_col in rows[0] else None
n = len(score)
grace = int(round(args.grace_s / every))

# attack windows in row units of this (possibly downsampled) file
inst = []
in_window = np.zeros(n, bool)
for i in meta["instances"]:
    w = i["world"]
    r0 = w * rpw + int(i["t0"] // every)
    r1 = w * rpw + int(np.ceil(i["t1"] / every))
    inst.append({**i, "r0": r0, "r1": r1, "rend": min(r1 + grace, (w + 1) * rpw)})
    in_window[r0:min(r1 + grace, (w + 1) * rpw)] = True
clean_hours = (~in_window).sum() * every / 3600.0


def evaluate(alarm: np.ndarray) -> dict:
    out = []
    for i in inst:
        hits = np.flatnonzero(alarm[i["r0"]:i["rend"]])
        det = len(hits) > 0
        w = i["world"]
        t0s = int(i["t0"])
        d_end = min(int(i["t1"]) + int(args.grace_s), dmg.shape[1] - 1)
        total = float(dmg[w, d_end] - dmg[w, max(t0s - 1, 0)])
        if det:
            t_alarm = min(t0s + int(hits[0] * every), dmg.shape[1] - 1)
            before = float(dmg[w, t_alarm] - dmg[w, max(t0s - 1, 0)])
        else:
            before = total
        out.append({"attack": i["attack"], "world": w, "detected": det, "delay_s": float(hits[0] * every) if det else None,
                    "damage_total": round(total, 3), "damage_before_alarm": round(before, 3)})
    # false alarm runs outside windows
    a = alarm.astype(bool)
    starts = np.flatnonzero(a & ~np.concatenate(([False], a[:-1])))
    fa = int(np.sum(~in_window[starts]))
    harmful = [o for o in out if o["damage_total"] > 0.5]
    dmg_total = sum(o["damage_total"] for o in harmful)
    dmg_before = sum(o["damage_before_alarm"] for o in harmful)
    return {"instances": out,
            "detection_rate": float(np.mean([o["detected"] for o in out])),
            "detection_rate_harmful": float(np.mean([o["detected"] for o in harmful])) if harmful else None,
            "damage_prevented_share": (1 - dmg_before / dmg_total) if dmg_total > 0 else None,
            "false_alarm_runs_per_h": fa / clean_hours, "alarm_rows_clean_frac": float(alarm[~in_window].mean())}


res = {"dataset": args.dataset, "scores": args.scores, "every_s": every, "clean_hours": clean_hours,
       "n_instances": len(inst)}
if alarm_own is not None:
    res["own_threshold"] = evaluate(alarm_own)
valid = ~np.isnan(score)
sweep = []
for q in (0.9, 0.95, 0.99, 0.995, 0.999, 0.9999):
    thr = float(np.quantile(score[valid & ~in_window], q))           # diagnostic: quantile of clean test rows
    e = evaluate(np.nan_to_num(score, nan=-np.inf) > thr)
    sweep.append({"clean_quantile": q, "threshold": thr, **{k: v for k, v in e.items() if k != "instances"}})
res["sweep"] = sweep

by_type = {}
base = res.get("own_threshold") or evaluate(np.nan_to_num(score, nan=-np.inf) > sweep[3]["threshold"])
for o in base["instances"]:
    t = by_type.setdefault(o["attack"], {"n": 0, "detected": 0, "damage_total": 0.0, "damage_before_alarm": 0.0,
                                         "delays": []})
    t["n"] += 1
    t["detected"] += o["detected"]
    t["damage_total"] += o["damage_total"]
    t["damage_before_alarm"] += o["damage_before_alarm"]
    if o["delay_s"] is not None:
        t["delays"].append(o["delay_s"])
res["by_type"] = {k: {**v, "median_delay_s": float(np.median(v["delays"])) if v["delays"] else None}
                  for k, v in by_type.items()}

print(f"clean hours {clean_hours:.1f}, {len(inst)} attacks")
if alarm_own is not None:
    o = res["own_threshold"]
    print(f"own threshold: detected {o['detection_rate']:.2f} (harmful {o['detection_rate_harmful']}), "
          f"damage prevented {o['damage_prevented_share']}, false alarm runs/h {o['false_alarm_runs_per_h']:.2f}")
print("sweep (threshold = quantile of clean test rows, diagnostic only):")
for s in sweep:
    print(f"  q={s['clean_quantile']:<7} det {s['detection_rate']:.2f}  harmful {s['detection_rate_harmful']:.2f}  "
          f"dmg prevented {s['damage_prevented_share']:.2f}  FA runs/h {s['false_alarm_runs_per_h']:.2f}")
print("by attack type:")
for k, v in res["by_type"].items():
    print(f"  {k:28s} {v['detected']}/{v['n']} detected, median delay {v['median_delay_s']}, "
          f"damage {v['damage_total']:.1f}, before alarm {v['damage_before_alarm']:.1f}")
if args.out:
    json.dump(res, open(args.out, "w"), indent=1)

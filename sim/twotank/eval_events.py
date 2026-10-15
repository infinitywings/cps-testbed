"""Event-level evaluation of a detector on a generated two-tank test set: consequence and alarm, separately.

    .venv/Scripts/python.exe sim/twotank/eval_events.py <dataset_dir> <test_scores.csv> \
        [--clean-scores <clean_scores.csv>] [--grace-s 300] [--out x.json]

Score files: one row per data row, a score column (default gdn_score) and the detector's own alarm column
(default gdn_alarm). Per attack instance (meta.json):
  detected             an alarm in [attack start, attack end + grace]
  delay_s              first such alarm - attack start
  damage_before_alarm  / damage_total, from damage.npz (1 Hz cumulative score per world)
False alarms:
  episode protocol (with --clean-scores): alarm runs per hour on clean.csv, plus pre-attack alarm runs in the
    test episodes (also clean, fresh plants);
  continuous protocol: alarm runs starting outside every attack window (+ grace). Recovery periods after an
    attack count as clean there, which inflates them (see generate.py).
A threshold sweep (thresholds = quantiles of clean scores, diagnostic) gives the trade-off between detection,
damage prevented and false alarms per hour (Urbina-style).
"""
import argparse
import csv
import json
import os

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("dataset")
ap.add_argument("scores")
ap.add_argument("--clean-scores")
ap.add_argument("--score-col", default="gdn_score")
ap.add_argument("--alarm-col", default="gdn_alarm")
ap.add_argument("--grace-s", type=float, default=300.0)
ap.add_argument("--out")
args = ap.parse_args()

meta = json.load(open(os.path.join(args.dataset, "meta.json")))
every = meta.get("downsampled_every", 1)
rpw = meta["rows_per_test_world"]
dpath = os.path.join(args.dataset, "damage.npz")
dmg = np.load(dpath if os.path.exists(dpath) else os.path.join(meta["source"], "damage.npz"))["damage_score_t"]
grace = int(round(args.grace_s / every))


def load(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    s = np.array([float(r[args.score_col]) if r[args.score_col] not in ("", "nan") else np.nan for r in rows])
    a = np.array([int(float(r[args.alarm_col])) for r in rows]) if args.alarm_col in rows[0] else None
    return s, a


score, alarm_own = load(args.scores)
n = len(score)
inst, in_window, pre_attack = [], np.zeros(n, bool), np.zeros(n, bool)
for i in meta["instances"]:
    w = i["world"]
    r0 = w * rpw + int(i["t0"] // every)
    r1 = w * rpw + int(np.ceil(i["t1"] / every))
    rend = min(r1 + grace, (w + 1) * rpw)
    inst.append({**i, "r0": r0, "r1": r1, "rend": rend})
    in_window[r0:rend] = True
    pre_attack[w * rpw:r0] = True
episodes = meta.get("protocol") == "episodes"

if args.clean_scores:
    c_score, c_alarm_own = load(args.clean_scores)
    clean_hours = len(c_score) * every / 3600.0
else:
    c_score = c_alarm_own = None
    clean_hours = (~in_window).sum() * every / 3600.0


def runs(a: np.ndarray, mask: np.ndarray | None = None) -> int:
    a = a.astype(bool)
    starts = np.flatnonzero(a & ~np.concatenate(([False], a[:-1])))
    return int(len(starts) if mask is None else np.sum(mask[starts]))


def evaluate(alarm: np.ndarray, c_alarm: np.ndarray | None) -> dict:
    out = []
    for i in inst:
        hits = np.flatnonzero(alarm[i["r0"]:i["rend"]])
        det = len(hits) > 0
        w, t0s = i["world"], int(i["t0"])
        d_end = min(int(i["t1"]) + int(args.grace_s), dmg.shape[1] - 1)
        base = dmg[w, max(t0s - 1, 0)]
        total = float(dmg[w, d_end] - base)
        before = float(dmg[w, min(t0s + int(hits[0] * every), dmg.shape[1] - 1)] - base) if det else total
        out.append({"attack": i["attack"], "world": w, "detected": det,
                    "delay_s": float(hits[0] * every) if det else None,
                    "damage_total": round(total, 3), "damage_before_alarm": round(before, 3)})
    harmful = [o for o in out if o["damage_total"] > 0.5]
    dmg_total = sum(o["damage_total"] for o in harmful)
    dmg_before = sum(o["damage_before_alarm"] for o in harmful)
    res = {"instances": out,
           "detection_rate": float(np.mean([o["detected"] for o in out])),
           "detection_rate_harmful": float(np.mean([o["detected"] for o in harmful])) if harmful else None,
           "damage_prevented_share": (1 - dmg_before / dmg_total) if dmg_total > 0 else None}
    if c_alarm is not None:
        res["false_alarm_runs_per_h"] = runs(c_alarm) / clean_hours
        res["alarm_rows_clean_frac"] = float(c_alarm.mean())
        pre_h = pre_attack.sum() * every / 3600.0
        res["pre_attack_false_alarm_runs_per_h"] = runs(alarm, pre_attack) / pre_h if pre_h else None
    else:
        res["false_alarm_runs_per_h"] = runs(alarm, ~in_window) / clean_hours
        res["alarm_rows_clean_frac"] = float(alarm[~in_window].mean())
    return res


res = {"dataset": args.dataset, "scores": args.scores, "clean_scores": args.clean_scores, "protocol":
       meta.get("protocol", "continuous"), "every_s": every, "clean_hours": clean_hours, "n_instances": len(inst)}
if alarm_own is not None:
    res["own_threshold"] = evaluate(alarm_own, c_alarm_own)
ref = c_score[~np.isnan(c_score)] if c_score is not None else score[~np.isnan(score) & ~in_window]
sweep = []
for q in (0.9, 0.99, 0.999, 0.9999, 1.0):
    thr = float(np.quantile(ref, q))
    e = evaluate(np.nan_to_num(score, nan=-np.inf) > thr,
                 None if c_score is None else np.nan_to_num(c_score, nan=-np.inf) > thr)
    sweep.append({"clean_quantile": q, "threshold": thr, **{k: v for k, v in e.items() if k != "instances"}})
res["sweep"] = sweep

by_type = {}
for o in (res.get("own_threshold") or evaluate(score > sweep[2]["threshold"], None))["instances"]:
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

print(f"protocol {res['protocol']}, clean hours {clean_hours:.1f}, {len(inst)} attacks")
if alarm_own is not None:
    o = res["own_threshold"]
    print(f"own threshold: detected {o['detection_rate']:.2f} (harmful {o['detection_rate_harmful']:.2f}), damage "
          f"prevented {o['damage_prevented_share']:.2f}, false alarm runs/h {o['false_alarm_runs_per_h']:.2f}, "
          f"clean rows alarmed {o['alarm_rows_clean_frac']:.3f}"
          + (f", pre-attack FA runs/h {o['pre_attack_false_alarm_runs_per_h']:.2f}" if episodes and c_score is not None
             else ""))
print("sweep (threshold = quantile of clean scores, diagnostic):")
for s in sweep:
    print(f"  q={s['clean_quantile']:<7} thr {s['threshold']:8.2f}  det {s['detection_rate']:.2f}  harmful "
          f"{s['detection_rate_harmful']:.2f}  dmg prevented {s['damage_prevented_share']:.2f}  FA runs/h "
          f"{s['false_alarm_runs_per_h']:.2f}")
print("by attack type (own threshold):")
for k, v in res["by_type"].items():
    print(f"  {k:28s} {v['detected']}/{v['n']} detected, median delay {v['median_delay_s']}, "
          f"damage {v['damage_total']:.1f}, before alarm {v['damage_before_alarm']:.1f}")
if args.out:
    json.dump(res, open(args.out, "w"), indent=1)

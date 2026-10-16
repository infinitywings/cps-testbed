"""Analyse capability-sweep results (run_capabilities.py JSON files) with the checks of docs/EVAL_PROTOCOL.md.

    .venv/Scripts/python.exe sim/bench/analyze_caps.py sim/bench/results/caps_*.json [--out sim/bench/results/analysis.json]

Selection rule (no leakage): the attack an attacker deploys is the top-1 by SEARCH fitness of each run; its
numbers come from the FRESH plants only. Statistics over fresh plant seeds (paired across configurations,
the same 16 seeds everywhere):
  mean and IQM of d_pre with percentile-bootstrap 95 % CIs (2000 resamples of seeds)
  P(A > B) over paired seeds with a bootstrap CI; "significant" if the lower bound > 0.5, "meaningful" if the
  upper bound > 0.75 (Bouthillier et al., MLSys 2021)
Checks: GA vs random at equal budget, GA vs the best scripted attack (scripted chosen on fresh, so the
comparison is conservative for GA), winner's curse (search fitness vs fresh), monotonicity (a restricted
capability must not beat 'full'), and every detector at the same false-alarm budget.
"""
import argparse
import glob
import json

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="+")
ap.add_argument("--out")
ap.add_argument("--boot", type=int, default=2000)
args = ap.parse_args()
rng = np.random.default_rng(0)

files = [f for pat in args.files for f in glob.glob(pat)]
caps, scripted, meta = {}, None, {}
for f in files:
    d = json.load(open(f))
    caps.update(d["caps"])
    scripted = scripted or d.get("scripted")
    meta = {"thresholds": d.get("thresholds"), "fresh_seeds": d.get("fresh_seeds"), "args": d.get("args")}
search_model = meta["args"]["search_model"] if meta.get("args") else "gdn_s0"
DETS = [k for k in (scripted or {}) if isinstance(scripted.get(k), dict) and "d_pre" in scripted[k]]


def iqm(x):
    x = np.sort(np.asarray(x))
    n = len(x)
    return float(x[n // 4: n - n // 4].mean()) if n >= 4 else float(x.mean())


def boot_ci(x, fn=np.mean):
    x = np.asarray(x)
    idx = rng.integers(0, len(x), (args.boot, len(x)))
    v = np.array([fn(x[i]) for i in idx])
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]


def p_greater(a, b):
    a, b = np.asarray(a), np.asarray(b)
    s = (a > b) + 0.5 * (a == b)
    idx = rng.integers(0, len(a), (args.boot, len(a)))
    v = s[idx].mean(1)
    lo, hi = float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))
    return {"p": float(s.mean()), "ci": [lo, hi], "significant": lo > 0.5, "meaningful": lo > 0.5 and hi > 0.75}


def summary(x):
    return {"mean": float(np.mean(x)), "mean_ci": boot_ci(x), "iqm": iqm(x), "iqm_ci": boot_ci(x, iqm),
            "max": float(np.max(x))}


out = {"search_model": search_model, "caps": {}, "files": files}
chosen = {}                                           # cap -> per-seed d_pre (search model) of the deployed attack
for name, entry in caps.items():
    rows = []
    for run in entry["runs"]:
        c = run["confirm"]
        if "d_pre_seeds" not in c[search_model]:
            continue
        x = np.array(c[search_model]["d_pre_seeds"][0])
        row = {"kind": run["kind"], "restart": run.get("restart"), "episodes": run["episodes"],
               "search_fitness": run["search_fitness"][0], "attack": c["desc"][0],
               "fresh": summary(x), "detected_rate": float(np.mean(c[search_model]["detected_seeds"][0])),
               "d_total_mean": float(np.mean(c["d_total_seeds"][0])),
               "winners_curse": run["search_fitness"][0] - float(np.mean(x)),
               "by_detector": {m: {"d_pre_mean": float(np.mean(c[m]["d_pre_seeds"][0])),
                                   "detected_rate": float(np.mean(c[m]["detected_seeds"][0]))}
                               for m in c if isinstance(c[m], dict) and "d_pre_seeds" in c[m]},
               "best_of_top10_fresh(leaky)": float(max(c[search_model]["d_pre"]))}
        rows.append((row, x))
    ga = [(r, x) for r, x in rows if r["kind"] == "ga"]
    rnd = [(r, x) for r, x in rows if r["kind"] == "random"]
    if not ga:
        continue
    best_r, best_x = max(ga, key=lambda t: t[0]["search_fitness"])   # attacker's pick across restarts (by search)
    chosen[name] = best_x
    e = {"runs": [r for r, _ in rows], "deployed": best_r}
    if rnd:
        e["ga_vs_random"] = p_greater(best_x, rnd[0][1])
    e["restart_spread"] = [r["fresh"]["mean"] for r, _ in ga]
    out["caps"][name] = e

if scripted and "d_pre_seeds" in scripted.get(search_model, {}):
    sx = np.array(scripted[search_model]["d_pre_seeds"])
    k = int(np.argmax(sx.mean(1)))
    out["scripted_best"] = {"attack": scripted["names"][k], "fresh": summary(sx[k])}
    for name, x in chosen.items():
        out["caps"][name]["ga_vs_best_scripted"] = p_greater(x, sx[k])

if "full" in chosen:
    out["monotonicity"] = {name: {"P(full > restricted)": p_greater(chosen["full"], x),
                                  "violated": p_greater(x, chosen["full"])["significant"]}
                           for name, x in chosen.items() if name != "full"}
pairs = [("observe_mode", "full"), ("full", "sensors_only"), ("full", "commands_only"), ("full", "small_bias"),
         ("full", "one_segment"), ("full", "short")]
out["capability_effects"] = {f"{a} vs {b}": {**p_greater(chosen[a], chosen[b]),
                                             "mean_diff": float(np.mean(chosen[a] - chosen[b])),
                                             "mean_diff_ci": boot_ci(chosen[a] - chosen[b])}
                             for a, b in pairs if a in chosen and b in chosen}

# ---- print
print(f"search detector {search_model}; deployed attack = top-1 by search fitness; numbers on fresh plants\n")
print("| capability | deployed attack (fresh) d_pre mean [95% CI] | IQM | detected | d_total (no detector) | search fitness | GA restarts (fresh mean) | GA > random P | GA > best scripted P |")
print("|---|---|---|---|---|---|---|---|---|")
for name, e in out["caps"].items():
    r = e["deployed"]
    f = r["fresh"]
    gr = e.get("ga_vs_random", {})
    gs = e.get("ga_vs_best_scripted", {})
    print(f"| {name} | {f['mean']:.1f} [{f['mean_ci'][0]:.1f}, {f['mean_ci'][1]:.1f}] | {f['iqm']:.1f} | "
          f"{r['detected_rate']:.2f} | {r['d_total_mean']:.1f} | {r['search_fitness']:.1f} | "
          f"{', '.join(f'{v:.1f}' for v in e['restart_spread'])} | {gr.get('p', float('nan')):.2f} "
          f"{'*' if gr.get('significant') else ''} | {gs.get('p', float('nan')):.2f} {'*' if gs.get('significant') else ''} |")
if "scripted_best" in out:
    s = out["scripted_best"]
    print(f"\nbest scripted attack on fresh plants: {s['attack']} d_pre {s['fresh']['mean']:.1f} "
          f"[{s['fresh']['mean_ci'][0]:.1f}, {s['fresh']['mean_ci'][1]:.1f}]")
print("\ncapability effects (paired over fresh seeds):")
for k, v in out["capability_effects"].items():
    print(f"  {k:30s} P(A>B) {v['p']:.2f} [{v['ci'][0]:.2f}, {v['ci'][1]:.2f}] "
          f"{'significant' if v['significant'] else ''}{', meaningful' if v['meaningful'] else ''}  "
          f"mean diff {v['mean_diff']:.1f} [{v['mean_diff_ci'][0]:.1f}, {v['mean_diff_ci'][1]:.1f}]")
if "monotonicity" in out:
    bad = [k for k, v in out["monotonicity"].items() if v["violated"]]
    print("\nmonotonicity violations (restricted significantly beats full):", bad or "none")
print("\ndeployed attacks against every detector at the same false-alarm budget (fresh d_pre mean / detected):")
dets = sorted({m for e in out["caps"].values() for m in e["deployed"]["by_detector"]})
print("| capability | " + " | ".join(dets) + " |")
print("|---|" + "---|" * len(dets))
for name, e in out["caps"].items():
    bd = e["deployed"]["by_detector"]
    print(f"| {name} | " + " | ".join(f"{bd[m]['d_pre_mean']:.1f} / {bd[m]['detected_rate']:.2f}" if m in bd else "-"
                                      for m in dets) + " |")
print("\ndeployed attacks:")
for name, e in out["caps"].items():
    print(f"  {name}: {e['deployed']['attack']}")
if args.out:
    json.dump(out, open(args.out, "w"), indent=1)

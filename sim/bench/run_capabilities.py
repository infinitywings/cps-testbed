"""Capability sweep: search attacks against one detector, confirm them on fresh plants and held-out detectors.

    C:\\cps-envs\\gdn\\Scripts\\python.exe sim/bench/run_capabilities.py [--caps full sensors_only ...]
        [--gens 10] [--restarts 3] [--search-model gdn_s0] [--budget 0.25] [--out sim/bench/results/caps.json]

Per capability (one axis varied from the 'full' base, genome.presets()):
  search   GA (--restarts runs) and random search with the same genome budget, fitness = mean d_pre over the
           SEARCH plant seeds against --search-model at its --budget false-alarm threshold (thresholds.json)
  confirm  top-10 genomes of every run on FRESH plant seeds (never used in search), scored by every detector
           model at its own budget threshold: the search model (same detector, new plants) and the held-out
           GDN seeds (transfer); also the damage with no detector (d_total)
Baselines: the scripted library (attacks.SCRIPTED, t0 = 1000 s) under the same protocol.
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import torch

torch.set_num_threads(int(os.environ.get("CPS_TORCH_THREADS", "4")))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "twotank"))
import attacks as atk  # noqa: E402
import baselines as bl  # noqa: E402
import episodes as ep  # noqa: E402
import gdn_batch as gb  # noqa: E402
import genome as gm  # noqa: E402
import search as se  # noqa: E402
from env import BIAS, FREEZE, SET  # noqa: E402

SEARCH_SEEDS = np.arange(8) + 21000
FRESH_SEEDS = np.arange(16) + 22000

ap = argparse.ArgumentParser()
ap.add_argument("--caps", nargs="+", default=list(gm.presets()))
ap.add_argument("--gens", type=int, default=8)
ap.add_argument("--pop", type=int, default=48)
ap.add_argument("--elite", type=int, default=12)
ap.add_argument("--restarts", type=int, default=2)
ap.add_argument("--search-model", default="gdn_s0")
ap.add_argument("--budget", type=float, default=0.25)
ap.add_argument("--topk", type=int, default=10)
ap.add_argument("--out", default=os.path.join(HERE, "results", "caps.json"))
args = ap.parse_args()

TH = json.load(open(os.path.join(HERE, "results", "thresholds.json")))["models"]
dets = {m: gb.load(TH[m]["path"]) for m in TH}
thr = {m: TH[m][f"thr_{args.budget}"] for m in TH}
scorers = {m: gb for m in TH}
# baseline detectors (same 10 s pipeline, thresholds at the same budget; fitted on the GDN training data)
TB = json.load(open(os.path.join(HERE, "results", "thresholds_baselines.json")))
_tr = np.loadtxt(os.path.join(HERE, "..", "..", TB["train"]), delimiter=",", skiprows=1)[:, 1:-1]
_tr = _tr[: len(_tr) // 1080 * 1080].reshape(-1, 1080, _tr.shape[1])
_bs = bl.BaselineScorer(gb.downsample)
for k in ("simple", "minmax", "meandist", "random"):
    dets[k], thr[k], scorers[k] = bl.fit(k, _tr), TB["models"][k][f"thr_{args.budget}"], _bs
log = lambda s: print(s, flush=True)  # noqa: E731

ev = ep.Evaluator(dets[args.search_model], thr[args.search_model], SEARCH_SEEDS, gb)
fresh = ep.Plant(FRESH_SEEDS)


def confirm(g: gm.Genomes, cap: gm.Capability) -> dict:
    sim = fresh.simulate(g, cap, channels=True)
    res = {m: ep.outcome(sim, dets[m], thr[m], scorers[m]) for m in dets}
    out = {"desc": [sim["desc"][i * len(FRESH_SEEDS)] for i in range(g.n)],
           "d_total": res[args.search_model]["d_total"].mean(1).tolist(),
           "d_total_seeds": res[args.search_model]["d_total"].round(4).tolist(), "genomes": genomes_json(g)}
    for m, r in res.items():
        out[m] = {"d_pre": r["d_pre"].mean(1).tolist(), "detected": r["detected"].mean(1).tolist(),
                  "delay_s": [float(np.median(x[np.isfinite(x)])) if np.isfinite(x).any() else None
                              for x in r["delay_s"]], "pre_alarm": float(r["pre_alarm"].mean()),
                  "d_pre_seeds": r["d_pre"].round(4).tolist(), "detected_seeds": r["detected"].tolist()}
    ch = sim["channels"]
    out["channels"] = {k: v.reshape(g.n, len(FRESH_SEEDS)).mean(1).round(2).tolist() for k, v in ch.items()}
    return out


def genomes_json(g: gm.Genomes) -> dict:
    return {f: getattr(g, f).tolist() for f in gm.Genomes.FIELDS}


def scripted_genomes() -> tuple[gm.Genomes, gm.Capability, list]:
    cap = gm.Capability("scripted", max_segments=5, max_duration=600.0, max_total=3000.0)
    names = list(atk.SCRIPTED)
    K = cap.max_segments
    g = gm.Genomes(on=np.zeros((len(names), K), bool), sig=np.zeros((len(names), K), int),
                   mode=np.zeros((len(names), K), int), val=np.zeros((len(names), K)),
                   start=np.full((len(names), K), 1000.0), dur=np.zeros((len(names), K)))
    for p, n in enumerate(names):
        moves, t0, t1 = atk.SCRIPTED[n]
        for k, (sig, m, v) in enumerate(moves):
            si = list(cap.signals).index(sig)
            modes = cap.allowed_modes(sig)
            g.on[p, k], g.sig[p, k], g.mode[p, k] = True, si, modes.index(m)
            g.dur[p, k] = min(t1 - t0, cap.max_duration)
            lo, hi = gm.RANGE.get(sig, (0, 1))
            span = hi - lo
            if sig in gm.BOOL_SIGNALS:
                g.val[p, k] = v
            elif m == SET:
                g.val[p, k] = (v - lo) / span
            elif m == BIAS:
                g.val[p, k] = (v / (cap.bias_frac * span) + 1) / 2
            elif m == FREEZE:
                g.val[p, k] = 0.5
    return g, cap, names


report = {"args": vars(args), "thresholds": thr, "search_seeds": SEARCH_SEEDS.tolist(),
          "fresh_seeds": FRESH_SEEDS.tolist(), "caps": {}}
if os.path.exists(args.out):
    report = json.load(open(args.out)) | {"args": vars(args)}
skip_scripted = "scripted" in report

t_all = time.perf_counter()
g, cap, names = scripted_genomes()
c = report["scripted"] if skip_scripted else confirm(g, cap)
report["scripted"] = {"names": names, **{k: v for k, v in c.items() if k != "names"}}
log(f"[scripted] d_pre vs {args.search_model}: " + ", ".join(f"{n}={d:.1f}" for n, d in
                                                              zip(names, c[args.search_model]["d_pre"])))

presets = gm.presets()
for name in args.caps:
    cap = presets[name]
    entry = {"capability": {k: (list(v) if isinstance(v, tuple) else v) for k, v in vars(cap).items()},
             "runs": []}
    budget = args.pop + args.gens * (args.pop - args.elite)
    for r in range(args.restarts):
        t0 = time.perf_counter()
        e0 = ev.episodes
        res = se.ga(ev, cap, pop=args.pop, gens=args.gens, rng=np.random.default_rng(100 + r), elite=args.elite,
                    log=log)
        G, F = se.top_k(res, args.topk)
        run = {"kind": "ga", "restart": r, "genome_budget": budget, "episodes": ev.episodes - e0,
               "wall_s": round(time.perf_counter() - t0, 1), "history": res["history"],
               "search_fitness": F.tolist(), "confirm": confirm(G, cap)}
        entry["runs"].append(run)
        log(f"[{name}] ga r{r}: search best {F[0]:.1f} -> fresh d_pre " +
            ", ".join(f"{m}={run['confirm'][m]['d_pre'][0]:.1f}" for m in dets))
    t0 = time.perf_counter()
    e0 = ev.episodes
    res = se.random_search(ev, cap, budget, np.random.default_rng(999), log=lambda s: None)
    G, F = se.top_k(res, args.topk)
    entry["runs"].append({"kind": "random", "genome_budget": budget, "episodes": ev.episodes - e0,
                          "wall_s": round(time.perf_counter() - t0, 1), "history": res["history"],
                          "search_fitness": F.tolist(), "confirm": confirm(G, cap)})
    log(f"[{name}] random: search best {F[0]:.1f} -> fresh d_pre {entry['runs'][-1]['confirm'][args.search_model]['d_pre'][0]:.1f}")
    report["caps"][name] = entry
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(report, open(args.out, "w"), indent=1)
log(f"done in {time.perf_counter() - t_all:.0f}s -> {args.out}")

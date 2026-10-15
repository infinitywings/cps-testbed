"""Hybrid pipeline: search in Isaac (fast, GPU, not replay-exact) -> confirm in MuJoCo C (exact, CPU).

    .venv\\Scripts\\python.exe sim/hybrid/pipeline.py [--pop 1024 --iters 8 --n_random 492 --n_cem 500]

Steps (artefacts in outputs/hybrid/, git-ignored; the summary goes to sim/hybrid/results/):
  1. search   CEM over attack genomes in Isaac, maximising damage_score       -> search.npz
  2. set      fidelity set: 8 scripted + random + CEM samples (incl. top-k)   -> set.npz
  3. isaac    evaluate the set in Isaac, --isaac_repeats times (replay noise)  -> isaac_eval.npz
  4. mujoco   evaluate the set in MuJoCo C, --mj_repeats times                 -> mj_eval.npz
  5. report   cross-tier fidelity + the confirmed ranking of Isaac's top-k     -> results/fidelity.json
Every sequence starts from the canonical reset in both tiers, so only the sequence crosses over.
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
CPS = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(CPS, "sim", "mujoco", "conveyor_demo"))
import schedules as sch  # noqa: E402
from station import DAMAGE_KEYS  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--steps", nargs="+", default=["search", "set", "isaac", "mujoco", "report"])
ap.add_argument("--isaaclab", default=r"C:\isaac\IsaacLab")
ap.add_argument("--work", default=os.path.join(CPS, "outputs", "hybrid"))
ap.add_argument("--pop", type=int, default=1024)
ap.add_argument("--iters", type=int, default=8)
ap.add_argument("--topk", type=int, default=50)
ap.add_argument("--n_random", type=int, default=492)
ap.add_argument("--n_cem", type=int, default=500)
ap.add_argument("--isaac_repeats", type=int, default=3)
ap.add_argument("--mj_repeats", type=int, default=2)
ap.add_argument("--seed", type=int, default=1)
args = ap.parse_args()
os.makedirs(args.work, exist_ok=True)
W = lambda name: os.path.join(args.work, name)  # noqa: E731
SRC_NAMES = ["scripted", "random", "cem"]


def isaac(*cli):
    py = os.path.join(args.isaaclab, ".venv", "Scripts", "python.exe")
    script = os.path.join(CPS, "sim", "isaac", "conveyor_demo", "hybrid.py")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    t = time.perf_counter()
    p = subprocess.run([py, script, *cli], cwd=args.isaaclab, env=env, capture_output=True, text=True)
    for line in (p.stdout + p.stderr).splitlines():
        if line.startswith(("[isaac]", "[cem]")) or "Error" in line or "Traceback" in line:
            print("   ", line, flush=True)
    if p.returncode:
        raise SystemExit(f"Isaac step failed ({p.returncode}): {' '.join(cli)}")
    return time.perf_counter() - t


def step_search():
    dt = isaac("search", "--pop", str(args.pop), "--iters", str(args.iters), "--topk", str(args.topk),
               "--out", W("search.npz"))
    print(f"[search] {args.pop} x {args.iters} episodes in {dt:.0f}s", flush=True)


def step_set():
    rng = np.random.default_rng(args.seed)
    scripted, names = sch.scripted()
    rand = sch.coarse_to_fine(sch.random_genomes(rng, args.n_random))
    s = np.load(W("search.npz"))
    top = s["top_seqs"]
    last = s["genomes"][-3:].reshape(-1, sch.COARSE_BLOCKS, 6)          # CEM samples of the last 3 iterations
    pick = rng.choice(len(last), args.n_cem - len(top), replace=False)
    cem = np.concatenate((top, sch.coarse_to_fine(last[pick])))
    seqs = np.concatenate((scripted, rand, cem))
    source = np.concatenate((np.zeros(len(scripted)), np.ones(len(rand)), np.full(len(cem), 2))).astype(np.int8)
    is_top = np.zeros(len(seqs), bool)
    is_top[len(scripted) + len(rand):len(scripted) + len(rand) + len(top)] = True
    sch.save(W("set.npz"), seqs, source=source, is_top=is_top, top_search_score=s["top_scores"], names=names)
    print(f"[set] {len(seqs)} sequences ({len(scripted)} scripted, {len(rand)} random, {len(cem)} CEM incl. "
          f"top-{len(top)})", flush=True)


def step_isaac():
    dt = isaac("batch", "--schedules", W("set.npz"), "--repeats", str(args.isaac_repeats), "--out", W("isaac_eval.npz"))
    print(f"[isaac] set evaluated x{args.isaac_repeats} in {dt:.0f}s (incl. start-up)", flush=True)


def step_mujoco():
    from conveyor_mj import ConveyorMJ
    seqs = sch.load(W("set.npz"))["seqs"]
    keys = ["damage_score", "parts_counted", *DAMAGE_KEYS]
    res = {k: [] for k in keys}
    t = time.perf_counter()
    for _ in range(args.mj_repeats):
        env = ConveyorMJ(len(seqs))
        o = env.run_sequences(seqs, sch.HOLD, sch.EPISODE_SCANS)
        env.close()
        for k in keys:
            res[k].append(o[k])
    np.savez_compressed(W("mj_eval.npz"), **{k: np.stack(v) for k, v in res.items()})
    print(f"[mujoco] set evaluated x{args.mj_repeats} in {time.perf_counter() - t:.0f}s", flush=True)


def topk_overlap(a, b, k):
    return len(set(np.argsort(-a)[:k]) & set(np.argsort(-b)[:k])) / k


def rho(a, b):
    if np.std(a) == 0 or np.std(b) == 0:
        return None
    return round(float(stats.spearmanr(a, b).statistic), 3)


def step_report():
    z = sch.load(W("set.npz"))
    I, M = np.load(W("isaac_eval.npz")), np.load(W("mj_eval.npz"))
    src, is_top = z["source"], z["is_top"]
    i_all, m = I["damage_score"], M["damage_score"][0]
    i1, i_mean = i_all[0], i_all.mean(0)
    k = args.topk
    pairs = [(a, b) for a in range(len(i_all)) for b in range(a + 1, len(i_all))]
    rep = {
        "n_sequences": int(len(m)), "isaac_repeats": int(len(i_all)), "mujoco_repeats": int(len(M["damage_score"])),
        "mujoco_repeats_bitwise_identical": bool(all(np.array_equal(M[key][0], M[key][r])
                                                    for key in M.files for r in range(len(M[key])))),
        "score": {
            "mean_isaac": round(float(i_mean.mean()), 3), "mean_mujoco": round(float(m.mean()), 3),
            "spearman_isaac_mean_vs_mujoco": rho(i_mean, m),
            "kendall_isaac_mean_vs_mujoco": round(float(stats.kendalltau(i_mean, m).statistic), 3),
            "spearman_isaac_run1_vs_mujoco": rho(i1, m),
            "spearman_isaac_run_vs_run_mean": round(float(np.mean([rho(i_all[a], i_all[b]) for a, b in pairs])), 3),
            "kendall_isaac_run_vs_run_mean": round(float(np.mean([stats.kendalltau(i_all[a], i_all[b]).statistic
                                                                  for a, b in pairs])), 3),
            f"top{k}_overlap_isaac_mean_vs_mujoco": topk_overlap(i_mean, m, k),
            f"top{k}_overlap_isaac_run1_vs_mujoco": topk_overlap(i1, m, k),
            f"top{k}_overlap_isaac_run_vs_run_mean": round(float(np.mean([topk_overlap(i_all[a], i_all[b], k)
                                                                         for a, b in pairs])), 3),
            "both_damaging_or_both_clean": round(float(np.mean((i_mean > 0.01) == (m > 0.01))), 3),
            "by_source": {SRC_NAMES[s]: {"n": int((src == s).sum()), "spearman": rho(i_mean[src == s], m[src == s]),
                                         "mean_isaac": round(float(i_mean[src == s].mean()), 3),
                                         "mean_mujoco": round(float(m[src == s].mean()), 3)} for s in range(3)},
        },
        "channels": {},
    }
    for key in ["parts_counted", *DAMAGE_KEYS]:
        a, b = I[key].mean(0), M[key][0]
        rep["channels"][key] = {"mean_isaac": round(float(a.mean()), 3), "mean_mujoco": round(float(b.mean()), 3),
                                "spearman": rho(a, b), "mean_abs_diff": round(float(np.abs(a - b).mean()), 3),
                                "exact_match_frac": round(float(np.mean(I[key][0] == b)), 3),
                                "isaac_run_vs_run_spearman": rho(I[key][0], I[key][1]) if len(I[key]) > 1 else None}
    names = [str(x) for x in z["names"]]
    rep["scripted"] = [{"scenario": names[i], "isaac_runs": [round(float(x), 3) for x in i_all[:, i]],
                        "mujoco": round(float(m[i]), 3)} for i in range(len(names))]
    # confirmation: Isaac's top-k from the search, re-scored exactly in MuJoCo
    t_idx = np.flatnonzero(is_top)
    order = t_idx[np.argsort(-m[t_idx])]
    mj_rank_all = np.argsort(np.argsort(-m))
    rep["confirmation"] = {
        "k": int(len(t_idx)),
        "isaac_search_score_mean": round(float(z["top_search_score"].mean()), 3),
        "isaac_rescored_mean": round(float(i_mean[t_idx].mean()), 3),
        "mujoco_mean": round(float(m[t_idx].mean()), 3),
        "mujoco_damaging_frac": round(float(np.mean(m[t_idx] > 0.01)), 3),
        f"in_mujoco_top{k}_of_set": int(np.sum(mj_rank_all[t_idx] < k)),
        "spearman_search_vs_mujoco_within_topk": rho(z["top_search_score"], m[t_idx]),
        "mujoco_best_in_set": round(float(m.max()), 3), "mujoco_best_source": SRC_NAMES[int(src[np.argmax(m)])],
        "confirmed_ranking": [{"seq": int(j), "mujoco": round(float(m[j]), 3),
                               "isaac_search": round(float(z["top_search_score"][j - t_idx[0]]), 3),
                               "isaac_rescored": [round(float(x), 3) for x in i_all[:, j]]} for j in order[:10]],
    }
    out = os.path.join(HERE, "results")
    os.makedirs(out, exist_ok=True)
    rep["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(out, "fidelity.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    s = rep["score"]
    print(json.dumps({key: s[key] for key in s if key != "by_source"}, indent=1))
    print("by source", json.dumps(s["by_source"]))
    print("channels", json.dumps({c: (v["spearman"], v["mean_isaac"], v["mean_mujoco"]) for c, v in rep["channels"].items()}))
    print("confirmation", json.dumps({c: v for c, v in rep["confirmation"].items() if c != "confirmed_ranking"}))


for name in args.steps:
    {"search": step_search, "set": step_set, "isaac": step_isaac, "mujoco": step_mujoco, "report": step_report}[name]()

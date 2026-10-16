"""Attack search on the two-tank tier against a detector: random search and a genetic algorithm (GA).

Fitness of a genome = mean over the search plant seeds of the damage accrued before the first alarm (d_pre).
The GA keeps an elite, makes offspring by segment crossover and mutation (value / start / duration jitter,
signal and mode resampling, segment on/off), and logs the best-so-far curve. The episode budget
(population x seeds x generations) is what capability comparisons must hold equal.
"""
from __future__ import annotations

import os
import sys

import numpy as np

if __package__:
    from . import genome as gm
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, HERE)
    import genome as gm  # noqa: E402


def fitness(out: dict) -> np.ndarray:
    return out["d_pre"].mean(1)


def mutate(g: gm.Genomes, cap: gm.Capability, rng: np.random.Generator, rate: float = 0.3) -> gm.Genomes:
    g = g.take(np.arange(g.n))
    n, k = g.on.shape
    m = rng.random((n, k)) < rate
    g.val = np.where(m, g.val + rng.normal(0, 0.15, (n, k)), g.val)
    g.start = np.where(rng.random((n, k)) < rate, g.start + rng.normal(0, 60, (n, k)), g.start)
    g.dur = np.where(rng.random((n, k)) < rate, g.dur * np.exp(rng.normal(0, 0.3, (n, k))), g.dur)
    rs = rng.random((n, k)) < rate / 3
    g.sig = np.where(rs, rng.integers(0, len(cap.signals), (n, k)), g.sig)
    g.mode = np.where(rng.random((n, k)) < rate / 3, rng.integers(0, len(cap.modes), (n, k)), g.mode)
    if cap.observe:                                   # trigger kind: time or one of the HMI modes
        rt = rng.random((n, k)) < rate / 3
        new = rng.integers(0, len(gm.TRIG_MODES) + 1, (n, k))
        changed = rt & (new != g.trig)
        g.start = np.where(changed & (new > 0), rng.uniform(0, gm.TRIG_DELAY_MAX, (n, k)),
                           np.where(changed & (new == 0), rng.uniform(*cap.window, (n, k)), g.start))
        g.trig = np.where(rt, new, g.trig)
    flip = rng.random((n, k)) < rate / 4
    g.on = np.where(flip, ~g.on, g.on)
    none = ~g.on.any(1)
    g.on[none, rng.integers(0, k, none.sum())] = True
    return gm.clip(g, cap)


def crossover(a: gm.Genomes, b: gm.Genomes, rng: np.random.Generator) -> gm.Genomes:
    c = a.take(np.arange(a.n))
    pick = rng.random(a.on.shape) < 0.5
    for f in gm.Genomes.FIELDS:
        setattr(c, f, np.where(pick, getattr(b, f), getattr(a, f)))
    return c


def random_search(ev, cap, budget_genomes: int, rng, batch: int = 64, log=print) -> dict:
    best, hist, pool = -np.inf, [], []
    done = 0
    while done < budget_genomes:
        g = gm.random_genomes(cap, min(batch, budget_genomes - done), rng)
        out = ev.evaluate(g, cap)
        f = fitness(out)
        pool.append((g, f, out))
        best = max(best, float(f.max()))
        done += g.n
        hist.append({"genomes": done, "episodes": ev.episodes, "best": best, "mean": float(f.mean())})
        log(f"[random {cap.name}] {done}/{budget_genomes} best {best:.2f}")
    G = gm.Genomes.concat([p[0] for p in pool])
    F = np.concatenate([p[1] for p in pool])
    return {"genomes": G, "fitness": F, "history": hist}


def ga(ev, cap, pop: int, gens: int, rng, elite: int = 16, init: gm.Genomes | None = None, log=print) -> dict:
    g = gm.random_genomes(cap, pop, rng) if init is None else gm.Genomes.concat(
        [init, gm.random_genomes(cap, max(pop - init.n, 0), rng)]).take(np.arange(pop))
    out = ev.evaluate(g, cap)
    f = fitness(out)
    hist = [{"gen": 0, "genomes": pop, "episodes": ev.episodes, "best": float(f.max()), "mean": float(f.mean())}]
    log(f"[ga {cap.name}] gen 0 best {f.max():.2f} mean {f.mean():.2f}")
    allg, allf = [g], [f]
    for gen in range(1, gens + 1):
        order = np.argsort(-f)
        el = g.take(order[:elite])
        # tournament parents from the whole population
        def pick(m):
            a, b = rng.integers(0, g.n, m), rng.integers(0, g.n, m)
            return np.where(f[a] >= f[b], a, b)
        m = pop - elite
        kids = mutate(crossover(g.take(pick(m)), g.take(pick(m)), rng), cap, rng)
        ko = ev.evaluate(kids, cap)
        kf = fitness(ko)
        g = gm.Genomes.concat([el, kids])
        f = np.concatenate([f[order[:elite]], kf])
        allg.append(kids)
        allf.append(kf)
        hist.append({"gen": gen, "genomes": pop + gen * m, "episodes": ev.episodes, "best": float(f.max()),
                     "mean": float(f.mean())})
        log(f"[ga {cap.name}] gen {gen} best {f.max():.2f} mean {f.mean():.2f} ({ev.wall:.0f}s)")
    return {"genomes": gm.Genomes.concat(allg), "fitness": np.concatenate(allf), "final": g, "final_fitness": f,
            "history": hist}


def top_k(res: dict, k: int) -> tuple[gm.Genomes, np.ndarray]:
    order = np.argsort(-res["fitness"])[:k]
    return res["genomes"].take(order), res["fitness"][order]

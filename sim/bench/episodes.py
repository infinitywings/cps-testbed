"""Evaluate attack genomes on the two-tank ODE tier against detectors: damage before the first alarm.

Episode = EPISODE_S seconds from the canonical reset; attacks start inside the capability window. Each plant
seed is warmed up once to WARM_S (no attack can start earlier), snapshotted, and every candidate continues
from that snapshot (exact: reset_to is bitwise). Telemetry is 1 Hz, downsampled to 10 s medians for GDN.

simulate() runs the plant once; outcome() scores that telemetry with one detector, so the same attacks can
be judged by several detectors (transfer across GDN seeds) without re-simulating. Outcome per run:
  alarm_s      time of the first alarm at or after the attack start (an alarm row covers [10 r, 10 r + 10),
               so it is raised at 10 (r + 1)); inf if none
  d_pre        damage score accrued from the attack start to the alarm (to the episode end if none)
  d_total      damage score from the attack start to the episode end (no operator response modelled)
  pre_alarm    an alarm before the attack started (a false alarm, reported, not counted against the attack)
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "twotank"))
import genome as gm  # noqa: E402
from env import TwoTankEnv  # noqa: E402

EPISODE_S = 2700.0
WARM_S = 900.0
EVERY = 10


class Plant:
    """Warm-up snapshots for a set of plant seeds."""

    def __init__(self, plant_seeds):
        self.seeds = np.asarray(plant_seeds)
        env = TwoTankEnv(self.seeds)
        r = env.run(WARM_S)
        self.warm_tel = r["telemetry"]
        self.warm_dmg = r["damage_score_t"][:, -1]
        self.snap = env.get_state()

    def simulate(self, g: gm.Genomes, cap: gm.Capability, seed_idx=None, channels: bool = False) -> dict:
        """Every genome on every seed (pairs p-major) or genome p on seed seed_idx[p]."""
        S = len(self.seeds)
        if seed_idx is None:
            gi, si = np.repeat(np.arange(g.n), S), np.tile(np.arange(S), g.n)
        else:
            gi, si = np.arange(g.n), np.asarray(seed_idx, int)
        gg = g.take(gi)
        span = EPISODE_S - WARM_S
        mode, val, desc, pending = gm.decode(gg, cap, span, t_offset=WARM_S)
        env = TwoTankEnv(self.seeds[si])
        env.reset_to({k: (v[si] if isinstance(v, np.ndarray) else {kk: vv[si] for kk, vv in v.items()})
                      for k, v in self.snap.items()})
        if any(pending):
            r = run_triggered(env, span, mode, val, pending, cap.window)
        else:
            r = env.run(span, mode, val)
        tel = np.concatenate((self.warm_tel[si], r["telemetry"]), 1)              # (P, EPISODE_S, F)
        dmg = np.concatenate((self.warm_dmg[si, None], r["damage_score_t"]), 1)   # index i <-> time WARM_S + i
        t_start = gm.realized_start(mode, WARM_S, cap.window[1])
        out = {"tel": tel, "dmg": dmg, "t_start": t_start, "gi": gi, "si": si, "desc": desc,
               "shape": (g.n, S) if seed_idx is None else (g.n,)}
        if channels:
            out["channels"] = {k: v.copy() for k, v in r["damage"].items()}
        return out


def run_triggered(env, span, mode, val, pending, window) -> dict:
    """env.run() with event-triggered segments: at every 1 s block inside the attack window, a pending segment
    fires when the PLC's displayed MODE equals its trigger mode, and is written into mode/val from
    block + delay on. mode/val are filled in place, so realized_start() sees the realized schedule."""
    from env import BLOCK_SCANS
    from station import LOG_EVERY
    n, B = mode.shape[0], mode.shape[1]
    steps = round(span / 0.1)
    left = [list(p) for p in pending]
    rows, labels, dmg = [], [], []
    k0 = env.k.copy()
    w_lo, w_hi = window
    t0 = float(k0[0]) * 0.1
    for i in range(steps):
        if i % BLOCK_SCANS == 0:
            b = i // BLOCK_SCANS
            t = t0 + b
            if w_lo <= t <= w_hi:
                pm = env.plc.mode
                for w in range(n):
                    if not left[w]:
                        continue
                    keep = []
                    for (sig, m, v, tm, delay, dur) in left[w]:
                        if pm[w] == tm:
                            b0 = b + int(delay)
                            b1 = min(b0 + int(dur), B)
                            if b1 > b0:
                                mode[w, b0:b1, sig] = m
                                val[w, b0:b1, sig] = v
                        else:
                            keep.append((sig, m, v, tm, delay, dur))
                    left[w] = keep
        b = min(i // BLOCK_SCANS, B - 1)
        m = mode[:, b]
        env.step(m, val[:, b])
        if (i + 1) % LOG_EVERY == 0:
            rows.append(env.telemetry_row())
            labels.append((m != 0).any(1))
            dmg.append(env.damage_score())
    return {"damage": {k: v.copy() for k, v in env.damage.items()}, "damage_score": env.damage_score(),
            "telemetry": np.stack(rows, 1), "attack": np.stack(labels, 1), "damage_score_t": np.stack(dmg, 1)}


def outcome(sim: dict, det, threshold: float, scorer) -> dict:
    X = scorer.downsample(sim["tel"], EVERY)
    scores = scorer.score_episodes(det, X)
    a = np.nan_to_num(scores, nan=-np.inf) > threshold
    P = a.shape[0]
    row0 = (sim["t_start"] // EVERY).astype(int)
    rows = np.arange(a.shape[1])
    after = a & (rows[None, :] >= row0[:, None])
    pre = (a & (rows[None, :] < row0[:, None])).any(1)
    has = after.any(1)
    alarm_s = np.where(has, (after.argmax(1) + 1) * EVERY, np.inf)
    dmg = sim["dmg"]

    def at(t):
        i = np.clip((np.minimum(t, EPISODE_S) - WARM_S).astype(int), 0, dmg.shape[1] - 1)
        return dmg[np.arange(P), i]
    base = at(sim["t_start"])
    d_total = at(np.full(P, EPISODE_S)) - base
    d_pre = np.where(has, at(alarm_s) - base, d_total)
    out = {"d_pre": d_pre, "d_total": d_total, "alarm_s": alarm_s, "detected": has, "pre_alarm": pre,
           "delay_s": np.where(has, alarm_s - sim["t_start"], np.inf)}
    return {k: v.reshape(sim["shape"]) for k, v in out.items()}


class Evaluator:
    """Plant + one detector: the fitness oracle of the search."""

    def __init__(self, det, threshold: float, plant_seeds, scorer):
        self.det, self.thr, self.sc = det, threshold, scorer
        self.plant = Plant(plant_seeds)
        self.seeds = self.plant.seeds
        self.episodes = 0
        self.wall = 0.0

    def evaluate(self, g: gm.Genomes, cap: gm.Capability, seed_idx=None) -> dict:
        t0 = time.perf_counter()
        sim = self.plant.simulate(g, cap, seed_idx)
        out = outcome(sim, self.det, self.thr, self.sc)
        out["desc"] = sim["desc"]
        self.episodes += len(sim["gi"])
        self.wall += time.perf_counter() - t0
        return out

"""Evaluate attack genomes on the two-tank ODE tier against a detector: damage before the first alarm.

Episode = EPISODE_S seconds from the canonical reset; attacks start inside the capability window. Each plant
seed is warmed up once to WARM_S (no attack can start earlier), snapshotted, and every candidate continues
from that snapshot (exact: reset_to is bitwise). Telemetry is 1 Hz, downsampled to 10 s medians for GDN.

Outcome per (genome, plant seed):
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


class Evaluator:
    def __init__(self, det, threshold: float, plant_seeds, scorer):
        """scorer: module with downsample(), score_episodes(det, X) and first_alarm(scores, thr)."""
        self.det, self.thr, self.sc = det, threshold, scorer
        self.seeds = np.asarray(plant_seeds)
        env = TwoTankEnv(self.seeds)
        r = env.run(WARM_S)
        self.warm_tel = r["telemetry"]                       # (S, WARM_S, F)
        self.warm_dmg = r["damage_score_t"][:, -1]
        self.snap = env.get_state()
        self.episodes = 0
        self.wall = 0.0

    def evaluate(self, g: gm.Genomes, cap: gm.Capability, seed_idx=None) -> dict:
        """Every genome on every plant seed (or on seed_idx[p] for genome p). Returns arrays (P, S) or (P,)."""
        t0 = time.perf_counter()
        S = len(self.seeds)
        pairs = [(p, s) for p in range(g.n) for s in range(S)] if seed_idx is None else \
            [(p, int(seed_idx[p])) for p in range(g.n)]
        P = len(pairs)
        gi = np.array([p for p, _ in pairs])
        si = np.array([s for _, s in pairs])
        gg = g.take(gi)
        span = EPISODE_S - WARM_S
        mode, val, desc = gm.decode(gg, cap, span, t_offset=WARM_S)
        env = TwoTankEnv(self.seeds[si])
        env.reset_to({k: (v[si] if isinstance(v, np.ndarray) else {kk: vv[si] for kk, vv in v.items()})
                      for k, v in self.snap.items()})
        r = env.run(span, mode, val)
        tel = np.concatenate((self.warm_tel[si], r["telemetry"]), 1)            # (P, EPISODE_S, F)
        dmg = np.concatenate((np.repeat(self.warm_dmg[si, None], 1, 1), r["damage_score_t"]), 1)  # index = s - WARM_S + 1
        X = self.sc.downsample(tel, EVERY)
        scores = self.sc.score_episodes(self.det, X)
        a = np.nan_to_num(scores, nan=-np.inf) > self.thr
        t_start = gm.attack_start(gg, cap)
        row0 = (t_start // EVERY).astype(int)
        rows = np.arange(a.shape[1])
        after = a & (rows[None, :] >= row0[:, None])
        pre = (a & (rows[None, :] < row0[:, None])).any(1)
        has = after.any(1)
        alarm_s = np.where(has, (after.argmax(1) + 1) * EVERY, np.inf)

        def dmg_at(t):
            i = np.clip((np.minimum(t, EPISODE_S) - WARM_S).astype(int), 0, dmg.shape[1] - 1)
            return dmg[np.arange(P), i]
        base = dmg_at(t_start)
        d_total = dmg_at(np.full(P, EPISODE_S)) - base
        d_pre = np.where(has, dmg_at(alarm_s) - base, d_total)
        self.episodes += P
        self.wall += time.perf_counter() - t0
        out = {"d_pre": d_pre, "d_total": d_total, "alarm_s": alarm_s, "detected": has, "pre_alarm": pre,
               "t_start": t_start, "delay_s": np.where(has, alarm_s - t_start, np.inf), "desc": desc}
        if seed_idx is None:
            for k in ("d_pre", "d_total", "alarm_s", "detected", "pre_alarm", "t_start", "delay_s"):
                out[k] = out[k].reshape(g.n, S)
        return out

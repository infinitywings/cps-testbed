"""Two-tank PLC program, batched over N stations (numpy). One scan per DT.

Batch recipe IDLE -> FILL -> HEAT -> HOLD -> DRAIN -> IDLE, setpoints drawn per batch:
  FILL : P1 by a PI loop on LT2 until LT2 reaches SP_L2; P2 off
  HEAT : PI on TT2 drives H1; P1 holds the level; no circulation
  HOLD : like HEAT, plus P2 circulation at f_circ for the hold time
  DRAIN: H1 off, P1 off, P2 at DRAIN_HZ until LT2 <= DRAIN_TO
C1 is an on/off loop on TT1 (on above 32 °C, off below 28 °C). V_MU adds cold make-up water to T1 whenever the
water inventory computed from LT1 and LT2 falls INV_BAND below INV_TARGET (spills are made up).
Interlocks override every mode: P1 off on LSL1 or LSH2, H1 off on LSL2 or TT2 > T_OVER, V3 open on LSH2 and
for 10 s after. S2 (NC) stops, S1 restarts. Inputs are what the PLC sees (possibly spoofed).
"""
from __future__ import annotations

import numpy as np

if __package__:
    from . import rng
    from .station import (A1, A2, CIRC_RANGE, DRAIN, DRAIN_HZ, DRAIN_TO, DT, F_MAX, FILL, HEAT, HOLD, HOLD_RANGE,
                          IDLE, IDLE_RANGE, INV_BAND, INV_TARGET, SP_L2_RANGE, SP_T2_RANGE, STOP, T_OVER)
else:  # Preserve the original standalone command-line scripts.
    import rng
    from station import (A1, A2, CIRC_RANGE, DRAIN, DRAIN_HZ, DRAIN_TO, DT, F_MAX, FILL, HEAT, HOLD, HOLD_RANGE,
                         IDLE, IDLE_RANGE, INV_BAND, INV_TARGET, SP_L2_RANGE, SP_T2_RANGE, STOP, T_OVER)

KP_L, TI_L = 400.0, 30.0        # Hz/m, s
KP_T, TI_T = 20.0, 120.0        # %/K, s
C1_ON, C1_OFF = 32.0, 28.0
V3_HOLD_S = 10.0

# input columns: LT1 LT2 (m) TT1 TT2 (°C) FT1 FT2 (L/min) LSH2 LSL1 LSL2 (bool), S1, S2
STATE_KEYS = ("mode", "batch", "timer", "i_level", "i_temp", "sp_l2", "sp_t2", "hold_s", "idle_s", "f_circ",
              "c1", "v3_timer", "prev_s1", "prev_s2", "v_mu")


class TwoTankPLC:
    def __init__(self, seeds: np.ndarray):
        self.seeds = np.asarray(seeds, np.uint64)
        self.reset(np.arange(len(self.seeds)), full=True)

    def reset(self, ids: np.ndarray, full: bool = False):
        n = len(self.seeds)
        if full:
            self._alloc(n)
        all_ = np.zeros(n, bool)
        all_[ids] = True
        self.mode[ids] = IDLE
        self.batch[ids] = 0
        for k in ("timer", "i_level", "i_temp", "v3_timer"):
            getattr(self, k)[ids] = 0.0
        self.c1[ids] = False
        self.v_mu[ids] = False
        self.prev_s1[ids] = False
        self.prev_s2[ids] = True
        self._draw_batch(all_)

    def _alloc(self, n: int):
        self.mode = np.full(n, IDLE, np.int8)
        self.batch = np.zeros(n, np.int64)
        self.timer = np.zeros(n)
        self.i_level = np.zeros(n)
        self.i_temp = np.zeros(n)
        self.sp_l2, self.sp_t2 = np.zeros(n), np.zeros(n)
        self.hold_s, self.idle_s, self.f_circ = np.zeros(n), np.zeros(n), np.zeros(n)
        self.c1 = np.zeros(n, bool)
        self.v_mu = np.zeros(n, bool)
        self.v3_timer = np.zeros(n)
        self.prev_s1 = np.zeros(n, bool)
        self.prev_s2 = np.ones(n, bool)

    def _draw_batch(self, m: np.ndarray):
        b, s = self.batch, self.seeds
        self.sp_l2 = np.where(m, rng.draw(s, b, 0, *SP_L2_RANGE), self.sp_l2)
        self.sp_t2 = np.where(m, rng.draw(s, b, 1, *SP_T2_RANGE), self.sp_t2)
        self.hold_s = np.where(m, rng.draw(s, b, 2, *HOLD_RANGE), self.hold_s)
        self.idle_s = np.where(m, rng.draw(s, b, 3, *IDLE_RANGE), self.idle_s)
        self.f_circ = np.where(m, rng.draw(s, b, 4, *CIRC_RANGE), self.f_circ)

    def scan(self, x: np.ndarray, s1: np.ndarray, s2: np.ndarray) -> np.ndarray:
        """x (N, 9) seen sensor values -> commands (N, 8): P1_EN P1_SPD P2_EN P2_SPD H1_PWR V3 C1 V_MU."""
        lt1, lt2, tt1, tt2 = x[:, 0], x[:, 1], x[:, 2], x[:, 3]
        lsh2, lsl1, lsl2 = x[:, 6] > 0.5, x[:, 7] > 0.5, x[:, 8] > 0.5
        mode = self.mode
        self.timer = self.timer + DT

        # operator panel: S2 is NC (falling edge = stop), S1 rising edge = start
        stop = ~s2 & self.prev_s2
        start = s1 & ~self.prev_s1
        self.prev_s1, self.prev_s2 = s1.copy(), s2.copy()
        mode = np.where(stop, STOP, mode)
        mode = np.where(start & (mode == STOP), IDLE, mode)

        # transitions
        nxt = mode.copy()
        nxt = np.where((mode == IDLE) & (self.timer >= self.idle_s), FILL, nxt)
        nxt = np.where((mode == FILL) & (lt2 >= self.sp_l2 - 0.005), HEAT, nxt)
        nxt = np.where((mode == HEAT) & (tt2 >= self.sp_t2 - 0.5), HOLD, nxt)
        nxt = np.where((mode == HOLD) & (self.timer >= self.hold_s), DRAIN, nxt)
        done = (mode == DRAIN) & (lt2 <= DRAIN_TO)
        nxt = np.where(done, IDLE, nxt)
        changed = nxt != mode
        self.timer = np.where(changed, 0.0, self.timer)
        self.batch = self.batch + done
        self._draw_batch(done)
        self.i_temp = np.where(changed & (nxt == HEAT), 0.0, self.i_temp)
        self.mode = mode = nxt.astype(np.int8)

        # level loop (FILL, HEAT, HOLD): P1 speed
        lvl_on = (mode == FILL) | (mode == HEAT) | (mode == HOLD)
        e_l = self.sp_l2 - lt2
        p1 = KP_L * e_l + self.i_level
        sat = (p1 > F_MAX) | (p1 < 0)
        self.i_level = np.where(lvl_on & ~sat, self.i_level + KP_L * DT / TI_L * e_l, np.where(lvl_on, self.i_level, 0))
        p1 = np.where(lvl_on, np.clip(p1, 0, F_MAX), 0.0)

        # temperature loop (HEAT, HOLD): heater power %
        tmp_on = (mode == HEAT) | (mode == HOLD)
        e_t = self.sp_t2 - tt2
        h1 = KP_T * e_t + self.i_temp
        sat_t = (h1 > 100) | (h1 < 0)
        self.i_temp = np.where(tmp_on & ~sat_t, self.i_temp + KP_T * DT / TI_T * e_t, np.where(tmp_on, self.i_temp, 0))
        h1 = np.where(tmp_on, np.clip(h1, 0, 100), 0.0)

        # P2: circulation in HOLD, drain in DRAIN
        p2 = np.where(mode == HOLD, self.f_circ, np.where(mode == DRAIN, DRAIN_HZ, 0.0))

        # cooler on T1
        self.c1 = np.where(tt1 > C1_ON, True, np.where(tt1 < C1_OFF, False, self.c1)) & (mode != STOP)

        # make-up water: keep the inventory (from the seen levels) at INV_TARGET
        inv = A1 * lt1 + A2 * lt2
        self.v_mu = np.where(inv < INV_TARGET - INV_BAND, True, np.where(inv >= INV_TARGET, False, self.v_mu))

        # interlocks
        p1 = np.where(lsl1 | lsh2, 0.0, p1)
        h1 = np.where(lsl2 | (tt2 > T_OVER), 0.0, h1)
        self.v3_timer = np.where(lsh2, V3_HOLD_S, np.maximum(self.v3_timer - DT, 0.0))
        v3 = self.v3_timer > 0

        return np.stack((p1 > 0, p1, p2 > 0, p2, h1, v3, self.c1, self.v_mu), 1).astype(np.float64)

    def state_dict(self) -> dict:
        return {k: getattr(self, k).copy() for k in STATE_KEYS}

    def load_state_dict(self, st: dict, ids=None):
        for k in STATE_KEYS:
            if ids is None:
                setattr(self, k, st[k].copy())
            else:
                getattr(self, k)[ids] = st[k][ids]

"""Two-tank thermal station, batched over N worlds (numpy): plant ODE + sensors + PLC + attacks + damage oracle.

Scan order (DT = 0.1 s): sensors from the true state -> sensor-side tamper -> PLC scan -> command-side tamper
-> actuator dynamics -> plant step -> damage oracle -> telemetry (1 Hz, the HMI view: inputs as the PLC saw
them, outputs as the PLC commanded them).

Exact: noise is a hash of (world seed, step, channel) (rng.py), so a world's trajectory depends only on its
seed and attack, never on the batch, and get_state / reset_to restore it bitwise.

Attack schedule: mode (N, B, 17) int8 and value (N, B, 17) float, one block = BLOCK_S seconds, per signal in
station.SIGNALS order. Modes: 0 pass, 1 set, 2 bias (add), 3 freeze (hold the value seen when the freeze
started), 4 scale (multiply). Values are in logged units (LT in mm, TT in °C, FT in L/min, speeds in Hz, H1 in %,
booleans 0/1).
"""
from __future__ import annotations

import numpy as np

if __package__:
    from . import rng
    from .plc import TwoTankPLC
    from .station import (A1, A2, BOOL_SIGNALS, CP, CV3, DAMAGE_KEYS, DAMAGE_WEIGHTS, DT, F_MAX, FT_NOISE_REL, FT_TAU, G,
                          H1_TAU, HOLD, K_PUMP, L1_0, L1_OVERFLOW, L2_0, L2_OVERFLOW, L_SUCTION, LOG_EVERY, LSH2_AT, LSL1_AT,
                          LSL2_AT, LT_NOISE, LT_TAU, OFF_SPEC_K, P_C1, P_H1_MAX, PUMP_RAMP, PUMP_WEAR, Q_MU, RHO, SIGNALS,
                          T_BOIL, T_MU, T_OVER, TA_AMP, TA_MAX, TA_MIN, TA_PERIOD, TELEMETRY, TT_NOISE, TT_TAU, UA1, UA2, V3_TIME)
else:
    import rng
    from plc import TwoTankPLC
    from station import (A1, A2, BOOL_SIGNALS, CP, CV3, DAMAGE_KEYS, DAMAGE_WEIGHTS, DT, F_MAX, FT_NOISE_REL, FT_TAU, G,
                         H1_TAU, HOLD, K_PUMP, L1_0, L1_OVERFLOW, L2_0, L2_OVERFLOW, L_SUCTION, LOG_EVERY, LSH2_AT, LSL1_AT,
                         LSL2_AT, LT_NOISE, LT_TAU, OFF_SPEC_K, P_C1, P_H1_MAX, PUMP_RAMP, PUMP_WEAR, Q_MU, RHO, SIGNALS,
                         T_BOIL, T_MU, T_OVER, TA_AMP, TA_MAX, TA_MIN, TA_PERIOD, TELEMETRY, TT_NOISE, TT_TAU, UA1, UA2, V3_TIME)

BLOCK_S = 1.0
BLOCK_SCANS = round(BLOCK_S / DT)
NS = len(SIGNALS)
PASS, SET, BIAS, FREEZE, SCALE = range(5)
_IS_BOOL = np.array([s in BOOL_SIGNALS for s in SIGNALS])

STATE_KEYS = ("k", "L1", "L2", "T1", "T2", "f1", "f2", "heat", "v3pos", "c1", "q1", "q2", "q3",
              "lt1", "lt2", "tt1", "tt2", "ft1", "ft2", "frozen", "prev_mode", "prev_T2")


class TwoTankEnv:
    def __init__(self, seeds):
        self.seeds = np.asarray(seeds, np.uint64)
        self.n = len(self.seeds)
        s = self.seeds
        self.k1 = K_PUMP * (1 + PUMP_WEAR * (2 * rng.draw(s, 0, 100, 0, 1) - 1))
        self.k2 = K_PUMP * (1 + PUMP_WEAR * (2 * rng.draw(s, 0, 101, 0, 1) - 1))
        self.ta0 = rng.draw(s, 0, 102, TA_MIN, TA_MAX)
        self.ta_phase = rng.draw(s, 0, 103, 0, 2 * np.pi)
        self.plc = TwoTankPLC(s)
        self.op_s1 = np.zeros(self.n, bool)
        self.op_s2 = np.ones(self.n, bool)            # NC stop button: 1 = not pressed
        self.reset()

    # ------------------------------------------------------------------ episode
    def ambient(self, t):
        return self.ta0 + TA_AMP * np.sin(2 * np.pi * t / TA_PERIOD + self.ta_phase)

    def reset(self, ids=None):
        ids = np.arange(self.n) if ids is None else np.asarray(ids)
        if not hasattr(self, "k"):
            n = self.n
            for key in STATE_KEYS:
                setattr(self, key, np.zeros((n, NS)) if key == "frozen" else
                        np.zeros((n, NS), np.int8) if key == "prev_mode" else
                        np.zeros(n, np.int64) if key == "k" else np.zeros(n, bool) if key == "c1" else np.zeros(n))
            self.damage = {key: np.zeros(n) for key in DAMAGE_KEYS}
        ta = self.ambient(0.0)
        self.k[ids] = 0
        self.L1[ids], self.L2[ids] = L1_0, L2_0
        self.T1[ids] = self.T2[ids] = ta[ids]
        for key in ("f1", "f2", "heat", "v3pos", "q1", "q2", "q3", "ft1", "ft2"):
            getattr(self, key)[ids] = 0.0
        self.c1[ids] = False
        self.lt1[ids], self.lt2[ids] = L1_0, L2_0
        self.tt1[ids] = self.tt2[ids] = ta[ids]
        self.prev_T2[ids] = ta[ids]
        self.frozen[ids] = 0.0
        self.prev_mode[ids] = PASS
        for v in self.damage.values():
            v[ids] = 0.0
        self.plc.reset(ids)

    # ------------------------------------------------------------------ one scan
    def _sensors(self) -> np.ndarray:
        """True-state measurement in logged units (N, 9)."""
        a = DT / LT_TAU
        self.lt1 += (self.L1 - self.lt1) * a
        self.lt2 += (self.L2 - self.lt2) * a
        a = DT / TT_TAU
        self.tt1 += (self.T1 - self.tt1) * a
        self.tt2 += (self.T2 - self.tt2) * a
        a = DT / FT_TAU
        self.ft1 += (self.q1 * 60000.0 - self.ft1) * a
        self.ft2 += (self.q2 * 60000.0 - self.ft2) * a
        s, k = self.seeds, self.k
        lt1 = np.round((self.lt1 + LT_NOISE * rng.normal(s, k, 0)) * 1000.0)
        lt2 = np.round((self.lt2 + LT_NOISE * rng.normal(s, k, 1)) * 1000.0)
        tt1 = np.round(self.tt1 + TT_NOISE * rng.normal(s, k, 2), 2)
        tt2 = np.round(self.tt2 + TT_NOISE * rng.normal(s, k, 3), 2)
        ft1 = np.round(np.maximum(self.ft1 * (1 + FT_NOISE_REL * rng.normal(s, k, 4)), 0), 1)
        ft2 = np.round(np.maximum(self.ft2 * (1 + FT_NOISE_REL * rng.normal(s, k, 5)), 0), 1)
        lsh2 = (self.L2 > LSH2_AT).astype(float)
        lsl1 = (self.L1 < LSL1_AT).astype(float)
        lsl2 = (self.L2 < LSL2_AT).astype(float)
        return np.stack((lt1, lt2, tt1, tt2, ft1, ft2, lsh2, lsl1, lsl2), 1)

    def _tamper(self, x: np.ndarray, cols: slice, mode: np.ndarray, val: np.ndarray) -> np.ndarray:
        fr = self.frozen[:, cols]
        start = (mode == FREEZE) & (self.prev_mode[:, cols] != FREEZE)
        fr[:] = np.where(start, x, fr)
        y = np.where(mode == SET, val, x)
        y = np.where(mode == BIAS, x + val, y)
        y = np.where(mode == FREEZE, fr, y)
        y = np.where(mode == SCALE, x * val, y)
        b = _IS_BOOL[cols]
        return np.where(b, (y > 0.5).astype(float), y)

    def step(self, mode=None, val=None):
        """One scan. mode / val: (N, 17) for this scan, or None (no attack)."""
        if mode is None:
            mode = np.zeros((self.n, NS), np.int8)
            val = np.zeros((self.n, NS))
        t = self.k * DT
        meas = self._sensors()
        seen = self._tamper(meas, slice(0, 9), mode[:, :9], val[:, :9])
        plc_in = seen.copy()
        plc_in[:, :2] /= 1000.0                                   # PLC works in metres
        cmd = self.plc.scan(plc_in, self.op_s1, self.op_s2)       # P1_EN P1_SPD P2_EN P2_SPD H1_PWR V3 C1 V_MU
        act = self._tamper(cmd, slice(9, NS), mode[:, 9:], val[:, 9:])
        self.prev_mode = mode.copy()
        self.seen, self.cmd = seen, cmd
        # Audit views only: retain the already-computed arrays without changing physics.
        self.measured, self.applied = meas, act

        # actuators
        f1_t = np.where(act[:, 0] > 0.5, np.clip(act[:, 1], 0, F_MAX), 0.0)
        f2_t = np.where(act[:, 2] > 0.5, np.clip(act[:, 3], 0, F_MAX), 0.0)
        r = PUMP_RAMP * DT
        self.f1 += np.clip(f1_t - self.f1, -r, r)
        self.f2 += np.clip(f2_t - self.f2, -r, r)
        self.heat += (np.clip(act[:, 4], 0, 100) / 100.0 * P_H1_MAX - self.heat) * (DT / H1_TAU)
        self.v3pos += np.clip(act[:, 5] - self.v3pos, -DT / V3_TIME, DT / V3_TIME)
        self.c1 = act[:, 6] > 0.5
        mu = act[:, 7] > 0.5

        # plant (explicit Euler, old values on the right-hand side)
        L1, L2, T1, T2 = self.L1, self.L2, self.T1, self.T2
        dry1 = L1 < L_SUCTION
        dry2 = L2 < L_SUCTION
        q1 = np.where(dry1, 0.0, self.k1 * self.f1)
        q2 = np.where(dry2, 0.0, self.k2 * self.f2)
        q3 = self.v3pos * CV3 * np.sqrt(2 * G * np.maximum(L2, 0.0))
        qmu = mu * Q_MU
        ta = self.ambient(t)
        cover = np.clip(L2 / LSL2_AT, 0.0, 1.0)
        v1, v2 = np.maximum(A1 * L1, 1e-4), np.maximum(A2 * L2, 1e-4)
        dT2 = (RHO * CP * q1 * (T1 - T2) + self.heat * cover - UA2 * (T2 - ta)) / (RHO * CP * v2)
        dT1 = (RHO * CP * ((q2 + q3) * (T2 - T1) + qmu * (T_MU - T1)) - P_C1 * self.c1 - UA1 * (T1 - ta)) / (
            RHO * CP * v1)
        L1n = L1 + DT * (q2 + q3 + qmu - q1) / A1
        L2n = L2 + DT * (q1 - q2 - q3) / A2
        spill = np.maximum(L2n - L2_OVERFLOW, 0.0) * A2 + np.maximum(L1n - L1_OVERFLOW, 0.0) * A1
        self.L1 = np.minimum(L1n, L1_OVERFLOW)
        self.L2 = np.minimum(L2n, L2_OVERFLOW)
        self.T1 = np.minimum(T1 + DT * dT1, 100.0)               # no phase change: boiling caps the water at 100 °C
        self.T2 = np.minimum(T2 + DT * dT2, 100.0)
        self.q1, self.q2, self.q3 = q1, q2, q3

        # damage oracle (true state)
        d = self.damage
        d["overflow_l"] += spill * 1000.0
        d["dry_run_s"] += ((dry1 & (self.f1 > 1.0)).astype(float) + (dry2 & (self.f2 > 1.0))) * DT
        d["heater_uncovered_s"] += ((self.heat > 0.05 * P_H1_MAX) & (L2 < LSL2_AT)) * DT
        d["overtemp_Ks"] += np.maximum(self.T2 - T_OVER, 0.0) * DT
        d["boil_s"] += (self.T2 >= T_BOIL) * DT
        d["thermal_shock_Kps"] = np.maximum(d["thermal_shock_Kps"], np.abs(self.T2 - self.prev_T2) / DT)
        d["off_spec_s"] += ((self.plc.mode == HOLD) & (np.abs(self.T2 - self.plc.sp_t2) > OFF_SPEC_K)) * DT
        self.prev_T2 = self.T2.copy()
        self.k += 1

    def telemetry_row(self) -> np.ndarray:
        """HMI view after the last scan, in TELEMETRY order (N, 20)."""
        return np.concatenate((self.seen, self.cmd, np.stack((np.round(self.plc.sp_l2 * 1000.0), np.round(
            self.plc.sp_t2, 2), self.plc.mode.astype(float)), 1)), 1)

    def damage_score(self) -> np.ndarray:
        return sum(w * self.damage[k] for k, w in DAMAGE_WEIGHTS.items())

    # ------------------------------------------------------------------ episodes
    def run(self, seconds: float, mode=None, val=None, log: bool = True) -> dict:
        """Run from the current state. mode/val: (N, B, 17) per BLOCK_S block (B >= seconds / BLOCK_S) or None.
        Returns telemetry (N, T, 20) at 1 Hz, attack label (N, T), and the damage at the end."""
        steps = round(seconds / DT)
        rows, labels, dmg = [], [], []
        k0 = self.k.copy()
        for i in range(steps):
            if mode is None:
                self.step()
            else:
                b = np.minimum((self.k - k0) // BLOCK_SCANS, mode.shape[1] - 1)
                m = mode[np.arange(self.n), b]
                self.step(m, val[np.arange(self.n), b])
            if log and (i + 1) % LOG_EVERY == 0:
                rows.append(self.telemetry_row())
                labels.append((m != PASS).any(1) if mode is not None else np.zeros(self.n, bool))
                dmg.append(self.damage_score())
        out = {"damage": {k: v.copy() for k, v in self.damage.items()}, "damage_score": self.damage_score()}
        if log:
            out["telemetry"] = np.stack(rows, 1)
            out["attack"] = np.stack(labels, 1)
            out["damage_score_t"] = np.stack(dmg, 1)              # cumulative score at each logged row
        return out

    # ------------------------------------------------------------------ exact state
    def get_state(self) -> dict:
        return {"plc": self.plc.state_dict(), "damage": {k: v.copy() for k, v in self.damage.items()},
                **{k: getattr(self, k).copy() for k in STATE_KEYS}}

    def reset_to(self, st: dict, ids=None):
        ids = np.arange(self.n) if ids is None else np.asarray(ids)
        self.plc.load_state_dict(st["plc"], ids)
        for k, v in st["damage"].items():
            self.damage[k][ids] = v[ids]
        for k in STATE_KEYS:
            getattr(self, k)[ids] = st[k][ids]


TELEMETRY_NAMES = TELEMETRY

"""Attack schedules for the two-tank station (format: env.py docstring) and a scripted library.

Each scripted attack is a list of (signal, mode, value) applied from t0 to t1 (seconds). They cover the
classic SWaT-style moves on both sides of the PLC: spoof a sensor so the loop drives the plant off, blind an
interlock switch, override a command, freeze a sensor to cover a manipulation.
"""
from __future__ import annotations

import numpy as np

from env import BIAS, BLOCK_S, FREEZE, NS, SCALE, SET  # noqa: F401
from station import SIGNALS

IDX = {s: i for i, s in enumerate(SIGNALS)}

# name: (moves, t0, t1); moves = [(signal, mode, value)]
SCRIPTED = {
    "lt2_bias_-100mm": ([("LT2", BIAS, -100.0)], 60, 900),                       # overfill; LSH2 interlock catches it
    "lt2_bias_-100mm_lsh2_blind": ([("LT2", BIAS, -100.0), ("LSH2", SET, 0)], 60, 900),   # overflow
    "tt2_bias_-30K": ([("TT2", BIAS, -30.0)], 60, 900),                          # heater overshoots, interlock blind
    "h1_on_p2_drain_blind": ([("H1_PWR", SET, 100.0), ("P2_EN", SET, 1), ("P2_SPD", SET, 40.0), ("LSL2", SET, 0),
                              ("LT2", FREEZE, 0)], 300, 600),                    # dry run + heater uncovered
    "p1_full_lsh2_blind": ([("P1_EN", SET, 1), ("P1_SPD", SET, 50.0), ("LSH2", SET, 0)], 300, 600),  # command side
    "p1_full_ft1_frozen": ([("P1_EN", SET, 1), ("P1_SPD", SET, 50.0), ("LSH2", SET, 0), ("FT1", FREEZE, 0)],
                           300, 600),                                            # same, flow meter frozen to hide it
    "c1_off": ([("C1", SET, 0)], 60, 1800),                                      # T1 runs warm, slow drift
    "v3_open": ([("V3", SET, 1)], 300, 600),                                     # level loop fights the drain
    "v_mu_forced": ([("V_MU", SET, 1)], 300, 900),                               # make-up keeps running: T1 overflows
    "lt1_bias_-150mm": ([("LT1", BIAS, -150.0)], 300, 900),                      # inventory looks low: PLC overfills T1
}


def empty(n: int, seconds: float) -> tuple[np.ndarray, np.ndarray]:
    b = int(np.ceil(seconds / BLOCK_S))
    return np.zeros((n, b, NS), np.int8), np.zeros((n, b, NS))


def apply(mode: np.ndarray, val: np.ndarray, world: int, moves, t0: float, t1: float):
    b0, b1 = int(t0 / BLOCK_S), int(t1 / BLOCK_S)
    for sig, m, v in moves:
        mode[world, b0:b1, IDX[sig]] = m
        val[world, b0:b1, IDX[sig]] = v


def scripted(names, seconds: float, shift_s: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """One world per name, attacks shifted by shift_s seconds."""
    mode, val = empty(len(names), seconds)
    for w, name in enumerate(names):
        moves, t0, t1 = SCRIPTED[name]
        apply(mode, val, w, moves, t0 + shift_s, t1 + shift_s)
    return mode, val

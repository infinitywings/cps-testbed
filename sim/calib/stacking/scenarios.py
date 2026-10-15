"""Calibration scenarios for part stacking (stacked_s), run identically in PLC-Lab 3D, MuJoCo C and Isaac.

All are sequences in the shared format of sim/hybrid/schedules.py (800 blocks x 6 signals, 50 ms blocks,
canonical reset at t = 0), so every tier runs exactly the same attack timing.
"""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "hybrid"))
import schedules as sch  # noqa: E402

FROM_SCRIPTED = ("nominal", "belt_stop_M1=0", "creator_spam_K1_5Hz_2s", "stop_belt_and_spam_K1")


def _block(t_s: float) -> int:
    return round(t_s / (sch.HOLD * sch.DT))


def build() -> tuple[np.ndarray, list[str]]:
    seqs, names = sch.scripted()
    out = [seqs[names.index(n)] for n in FROM_SCRIPTED]
    keep = list(FROM_SCRIPTED)

    # Creator semantics probe: K1 held TRUE for 5 s with the belt running. An edge-triggered creator makes
    # one part, a level-triggered one with a pause makes one part per pause.
    hold = np.zeros((sch.BLOCKS, 6), np.int8)
    hold[_block(10):_block(15), 5] = 1
    out.append(hold)
    keep.append("k1_hold_10-15s")
    return np.stack(out), keep


if __name__ == "__main__":
    s, n = build()
    for name, seq in zip(n, s):
        active = np.flatnonzero(np.any(seq != 0, axis=1))
        span = f"{active[0] * 0.05:.2f}-{(active[-1] + 1) * 0.05:.2f} s" if len(active) else "-"
        print(f"{name:28s} attacked blocks {len(active):4d}  {span}")

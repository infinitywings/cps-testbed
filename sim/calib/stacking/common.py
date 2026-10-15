"""Shared setup for the stacking calibration runs of the simulated tiers.

Every scenario runs as an ensemble of SHIFTS variants whose attack starts 0..SHIFTS-1 scans later
(0-70 ms, the order of PLC-Lab's own timing jitter), so each tier yields a distribution, like PLC-Lab's
repeated runs. Poses are sampled every SAMPLE_SCANS scans for the front-view metric (silhouette.py).
"""
from __future__ import annotations

import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hybrid"))
import scenarios  # noqa: E402
import schedules as sch  # noqa: E402

SHIFTS = 8
SAMPLE_SCANS = 20                   # 0.2 s, close to the 5 fps PLC-Lab captures
CONFIGS = {                         # name: (creator mode, part pool size)
    "tier_default": ("edge", 8),
    "plclab_creator": ("level_pause", 32),
}
RESULTS = os.path.join(HERE, "results")


def ensemble() -> tuple[np.ndarray, list[str], np.ndarray]:
    """Per-scan actions (scans, S*SHIFTS, 6), scenario name per world, shift per world."""
    seqs, names = scenarios.build()
    per_scan = np.repeat(seqs.astype(np.float32), sch.HOLD, axis=1)[:, :sch.EPISODE_SCANS]   # (S, scans, 6)
    worlds, wn, ws = [], [], []
    for s, name in enumerate(names):
        for k in range(SHIFTS):
            a = np.zeros_like(per_scan[s])
            a[k:] = per_scan[s, :sch.EPISODE_SCANS - k]
            worlds.append(a)
            wn.append(name)
            ws.append(k)
    return np.ascontiguousarray(np.stack(worlds, 1)), wn, np.array(ws)

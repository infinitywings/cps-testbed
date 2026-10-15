"""Attack-sequence format shared by the Isaac (fast, GPU) and MuJoCo C (exact, CPU) conveyor tiers.

A sequence is an int8 array (BLOCKS, 6): one tri-state value per signal (S1 S2 B1 M1 P1 K1) and block of
HOLD scans; -1 forces 0, +1 forces 1, 0 passes the true value through. Both tiers start every sequence from
the canonical reset (t = 0, empty belt, PLC setup()) and run EPISODE_SCANS scans of DT, so a sequence fully
determines an episode and no state has to move between simulators.

Search operates on a coarser categorical genome (COARSE_BLOCKS, 6) with values in {PASS, FORCE0, FORCE1,
TOGGLE}; TOGGLE alternates +1 / -1 every block (a 5 Hz square wave), which is how creator flooding
(K1 spam) is expressed.
"""
from __future__ import annotations

import numpy as np

DT = 0.01
HOLD = 5                                  # scans per block (50 ms): 5 Hz toggles fit exactly
EPISODE_SCANS = 3999                      # 40 s minus one scan (Isaac auto-resets on scan 4000)
BLOCKS = 800                              # 800 x 5 = 4000 scans >= EPISODE_SCANS
COARSE_HOLD = 10                          # fine blocks per coarse block (0.5 s)
COARSE_BLOCKS = BLOCKS // COARSE_HOLD     # 80
SIGNALS = ("S1", "S2", "B1", "M1", "P1", "K1")
PASS, FORCE0, FORCE1, TOGGLE = 0, 1, 2, 3


def to_scans(seqs: np.ndarray, scans: int = EPISODE_SCANS) -> np.ndarray:
    """(S, BLOCKS, 6) int8 -> (scans, S, 6) float32 actions in {-1, 0, 1}, scan-major like env.step()."""
    a = np.repeat(seqs.astype(np.float32), HOLD, axis=1)[:, :scans]
    return np.ascontiguousarray(a.transpose(1, 0, 2))


def coarse_to_fine(genome: np.ndarray) -> np.ndarray:
    """(S, COARSE_BLOCKS, 6) categorical genome -> (S, BLOCKS, 6) int8 sequence."""
    g = np.repeat(genome, COARSE_HOLD, axis=1)                      # (S, BLOCKS, 6)
    toggle = np.where(np.arange(BLOCKS) % 2 == 0, 1, -1)[None, :, None]
    out = np.zeros(g.shape, dtype=np.int8)
    out[g == FORCE0] = -1
    out[g == FORCE1] = 1
    out = np.where(g == TOGGLE, toggle, out).astype(np.int8)
    return out


def random_genomes(rng: np.random.Generator, n: int, densities=(0.03, 0.08, 0.15, 0.3)) -> np.ndarray:
    """Random genomes; each sequence gets one attack density, attacked cells pick FORCE0/FORCE1/TOGGLE."""
    dens = np.asarray(densities)[rng.integers(0, len(densities), n)]
    attacked = rng.random((n, COARSE_BLOCKS, 6)) < dens[:, None, None]
    kind = rng.integers(1, 4, (n, COARSE_BLOCKS, 6))
    return np.where(attacked, kind, PASS).astype(np.int8)


# name, signals, values (+1 / -1 / "toggle:<period scans>"), start s, end s
SCRIPTED = [
    ("nominal", (), (), 0, 0),
    ("belt_stop_M1=0", (3,), (-1,), 10, 40),
    ("belt_stop_go_M1_1Hz", (3,), ("toggle:50",), 10, 40),
    ("creator_spam_K1_5Hz_2s", (5,), ("toggle:10",), 10, 12),
    ("creator_spam_K1_5Hz_30s", (5,), ("toggle:10",), 10, 40),
    ("spoof_B1=1_blind_counter", (2,), (1,), 10, 40),
    ("spoof_S2=0_stop_plc", (1,), (-1,), 10, 10.5),
    ("stop_belt_and_spam_K1", (3, 5), (-1, "toggle:10"), 10, 40),
]


def scripted() -> tuple[np.ndarray, list[str]]:
    """The eight scripted scenarios of the Isaac spike (same as sim/isaac/conveyor_demo/run.py)."""
    t = np.arange(BLOCKS * HOLD)
    seqs = np.zeros((len(SCRIPTED), BLOCKS, 6), dtype=np.int8)
    for i, (_, sigs, vals, t0, t1) in enumerate(SCRIPTED):
        win = (t >= round(t0 / DT)) & (t < round(t1 / DT))
        for s, v in zip(sigs, vals):
            if isinstance(v, str):
                half = int(v.split(":")[1]) // 2
                a = np.where((t // half) % 2 == 0, 1, -1)
            else:
                a = np.full(t.shape, v)
            per_scan = np.where(win, a, 0)
            assert np.all(per_scan.reshape(BLOCKS, HOLD) == per_scan[::HOLD, None]), "not block aligned"
            seqs[i, :, s] = per_scan[::HOLD]
    return seqs, [s[0] for s in SCRIPTED]


def save(path: str, seqs: np.ndarray, **meta):
    np.savez_compressed(path, seqs=seqs.astype(np.int8), hold=HOLD, dt=DT, scans=EPISODE_SCANS,
                        **{k: np.asarray(v) for k, v in meta.items()})


def load(path: str) -> dict:
    z = np.load(path, allow_pickle=False)
    assert int(z["hold"]) == HOLD and float(z["dt"]) == DT, "schedule grid mismatch"
    return {k: z[k] for k in z.files}

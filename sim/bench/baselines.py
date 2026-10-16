"""Baseline detectors for the two-tank benchmark, same interface as GDN through gdn_batch-style scorers.

Literature: SIMPLE (Wolsing et al., ESORICS 2022): MinMax, Gradient, Steadytime, Histogram, combined they match
complex detectors on SWaT. Random-score and distance-from-mean baselines (Kim et al. AAAI 2022; Wagner et al.
TMLR 2023). Our versions run on the same 10 s median telemetry as GDN and give a per-row score in units of
"excess over what clean training ever showed"; thresholds come from calibrate.py-style budgets, never from
attacks. Scores are causal (row t uses rows <= t).

    det = fit("simple", train)            # train (W, T, F) 10 s rows of clean episodes
    s   = score(det, X)                    # X (P, T, F) -> (P, T)
    BaselineScorer(): drop-in for episodes.outcome(..., scorer=...)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

HIST_WIN = 30                 # rows (5 min at 10 s) for the change-count window


@dataclass
class Baseline:
    kind: str
    lo: np.ndarray = None
    hi: np.ndarray = None
    span: np.ndarray = None
    dlo: np.ndarray = None
    dhi: np.ndarray = None
    dspan: np.ndarray = None
    steady_max: np.ndarray = None
    chg_lo: np.ndarray = None
    chg_hi: np.ndarray = None
    mean: np.ndarray = None
    std: np.ndarray = None
    seed: int = 0
    threshold: float = float("nan")


def _steady_runs(X: np.ndarray) -> np.ndarray:
    """(P, T, F) -> current constant-run length (rows) at every t."""
    same = np.concatenate((np.zeros_like(X[:, :1], bool), X[:, 1:] == X[:, :-1]), 1)
    run = np.zeros(X.shape)
    for t in range(1, X.shape[1]):
        run[:, t] = np.where(same[:, t], run[:, t - 1] + 1, 0)
    return run


def _change_counts(X: np.ndarray, w: int = HIST_WIN) -> np.ndarray:
    ch = np.concatenate((np.zeros_like(X[:, :1]), (X[:, 1:] != X[:, :-1]).astype(float)), 1)
    c = np.cumsum(np.pad(ch, ((0, 0), (w, 0), (0, 0))), 1)
    out = c[:, w:] - c[:, :-w]
    out[:, :w] = np.nan                                       # window not full yet
    return out


def fit_minmax(train: np.ndarray) -> Baseline:
    """Fit just MinMax for adapters with short clean integration episodes."""
    b = Baseline("minmax")
    b.lo, b.hi = train.min((0, 1)), train.max((0, 1))
    b.span = np.maximum(b.hi - b.lo, 1e-6)
    return b


def fit(kind: str, train: np.ndarray, seed: int = 0) -> Baseline:
    b = Baseline(kind, seed=seed)
    b.lo, b.hi = train.min((0, 1)), train.max((0, 1))
    b.span = np.maximum(b.hi - b.lo, 1e-6)
    d = np.diff(train, axis=1)
    b.dlo, b.dhi = d.min((0, 1)), d.max((0, 1))
    b.dspan = np.maximum(b.dhi - b.dlo, 1e-6)
    b.steady_max = np.maximum(_steady_runs(train).max((0, 1)), 1.0)
    cc = _change_counts(train)
    b.chg_lo, b.chg_hi = np.nanmin(cc, (0, 1)), np.nanmax(cc, (0, 1))
    b.mean, b.std = train.mean((0, 1)), np.maximum(train.std((0, 1)), 1e-6)
    return b


def components(b: Baseline, X: np.ndarray) -> dict:
    out = {}
    out["minmax"] = np.maximum(np.maximum(X - b.hi, b.lo - X), 0) / b.span
    d = np.concatenate((np.zeros_like(X[:, :1]), np.diff(X, axis=1)), 1)
    out["gradient"] = np.maximum(np.maximum(d - b.dhi, b.dlo - d), 0) / b.dspan
    out["steadytime"] = np.maximum(_steady_runs(X) / b.steady_max - 1.0, 0)
    cc = _change_counts(X)
    rng = np.maximum(b.chg_hi - b.chg_lo, 1.0)
    out["histogram"] = np.nan_to_num(np.maximum(np.maximum(cc - b.chg_hi, b.chg_lo - cc), 0) / rng)
    return out


def score(b: Baseline, X: np.ndarray) -> np.ndarray:
    if b.kind == "minmax":
        return (np.maximum(np.maximum(X - b.hi, b.lo - X), 0) / b.span).max(2)
    if b.kind == "random":
        rng = np.random.default_rng(b.seed)
        return rng.random(X.shape[:2])
    if b.kind == "meandist":
        return (np.abs(X - b.mean) / b.std).max(2)
    comps = components(b, X)
    if b.kind == "simple":
        return np.max(np.stack([c.max(2) for c in comps.values()]), 0)
    return comps[b.kind].max(2)                                # one SIMPLE component


class BaselineScorer:
    """Scorer object for episodes.outcome(): downsample like GDN, score with a Baseline."""

    def __init__(self, downsample_fn):
        self.downsample = downsample_fn

    @staticmethod
    def score_episodes(det: Baseline, X: np.ndarray) -> np.ndarray:
        return score(det, X)

"""Batched, causal GDN scoring of many episodes at once (for attacker-in-the-loop search).

Run with the GDN venv (C:\\cps-envs\\gdn); it imports the vendored adapter (sim/detectors/gdn) and needs only
numpy + torch. Math is identical to adapter.score_per_feature(det, df, normalize='val') per episode:
min-max scaling with the train scaler, one-step forecasts from slide_win windows, robust error
(|pred - truth| - val median) / (val IQR + 1e-2), mean over the current and 3 previous steps, max over
features. Each episode is scored on its own (no window crosses an episode boundary).

    det = load("C:/cps-envs/runs/gdn/twotank_v3_ds10_s0/model.pt")
    s   = score_episodes(det, X)             # X (P, T, F) 10 s median telemetry in raw units -> (P, T), NaN head
    t   = first_alarm(s, threshold)          # (P,) row index of the first alarm, or -1
"""
from __future__ import annotations

import os
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
GDN_DIR = os.path.normpath(os.path.join(HERE, "..", "detectors", "gdn"))
if GDN_DIR not in sys.path:
    sys.path.insert(0, GDN_DIR)
import adapter as gdn  # noqa: E402

SMOOTH = 3                      # upstream evaluate.get_err_scores: current + 3 previous steps


def load(path: str, device: str = "cpu"):
    return gdn.load(path, device=device)


def downsample(tel: np.ndarray, every: int = 10) -> np.ndarray:
    """(P, T1, F) 1 Hz -> (P, T1 // every, F) window medians, like sim/twotank/downsample.py."""
    p, t, f = tel.shape
    n = t // every
    return np.median(tel[:, : n * every].reshape(p, n, every, f), axis=2)


@torch.no_grad()
def score_episodes(det, X: np.ndarray, batch: int = 8192, per_feature: bool = False):
    """X (P, T, F) raw units in det.feature_list order -> scores (P, T); rows < slide_win + SMOOTH are NaN
    (no forecast yet / smoothing not full; upstream sets the latter to 0, here they cannot alarm either)."""
    gdn._env.set_device(str(det.device))
    lo = np.asarray(det.scaler["min"]) if det.scaler else 0.0
    sc = np.asarray(det.scaler["scale"]) if det.scaler else 1.0
    Xs = ((X - lo) / sc).astype(np.float32)
    P, T, F = Xs.shape
    w = det.slide_win
    idx = np.arange(w, T)
    win = np.lib.stride_tricks.sliding_window_view(Xs, w, axis=1)[:, : T - w]    # (P, T-w, F, w)
    x = torch.from_numpy(np.ascontiguousarray(win.reshape(-1, F, w)))
    y = Xs[:, w:, :]
    det.net.eval()
    ei = det.edge_index.unsqueeze(0).float()
    preds = []
    for i in range(0, len(x), batch):
        xb = x[i:i + batch].to(det.device)
        preds.append(det.net(xb, ei.expand(len(xb), *ei.shape[1:]).to(det.device)).float().cpu().numpy())
    pred = np.concatenate(preds).reshape(P, T - w, F)
    med, iqr = gdn._val_stats(det)
    err = (np.abs(pred.astype(np.float64) - y.astype(np.float64)) - med) / (np.abs(iqr) + 1e-2)
    c = np.cumsum(np.pad(err, ((0, 0), (SMOOTH + 1, 0), (0, 0))), axis=1)
    sm = (c[:, SMOOTH + 1:] - c[:, :-SMOOTH - 1]) / (SMOOTH + 1)                 # mean of err[t-3..t]
    sm[:, :SMOOTH] = np.nan
    feat = np.full((P, T, F), np.nan)
    feat[:, w:] = sm
    s = np.nanmax(np.where(np.isnan(feat), -np.inf, feat), axis=2)
    s[np.all(np.isnan(feat), axis=2)] = np.nan
    return (s, feat) if per_feature else s


def first_alarm(scores: np.ndarray, threshold: float) -> np.ndarray:
    """(P, T) -> (P,) first row with score > threshold, -1 if none."""
    a = np.nan_to_num(scores, nan=-np.inf) > threshold
    has = a.any(1)
    return np.where(has, a.argmax(1), -1)


def alarm_runs(scores: np.ndarray, threshold: float) -> int:
    a = np.nan_to_num(scores, nan=-np.inf) > threshold
    starts = a & ~np.concatenate((np.zeros((a.shape[0], 1), bool), a[:, :-1]), 1)
    return int(starts.sum())


def threshold_for_budget(clean_scores: np.ndarray, hours: float, runs_per_hour: float) -> float:
    """Smallest threshold whose alarm runs on clean episodes stay within runs_per_hour (budget)."""
    cand = np.unique(np.nan_to_num(clean_scores[~np.isnan(clean_scores)]))[::-1]
    allowed = runs_per_hour * hours
    lo, hi = 0, len(cand) - 1
    best = float(cand[0]) + 1e-9
    while lo <= hi:                                  # runs grow as the threshold drops (not strictly, close enough)
        mid = (lo + hi) // 2
        if alarm_runs(clean_scores, float(cand[mid])) <= allowed:
            best, lo = float(cand[mid]), mid + 1
        else:
            hi = mid - 1
    return best

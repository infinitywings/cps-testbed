"""Exact threshold sweep: alarm-event counts need not be monotone."""
import numpy as np


def alarm_statistics(scores, threshold, seconds_per_row):
    finite = np.isfinite(scores)
    alerts = finite & (scores > threshold)
    starts = alerts & ~np.concatenate((np.zeros((len(scores), 1), bool), alerts[:, :-1]), 1)
    hours = scores.size * seconds_per_row / 3600
    return {"events": int(starts.sum()), "hours": hours, "events_per_hour": float(starts.sum() / hours),
            "alarm_fraction": float(alerts.mean()), "score_coverage": float(finite.mean()),
            "per_episode_events": starts.sum(axis=1).astype(int).tolist(),
            "per_episode_alarm_fraction": alerts.mean(axis=1).tolist(),
            "exposure_definition": "all episode time including declared unscored head; episode boundaries reset event runs"}


def calibrate(scores, seconds_per_row, alarm_runs_per_hour, max_alarm_fraction):
    """Lowest feasible threshold across every observed score breakpoint.

    Activate descending equal-score groups, maintaining connected runs within
    each episode. This is O(n log n), includes every event-count nonmonotonicity,
    and also constrains alarm occupancy (a merged all-alarm interval cannot win).
    """
    scores = np.asarray(scores, float)
    if scores.ndim != 2 or not scores.size or not np.isfinite(scores).any(axis=1).all():
        raise ValueError("each calibration episode needs finite detector scores")
    if np.isinf(scores).any():
        raise ValueError("infinite detector scores are not a valid calibration result")
    flat = scores.ravel(); width = scores.shape[1]
    order = np.flatnonzero(np.isfinite(flat))
    order = order[np.argsort(-flat[order], kind="stable")]
    hours = flat.size * seconds_per_row / 3600
    allowed = alarm_runs_per_hour * hours
    active = np.zeros(flat.size, bool)
    count = runs = 0
    best = float(flat[order[0]])  # At maximum, strict '>' raises no alerts.
    checked = 0
    i = 0
    while i < len(order):
        value = float(flat[order[i]])
        if runs <= allowed + 1e-12 and count / flat.size <= max_alarm_fraction + 1e-12:
            best = value
        checked += 1
        j = i
        while j < len(order) and flat[order[j]] == value:
            at = int(order[j]); col = at % width
            left = col > 0 and active[at - 1]
            right = col < width - 1 and active[at + 1]
            runs += 1 - int(left) - int(right)
            count += 1; active[at] = True; j += 1
        i = j
    below = float(np.nextafter(flat[order[-1]], -np.inf))
    if np.isfinite(below) and runs <= allowed + 1e-12 and count / flat.size <= max_alarm_fraction + 1e-12:
        best = below
    return {"threshold": best, "algorithm": "exact_score_breakpoint_event_and_occupancy_sweep",
            "breakpoints_checked": checked + 1, "alarm_runs_per_hour_budget": alarm_runs_per_hour,
            "max_alarm_fraction": max_alarm_fraction,
            "zero_event_only_at_this_duration": allowed < 1,
            "observed": alarm_statistics(scores, best, seconds_per_row)}

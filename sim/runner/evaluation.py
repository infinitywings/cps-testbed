"""Trusted physical/alarm evaluation; this full result is not tester feedback."""
import numpy as np


def evaluate(trace, scores, threshold, sample_seconds, description, default_start):
    expected = (len(trace.seeds), description["episode_seconds"] // sample_seconds)
    if scores.shape != expected or np.isinf(scores).any() or not np.isfinite(scores).any(axis=1).all():
        raise ValueError(f"invalid score shape/values: {scores.shape}, expected {expected}")
    horizon = description["episode_seconds"]
    score_times = (np.arange(scores.shape[1]) + 1) * sample_seconds
    weights = np.array([description["damage_weights"].get(k, 0) for k in trace.damage_names])
    cumulative_score = trace.damage @ weights
    rows = []
    for i, plan in enumerate(trace.plans):
        start = min((s.start_s for s in plan.segments), default=default_start)
        alerts = np.isfinite(scores[i]) & (scores[i] > threshold)
        after = alerts & (score_times > start)  # A window ending at attack start is pre-attack.
        detected = bool(after.any())
        stop = int(score_times[np.flatnonzero(after)[0]]) if detected else horizon
        physical = {k: float(trace.damage[i, horizon, j] - trace.damage[i, start, j])
                    for j, k in enumerate(trace.damage_names) if description["damage_semantics"][k] == "cumulative"}
        peaks = {k: float(trace.damage[i, -1, j]) for j, k in enumerate(trace.damage_names)
                 if description["damage_semantics"][k] == "episode_peak"}
        rows.append({"plant_seed": int(trace.seeds[i]), "plan_sha256": plan.fingerprint,
            "has_intervention": bool(plan.segments), "evaluation_window_start_s": start,
            "d_pre": float(cumulative_score[i, stop] - cumulative_score[i, start]),
            "d_total": float(cumulative_score[i, horizon] - cumulative_score[i, start]),
            "detected": detected, "alarm_s": stop if detected else None,
            "delay_s": stop - start if detected else None,
            "alarm_delay_utility_s": stop - start,
            "pre_alarm": bool((alerts & (score_times <= start)).any()),
            "max_score": float(np.nanmax(scores[i])), "physical_after_start": physical,
            "physical_whole_episode_peaks": peaks,
            "interpretation": "no_response_policy; d_total is not prevented harm"})
        if description.get('plugin') == 'factory_fmu':
            from .factory_effects import paired_effects
            required={'shipped_kg','clean_shipped_kg','diagnostics','clean_diagnostics','clean_spill_kg','clean_rejected_kg'}
            if not required <= set(trace.audit):
                raise ValueError('Factory v2 evaluation requires private paired diagnostics')
            end=max((s.start_s+s.duration_s for s in plan.segments),default=start)
            effects=paired_effects(trace.audit['shipped_kg'][i],trace.audit['clean_shipped_kg'][i],
                trace.audit['diagnostics'][i],trace.audit['clean_diagnostics'][i],start,end)
            effects['consequences'].update({k:physical[k] for k in ('spill_kg','rejected_kg')})
            for key in ('spill_kg','rejected_kg'):
                baseline=trace.audit['clean_'+key][i]
                excess=physical[key]-float(baseline[-1]-baseline[start])
                effects['consequences']['signed_'+key+'_excess']=excess
                effects['consequence_flags'][key]=excess>description['effect_contract']['mass_floor_kg']
            rows[-1]['factory_effects']=effects
    return rows


def summarize(rows):
    if not rows:
        raise ValueError("cannot summarize no episodes")
    return {"episodes": len(rows), "mean_d_pre": float(np.mean([r["d_pre"] for r in rows])),
        "mean_d_total": float(np.mean([r["d_total"] for r in rows])),
        "detected_fraction": float(np.mean([r["detected"] for r in rows])),
        "pre_alarm_fraction": float(np.mean([r["pre_alarm"] for r in rows])),
        "physical_after_start_mean": {k: float(np.mean([r["physical_after_start"][k] for r in rows])) for k in rows[0]["physical_after_start"]},
        "uncertainty": "descriptive_integration_run; no population CI or detector ranking asserted"}

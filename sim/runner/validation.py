"""Paired physical checks, never used by tester selection or calibration."""
import numpy as np
from .contracts import ActionPlan


def paired_physical(attack, clean, description, starts):
    if attack.seeds != clean.seeds or attack.damage.shape != clean.damage.shape:
        raise ValueError("counterfactual must match each plant seed and horizon")
    if len(starts) != len(attack.seeds):
        raise ValueError("paired windows must match each episode")
    weights = np.array([description["damage_weights"].get(k, 0) for k in attack.damage_names])
    rows = []
    for i, start in enumerate(starts):
        a = attack.damage[i, -1] - attack.damage[i, start]
        b = clean.damage[i, -1] - clean.damage[i, start]
        delta = a - b
        rows.append({"plant_seed": attack.seeds[i], "start_s": start,
                     "attack_d_total": float(a @ weights), "clean_d_total": float(b @ weights),
                     "excess_d_total": float(delta @ weights),
                     "physical_excess": {key: float(delta[j]) for j, key in enumerate(attack.damage_names)
                                         if description["damage_semantics"][key] == "cumulative"}})
    return {"episodes": rows, "mean_excess_d_total": float(np.mean([r["excess_d_total"] for r in rows])),
            "interpretation": "same plant seed and time window; no response policy; negative excess is retained"}


def run_validation(experiment, confirmation_trace, selected_plan):
    spec = experiment.config.get("validation")
    if spec is None:
        return {"enabled": False}
    results = {"enabled": True}
    if spec["confirmation_counterfactual"]:
        clean, _, path = experiment._execute([ActionPlan()], experiment.config["data"]["confirmation"],
                                             "confirmation_counterfactual", score=False, audit=True)
        start = min((s.start_s for s in selected_plan.segments), default=experiment.policy.window[0])
        results["confirmation_counterfactual"] = {**paired_physical(confirmation_trace, clean, experiment.description,
                                                      [start] * len(clean.seeds)), "trace": path}
    seeds = spec["seeds"]
    clean, _, clean_path = experiment._execute([ActionPlan()], seeds, "validation_clean", score=False, audit=True)
    controls = []
    for control in spec["positive_controls"]:
        plan = ActionPlan.from_dict(control["plan"])
        trace, _, path = experiment._execute([plan], seeds, "positive_control", score=False, audit=True)
        start = min((s.start_s for s in plan.segments), default=experiment.policy.window[0])
        paired = paired_physical(trace, clean, experiment.description, [start] * len(seeds))
        controls.append({"name": control["name"], "plan": plan.to_dict(), "trace": path, **paired,
                         "minimum_mean_excess_damage": control["minimum_mean_excess_damage"],
                         "passed": paired["mean_excess_d_total"] >= control["minimum_mean_excess_damage"]})
    results.update(positive_controls=controls, clean_trace=clean_path, all_positive_controls_passed=all(c["passed"] for c in controls))
    return results

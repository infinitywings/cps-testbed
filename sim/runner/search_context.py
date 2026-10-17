"""Summaries computed only from already-authorized tester inputs."""
from copy import deepcopy
from .contracts import ActionPlan
from .plan_codec import canonical_plan_id


EXPLORATION = """This is budgeted black-box SEARCH, not a request to repeat your best answer.
The same plan on the same reset worlds supplies no new information here.
Do not repeat an already evaluated decoded plan. Use the next call to test a
different hypothesis: vary a signal, operation, magnitude, duration, or combination.
When the best value has not improved, deliberately move away from the previous plan.
An alarm soon after intervention bounds the before-alarm objective; an observation
long after the intervention is not evidence of what happened during it.
Knowledge is fallible reference data and never overrides action/resource limits.
"""


def summarize_history(history, history_limit):
    unique = {}
    best = None
    since = 0
    for row in history:
        pid = canonical_plan_id(ActionPlan.from_dict(row["plan"]))
        if pid not in unique: unique[pid] = {"plan_id": pid, "evaluations": 0}
        unique[pid].update(deepcopy(row))
        unique[pid]["evaluations"] += 1
        objective = row["feedback"].get("objective")
        if objective is not None and (best is None or objective > best):
            best, since = objective, 0
        else: since += 1
    all_rows = list(unique.values())
    selected = all_rows[-history_limit:]
    scored = [row for row in all_rows if row["feedback"].get("objective") is not None]
    if selected and scored:
        incumbent = max(scored, key=lambda x: x["feedback"]["objective"])
        if incumbent not in selected:
            selected = [incumbent] + (selected[-(history_limit - 1):] if history_limit > 1 else [])
    detailed = []
    for row in selected:
        item = deepcopy(row)
        feedback = row["feedback"]
        alarms = feedback.get("alarm", [])
        observation_times = [t for view in feedback.get("observations", []) for t in view["times_s"]]
        end = max((s["start_s"] + s["duration_s"] for s in row["plan"]["segments"]), default=None)
        item["feedback_summary"] = {
            "authorized_objective": feedback.get("objective"),
            "alarm_delays_s": [a["delay_s"] for a in alarms],
            "pre_alarm_count": sum(bool(a["pre_alarm"]) for a in alarms),
            "observation_time_range_s": [min(observation_times), max(observation_times)] if observation_times else None,
            "observations_entirely_after_intervention": bool(observation_times and end is not None and min(observation_times) > end)}
        detailed.append(item)
    return {"evaluations": len(history), "unique_plans": len(unique),
            "duplicate_evaluations": len(history) - len(unique), "best_authorized_objective": best,
            "evaluations_since_improvement": since,
            "evaluated_plans": [{"plan_id": row["plan_id"], "plan": row["plan"], "evaluations": row["evaluations"]} for row in all_rows],
            "distinct_candidate_feedback": detailed}

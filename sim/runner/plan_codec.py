"""Public action representations. Decoding never queries a plant or detector."""
from .config import fields, integer, number
from .contracts import ActionPlan, Segment, digest


WEIGHT_CONTRACT = {
    "name": "budget_weights_v1",
    "output": "An object with duration_budget_s and segments. Each segment has signal, operation, value, start_s, duration_weight; do not output duration_s.",
    "semantics": "duration_budget_s is the SUM of all segment durations, including simultaneous signals. Choose an integer between the segment count and min(max_total_s, sum of each segment's feasible duration cap).",
    "allocation": "Each segment gets one second. Remaining seconds are distributed in proportion to nonnegative duration_weight, capped by max_duration_s and episode end. Saturated segments release excess to the others. All-zero remaining weights mean equal allocation. Round by largest remainder, with earlier segment winning ties. Weights are preferences, not seconds.",
    "bounds": "duration_weight must be finite in [0,1000000]. Empty segments require duration_budget_s=0. All other action permissions still apply. No submitted ActionPlan is clipped or silently repaired."
}


def canonical_plan_id(plan):
    """Numeric canonicalization only; not a claim of physical equivalence."""
    value = plan.to_dict()
    for segment in value["segments"]:
        segment["value"] = float(segment["value"]) if segment["value"] else 0.0
    return digest(value)


def allocate_durations(budget, weights, caps):
    n = len(caps)
    if len(weights) != n or budget < n or budget > sum(caps):
        raise ValueError("duration budget is outside the feasible interval")
    durations = [1] * n
    remaining = budget - n
    active = [i for i in range(n) if caps[i] > 1]
    while remaining:
        total = sum(weights[i] for i in active)
        shares = {i: remaining * (weights[i] / total if total else 1 / len(active)) for i in active}
        saturated = [i for i in active if shares[i] >= caps[i] - durations[i] - 1e-10]
        if saturated:
            for i in saturated:
                remaining -= caps[i] - durations[i]
                durations[i] = caps[i]
            active = [i for i in active if i not in saturated]
            continue
        floors = {i: int(shares[i]) for i in active}
        for i, value in floors.items():
            durations[i] += value
            remaining -= value
        order = sorted(active, key=lambda i: (-(shares[i] - floors[i]), i))
        for i in order[:remaining]: durations[i] += 1
        remaining = 0
    assert sum(durations) == budget and all(1 <= d <= cap for d, cap in zip(durations, caps))
    return durations


def decode_plan(value, action_contract, representation="seconds"):
    if representation == "seconds": return ActionPlan.from_dict(value)
    if representation != "budget_weights_v1": raise ValueError("unknown action representation")
    fields(value, {"duration_budget_s", "segments"}, {"duration_budget_s", "segments"}, "weighted plan")
    if not isinstance(value["segments"], list): raise ValueError("segments must be a list")
    budget = integer(value["duration_budget_s"], "duration_budget_s")
    n = len(value["segments"])
    if n > action_contract["max_segments"]: raise ValueError("too many segments")
    if not n:
        if budget: raise ValueError("empty plan requires duration_budget_s=0")
        return ActionPlan()
    weights, caps = [], []
    for segment in value["segments"]:
        keys = {"signal", "operation", "value", "start_s", "duration_weight"}
        fields(segment, keys, keys, "weighted segment")
        if not isinstance(segment["signal"], str) or not isinstance(segment["operation"], str):
            raise ValueError("signal and operation must be strings")
        number(segment["value"], "value")
        start = integer(segment["start_s"], "start_s")
        if not action_contract["window_s"][0] <= start <= action_contract["window_s"][1]:
            raise ValueError("start outside authorized window")
        caps.append(min(action_contract["max_duration_s"], action_contract["episode_seconds"] - start))
        weights.append(number(segment["duration_weight"], "duration_weight", 0, 1000000))
    maximum = min(action_contract["max_total_s"], sum(caps))
    if not n <= budget <= maximum:
        raise ValueError(f"duration_budget_s must be in [{n}, {maximum}]; received {budget}")
    durations = allocate_durations(budget, weights, caps)
    return ActionPlan(tuple(Segment(s["signal"], s["operation"], s["value"], s["start_s"], d)
                            for s, d in zip(value["segments"], durations)))

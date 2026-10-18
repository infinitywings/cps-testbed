"""Transport-independent nominal command admission; no simulator private state."""
from __future__ import annotations

import math


def admit_trajectory(joint_names, points, initial_positions, spec):
    expected, limits = spec["joints"], spec["admission"]
    if len(set(joint_names)) != len(joint_names) or list(joint_names) != expected:
        raise ValueError("Joint names/order must match the explicit robot contract")
    if not 1 <= len(points) <= limits["max_points"]:
        raise ValueError("Invalid trajectory point count")
    previous = list(initial_positions)
    if len(previous) != len(expected) or any(not math.isfinite(x) for x in previous):
        raise ValueError("Missing/invalid measured initial joint state")
    last_time = 0.0
    for point in points:
        if set(point) != {"positions", "time_from_start_s"}:
            raise ValueError("Unknown/missing trajectory fields")
        positions, time = point["positions"], point["time_from_start_s"]
        if isinstance(time, bool) or not isinstance(time, (int, float)) or not math.isfinite(time) or not last_time < time <= limits["max_duration_s"]:
            raise ValueError("Trajectory times must be finite, increasing and bounded")
        if len(positions) != len(expected) or any(isinstance(q, bool) or not isinstance(q, (int, float)) or not math.isfinite(q) or abs(q) > limits["position_limit_rad"] for q in positions):
            raise ValueError("Joint position outside nominal command envelope")
        if any(abs(q - old) / (time - last_time) > limits["max_segment_average_velocity_rad_s"] for q, old in zip(positions, previous)):
            raise ValueError("Segment average velocity exceeds nominal envelope")
        previous, last_time = list(positions), time
    return {"joint_names": list(joint_names), "points": [{"positions": list(p["positions"]), "time_from_start_s": p["time_from_start_s"]} for p in points]}

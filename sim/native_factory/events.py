"""Declared application-event interception boundary with independent audit truth.

The gateway can alter only named interface payloads. It never receives a handle
to physics actors, FMU states, custody ledgers, or the coordinator clock.
"""
from __future__ import annotations
import copy
import hashlib
import json
import math
from pathlib import Path

SURFACES = {
    "sensor.pick.A": ("photoeye_A", "PLC.MW5", "sensor"),
    "sensor.pick.B": ("photoeye_B", "PLC.MW6", "sensor"),
    "command.belt.A": ("PLC.MW67", "PhysX.InfeedA.surface_velocity", "actuator"),
    "command.belt.B": ("PLC.MW68", "PhysX.InfeedB.surface_velocity", "actuator"),
    "command.gripper.close": ("ROS2./cps_cell/gripper/set", "Isaac.SurfaceGripper", "actuator"),
}

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

class EventGateway:
    def __init__(self, profile, rules, trace: Path):
        self.profile, self.rules = copy.deepcopy(profile), copy.deepcopy(rules)
        if set(profile) != {"observations", "actions", "knowledge"}:
            raise ValueError("Explicit observations, actions and knowledge required")
        if set(profile["observations"])-SURFACES.keys():
            raise ValueError("Undeclared attacker observation")
        self.permissions = {a["surface"]: set(a["operations"]) for a in profile["actions"]}
        if len(self.permissions) != len(profile["actions"]):
            raise ValueError("Duplicate action surface")
        if set(self.permissions)-SURFACES.keys() or any(p-{"modify", "drop"} for p in self.permissions.values()):
            raise ValueError("Undeclared action/operation")
        seen = set()
        for rule in self.rules:
            if rule["id"] in seen:
                raise ValueError("Duplicate rule ID")
            seen.add(rule["id"])
            surface, operation = rule["surface"], rule["operation"]
            if operation not in self.permissions.get(surface, set()):
                raise PermissionError(f"Attack outside configured threat model: {surface}/{operation}")
            if operation == "modify" and type(rule.get("value")) is not bool:
                raise ValueError("Boolean interface modification required")
            if rule.get("trigger") == "first_true":
                if surface not in profile["observations"]:
                    raise PermissionError("Reactive rule cannot observe its trigger surface")
                if not math.isfinite(rule["duration_s"]) or rule["duration_s"] <= 0:
                    raise ValueError("Positive finite duration required")
            elif rule.get("trigger", "time") == "time":
                if not all(math.isfinite(rule[k]) for k in ("start_s", "end_s")) or not 0 <= rule["start_s"] < rule["end_s"]:
                    raise ValueError("Invalid attack window")
            else:
                raise ValueError("Unsupported trigger")
        self.started, self.last_delivered = {}, {}
        self.sequence = 0
        self.stream = trace.open("w", encoding="utf-8", buffering=1)
        self.counts = {"pass": 0, "modify": 0, "drop": 0}

    def deliver(self, surface, value, sim_time_s, *, context=None):
        if surface not in SURFACES or type(value) is not bool or not math.isfinite(sim_time_s):
            raise ValueError("Invalid interface event")
        active = []
        for rule in self.rules:
            if rule["surface"] != surface:
                continue
            if rule.get("trigger") == "first_true":
                if rule["id"] not in self.started and value:
                    self.started[rule["id"]] = sim_time_s
                start = self.started.get(rule["id"])
                inside = start is not None and start <= sim_time_s < start+rule["duration_s"]
            else:
                inside = rule["start_s"] <= sim_time_s < rule["end_s"]
            if inside:
                active.append(rule)
        if len(active) > 1:
            raise ValueError("Overlapping attack rules on one surface")
        delivered, operation = value, "pass"
        if active:
            rule = active[0]; operation = rule["operation"]
            delivered = rule["value"] if operation == "modify" else self.last_delivered.get(surface, False)
        self.sequence += 1
        source, destination, kind = SURFACES[surface]
        record = {"event_sequence": self.sequence, "sim_time_s": sim_time_s, "surface": surface,
                  "source": source, "destination": destination, "kind": kind, "operation": operation,
                  "rule_id": active[0]["id"] if active else None, "original": {"value": value},
                  "delivered": {"value": delivered}, "changed": value != delivered,
                  "context": context or {}, "boundary": "application I/O gateway; not a network exploit"}
        record["original_sha256"] = digest(record["original"])
        record["delivered_sha256"] = digest(record["delivered"])
        self.stream.write(json.dumps(record, allow_nan=False)+"\n")
        self.counts[operation] += 1
        self.last_delivered[surface] = delivered
        return delivered

    def close(self):
        self.stream.close()

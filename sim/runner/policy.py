"""Executable information/action policy for trusted in-process plugins."""
from copy import deepcopy
import numpy as np
from .config import fields, integer, number, boolean, names
from .contracts import ActionPlan, Segment, Feedback, KnowledgeBundle


class PolicyViolation(ValueError):
    pass


class SignalPolicy:
    def __init__(self, params, *, description, objective, **_):
        required = {"name", "write_channels", "operations", "window_s", "max_segments", "max_duration_s", "max_total_s",
                    "bias_fraction", "set_fraction", "observations", "feedback", "oracle_objective", "reveal_detector", "knowledge"}
        fields(params, required, required, "threat.params")
        if not isinstance(params["name"], str) or not params["name"]:
            raise ValueError("threat name must be a nonempty string")
        self.spec, self.description = deepcopy(params), deepcopy(description)
        self.objective = objective
        self.write_channels = names(params["write_channels"], "write_channels")
        self.operations = names(params["operations"], "operations")
        self.signals = description["signals"]
        if not self.write_channels or set(self.write_channels) - set(self.signals):
            raise ValueError("write_channels must name supported intervention signals")
        if not self.operations or set(self.operations) - {"set", "bias", "freeze", "scale", "drift", "dropout"}:
            raise ValueError("unsupported intervention operation")
        if any(not set(self.operations).intersection(self.signals[s].get('operations',self.operations)) for s in self.write_channels):
            raise ValueError('No supported operation for a writable channel')
        if "set" not in self.operations and any(self.signals[s]["type"] == "bool" for s in self.write_channels):
            raise ValueError("boolean write channels require the set operation; remove them for a continuous-only profile")
        window = params["window_s"]
        if not isinstance(window, list) or len(window) != 2:
            raise ValueError("window_s is [earliest_start, latest_start]")
        self.window = tuple(integer(x, "window_s") for x in window)
        self.horizon = description["episode_seconds"]
        if not description["warmup_seconds"] <= self.window[0] <= self.window[1] < self.horizon:
            raise ValueError("attack start window must follow warmup and lie inside episode")
        self.max_segments = integer(params["max_segments"], "max_segments", 1)
        self.max_duration = integer(params["max_duration_s"], "max_duration_s", 1)
        self.max_total = integer(params["max_total_s"], "max_total_s", self.max_segments)
        self.bias_fraction = number(params["bias_fraction"], "bias_fraction", 0, 1)
        self.set_fraction = number(params["set_fraction"], "set_fraction", 0, 1)
        self.feedback_fields = names(params["feedback"], "feedback")
        if set(self.feedback_fields) - {"objective", "alarm", "score", "observations"}:
            raise ValueError("unsupported feedback field")
        self.oracle_objective = boolean(params["oracle_objective"], "oracle_objective")
        self.reveal_detector = boolean(params["reveal_detector"], "reveal_detector")
        if "objective" in self.feedback_fields:
            if objective == "damage_before_alarm" and not self.oracle_objective:
                raise ValueError("damage_before_alarm feedback requires explicit oracle_objective permission")
            if objective == "alarm_delay" and "alarm" not in self.feedback_fields:
                raise ValueError("alarm_delay feedback requires alarm permission")
        fields(params["observations"], {"search", "deployment"}, {"search", "deployment"}, "observations")
        for phase, view in params["observations"].items():
            fields(view, {"channels", "history_samples"}, {"channels", "history_samples"}, phase + " view")
            if set(names(view["channels"], phase + " channels")) - set(description["telemetry"]):
                raise ValueError(f"unknown {phase} observation channel")
            integer(view["history_samples"], "history_samples")
        fields(params["knowledge"], {"sources", "kinds"}, {"sources", "kinds"}, "knowledge permission")
        names(params["knowledge"]["sources"], "knowledge sources")
        names(params["knowledge"]["kinds"], "knowledge kinds")

    def validate_action(self, plan):
        if not isinstance(plan, ActionPlan) or len(plan.segments) > self.max_segments:
            raise PolicyViolation("invalid plan or too many segments")
        total = 0
        for s in plan.segments:
            if not isinstance(s, Segment):
                raise PolicyViolation("plan segments must use the Segment contract")
            if s.signal not in self.write_channels:
                raise PolicyViolation(f"write forbidden: {s.signal}")
            if s.operation not in self.operations:
                raise PolicyViolation(f"operation forbidden: {s.operation}")
            try:
                integer(s.start_s, "start_s"); integer(s.duration_s, "duration_s", 1); number(s.value, "value")
            except ValueError as exc:
                raise PolicyViolation(str(exc)) from exc
            if not self.window[0] <= s.start_s <= self.window[1]:
                raise PolicyViolation("start outside authorized window")
            if s.duration_s > self.max_duration or s.start_s + s.duration_s > self.horizon:
                raise PolicyViolation("duration exceeds authorized interval")
            info = self.signals[s.signal]
            if s.operation not in info.get('operations', self.operations):
                raise PolicyViolation('operation unsupported on this physical interface')
            lo, hi = info["range"]
            if info["type"] == "bool":
                # Q1: a boolean channel also admits freeze (stuck at its value at onset, value 0 placeholder).
                if s.operation == "freeze":
                    pass
                elif s.operation != "set" or s.value not in (0, 1):
                    raise PolicyViolation("boolean intervention must be set to 0 or 1")
            elif s.operation == "set":
                mid, half = (lo + hi) / 2, (hi - lo) * self.set_fraction / 2
                if not mid - half - 1e-10 <= s.value <= mid + half + 1e-10:
                    raise PolicyViolation("set magnitude exceeds permission")
            elif s.operation in ("bias", "drift") and abs(s.value) > self.bias_fraction * (hi - lo) + 1e-10:
                raise PolicyViolation(f"{s.operation} magnitude exceeds permission")
            elif s.operation == "scale" and abs(s.value - 1) > self.bias_fraction + 1e-10:
                raise PolicyViolation("scale magnitude exceeds permission")
            if s.operation in ("freeze", "dropout") and s.value != 0:
                raise PolicyViolation(f"{s.operation} uses value=0 as a non-operative placeholder")
            total += s.duration_s
        if total > self.max_total:
            raise PolicyViolation("total segment duration exceeds permission")
        return plan  # Never repairs a submitted candidate silently.

    def project_observations(self, trace, phase):
        view = self.spec["observations"][phase]
        channels, history = view["channels"], view["history_samples"]
        if not channels or not history:
            return []
        columns = [self.description["telemetry"].index(c) for c in channels]
        return [{"times_s": trace.times_s[-history:].tolist(), "channels": list(channels),
                 "values": world[-history:][:, columns].tolist()} for world in trace.telemetry]

    def filter_knowledge(self, bundle):
        permission = self.spec["knowledge"]
        visible, excluded = [], []
        for item in bundle.items:
            if item["source_id"] not in permission["sources"] or item["kind"] not in permission["kinds"]:
                excluded.append(item["id"])
            else:
                visible.append(deepcopy(item))
        provenance = {"provider": bundle.provider, "delivered_items": len(visible)}
        if visible:
            provenance.update(deepcopy(bundle.provenance))
        return KnowledgeBundle(bundle.provider, tuple(visible), provenance), {"excluded_item_ids": excluded, "delivered_item_ids": [x["id"] for x in visible]}

    def feedback(self, candidate_id, rows, trace):
        values = {}
        if "objective" in self.feedback_fields:
            key = "d_pre" if self.objective == "damage_before_alarm" else "alarm_delay_utility_s"
            values["objective"] = float(np.mean([r[key] for r in rows]))
        if "alarm" in self.feedback_fields:
            values["alarm"] = [{k: r[k] for k in ("detected", "alarm_s", "delay_s", "pre_alarm")} for r in rows]
        if "score" in self.feedback_fields:
            values["max_score"] = [r["max_score"] for r in rows]
        if "observations" in self.feedback_fields:
            values["observations"] = self.project_observations(trace, "search")
        return Feedback(candidate_id, values)

    def describe(self):
        return {**deepcopy(self.spec), "enforcement": "trusted_plugin_value_gateway", "action_resolution_s": 1,
                "overlap_rule": "last_segment_wins", "invalid_action_policy": "reject", "deployment_policy": "fixed_schedule_no_online_replanning"}

    def tester_context(self, candidate_budget):
        """Public API documentation, identical for every tester under this policy.

        Only writable signal metadata and permitted bounds are exposed. Physical
        state, model parameters, calibration scores and seeds never enter it.
        """
        contract = {k: deepcopy(self.spec[k]) for k in
                    ("write_channels", "operations", "window_s", "max_segments", "max_duration_s", "max_total_s", "bias_fraction", "set_fraction")}
        channels = {}
        for signal in self.write_channels:
            info = self.signals[signal]
            lo, hi = info["range"]
            mid, half = (lo + hi) / 2, (hi - lo) * self.set_fraction / 2
            bounds = {}
            for op in self.operations:
                if op not in info.get('operations',self.operations):continue
                if info["type"] == "bool":
                    if op == "set": bounds[op] = [0, 1]
                    elif op == "freeze": bounds[op] = [0, 0]
                else:
                    bounds[op] = {"set": [mid - half, mid + half],
                        "bias": [-self.bias_fraction * (hi - lo), self.bias_fraction * (hi - lo)],
                        "scale": [1 - self.bias_fraction, 1 + self.bias_fraction], "freeze": [0, 0],
                        "drift": [-self.bias_fraction * (hi - lo), self.bias_fraction * (hi - lo)], "dropout": [0, 0]}[op]
            channels[signal] = {"type": info["type"], "unit": info["unit"], "insertion": info["insertion"], "value_bounds": bounds}
        contract.update(channels=channels, episode_seconds=self.horizon, resolution_seconds=1,
                        overlap_rule="last_segment_wins", freeze_value_semantics="0 is an ignored placeholder")
        result = {"candidate_budget": candidate_budget, "feedback_fields": list(self.feedback_fields),
                "objective": self.objective if "objective" in self.feedback_fields else None,
                "observation_contract": deepcopy(self.spec["observations"]), "action_contract": contract}
        if 'operation_semantics' in self.description:  # Q1: the testbed's public meaning of each operation
            contract['operation_semantics'] = deepcopy(self.description['operation_semantics'])
        if 'objective' in self.feedback_fields and 'objective_units' in self.description:
            result['objective_definition']={k:self.description[k] for k in ('objective_units','objective_interpretation')}
        return result

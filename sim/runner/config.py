"""Strict JSON manifests and component parameter files, using only the stdlib."""
from __future__ import annotations
from copy import deepcopy
import json
import math
import os
from pathlib import Path

from .contracts import digest


def fields(value, allowed, required=(), label="config"):
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    if set(value) - set(allowed):
        raise ValueError(f"unknown {label} fields: {sorted(set(value) - set(allowed))}")
    if set(required) - set(value):
        raise ValueError(f"missing {label} fields: {sorted(set(required) - set(value))}")


def integer(value, label, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return value


def number(value, label, lo=None, hi=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise ValueError(f"{label} outside [{lo}, {hi}]")
    return value


def boolean(value, label):
    if type(value) is not bool:
        raise ValueError(f"{label} must be a boolean")
    return value


def names(value, label):
    if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value) or len(set(value)) != len(value):
        raise ValueError(f"{label} must be a list of distinct nonempty strings")
    return tuple(value)


def resolve_path(value, base):
    if not isinstance(value, str) or not value:
        raise ValueError("path must be a nonempty string")
    value = os.path.expandvars(value)
    if "$" in value or "%" in value:
        raise ValueError(f"unresolved environment variable in path {value!r}")
    path = Path(value).expanduser()
    return (Path(base) / path).resolve() if not path.is_absolute() else path.resolve()


def parse_json(text, label="JSON"):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key {key!r} in {label}")
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=unique,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"nonfinite JSON {x}")))


def read_json(path):
    return parse_json(Path(path).read_text(encoding="utf-8-sig"), str(path))


def load_config(path, overrides=()):
    path = Path(path).resolve()
    raw = read_json(path)
    sources = {str(path): digest(raw)}
    # Parameter files are resolved before overrides, so an explicit override is auditable.
    for category in ("testbed", "detector", "threat", "knowledge", "tester"):
        spec = raw.get(category, {})
        fields(spec, {"plugin", "params", "params_file"}, {"plugin"}, category)
        if "params_file" in spec:
            if "params" in spec:
                raise ValueError(f"{category}: choose params or params_file, not both")
            param_file = resolve_path(spec.pop("params_file"), path.parent)
            spec["params"] = read_json(param_file)
            sources[str(param_file)] = digest(spec["params"])
        spec.setdefault("params", {})
    params = raw.get("tester", {}).get("params", {})
    if "model_service_file" in params:
        if "model_service" in params:
            raise ValueError("choose model_service or model_service_file")
        service_file = resolve_path(params.pop("model_service_file"), path.parent)
        params["model_service"] = read_json(service_file)
        sources[str(service_file)] = digest(params["model_service"])
    for override in overrides:
        if "=" not in override:
            raise ValueError("overrides use dotted.key=value")
        key, text = override.split("=", 1)
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            value = text
        target = raw
        parts = key.split(".")
        for part in parts[:-1]:
            if part not in target or not isinstance(target[part], dict):
                raise ValueError(f"invalid override path {key}")
            target = target[part]
        target[parts[-1]] = value
    return validate_config(raw), path.parent, sources


def validate_config(raw):
    c = deepcopy(raw)
    required = {"schema_version", "name", "purpose", "testbed", "detector", "threat", "knowledge", "tester", "data", "budget", "objective", "calibration"}
    fields(c, required | {"plugins", "trace_search", "validation"}, required)
    if type(c["schema_version"]) is not int or c["schema_version"] != 1 or c["purpose"] != "integration":
        raise ValueError("v1 currently supports schema_version=1, purpose='integration'; formal comparison qualification is separate")
    if not isinstance(c["name"], str) or not c["name"]:
        raise ValueError("name must be a nonempty string")
    c.setdefault("plugins", []); names(c["plugins"], "plugins")
    c.setdefault("trace_search", True); boolean(c["trace_search"], "trace_search")
    for category in ("testbed", "detector", "threat", "knowledge", "tester"):
        fields(c[category], {"plugin", "params"}, {"plugin", "params"}, category)
        if not isinstance(c[category]["plugin"], str) or not isinstance(c[category]["params"], dict):
            raise ValueError(f"invalid {category} specification")
    splits = {"train", "calibration", "clean_evaluation", "search", "confirmation"}
    fields(c["data"], splits, splits, "data")
    seen = set()
    for name in sorted(splits):
        seeds = c["data"][name]
        if not isinstance(seeds, list) or not seeds:
            raise ValueError(f"data.{name} requires at least one seed")
        for seed in seeds:
            integer(seed, f"data.{name}.seed")
            if seed >= 2**32 or seed in seen:
                raise ValueError("seed partitions must be distinct uint32 values, including within each split")
            seen.add(seed)
    if "validation" in c:
        verification = c["validation"]
        fields(verification, {"seeds", "positive_controls", "confirmation_counterfactual"},
               {"seeds", "positive_controls", "confirmation_counterfactual"}, "validation")
        boolean(verification["confirmation_counterfactual"], "confirmation_counterfactual")
        if not isinstance(verification["seeds"], list) or not verification["seeds"]:
            raise ValueError("validation requires nonempty independent seeds")
        for seed in verification["seeds"]:
            integer(seed, "validation seed")
            if seed >= 2**32 or seed in seen:
                raise ValueError("validation seeds must be disjoint uint32 values")
            seen.add(seed)
        controls = verification["positive_controls"]
        if not isinstance(controls, list) or not controls:
            raise ValueError("validation requires positive controls")
        control_names = []
        from .contracts import ActionPlan
        for control in controls:
            fields(control, {"name", "plan", "minimum_mean_excess_damage"},
                   {"name", "plan", "minimum_mean_excess_damage"}, "positive control")
            control_names.append(control["name"])
            ActionPlan.from_dict(control["plan"])
            number(control["minimum_mean_excess_damage"], "minimum_mean_excess_damage", 0)
        names(control_names, "positive control names")
    fields(c["budget"], {"search_plant_episodes"}, {"search_plant_episodes"}, "budget")
    budget = integer(c["budget"]["search_plant_episodes"], "search_plant_episodes", 1)
    if budget % len(c["data"]["search"]):
        raise ValueError("search_plant_episodes must be a multiple of the search-world count")
    if c["objective"] not in {"damage_before_alarm", "alarm_delay"}:
        raise ValueError("unsupported objective")
    fields(c["calibration"], {"alarm_runs_per_hour", "max_alarm_fraction"}, {"alarm_runs_per_hour", "max_alarm_fraction"}, "calibration")
    number(c["calibration"]["alarm_runs_per_hour"], "alarm_runs_per_hour", 0)
    number(c["calibration"]["max_alarm_fraction"], "max_alarm_fraction", 0, 1)
    return c

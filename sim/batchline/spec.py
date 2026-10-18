"""Versioned engineering assumptions and the I/O contract."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "configs/scenarios/batchline_v1.json"
SENSORS = {
    **{f"LIT{k}": ("L", owner, "level_tau") for k, owner in
       ((101, "utility"), (102, "utility"), (201, "PLC-A"), (301, "PLC-B"), (401, "PLC-C"), (402, "PLC-C"))},
    **{f"TIT{k}": ("degC", owner, "temp_tau") for k, owner in ((301, "PLC-B"), (401, "PLC-C"), (501, "PLC-B"))},
    **{f"FIT{k}": ("kg/s", owner, "flow_tau") for k, owner in
       ((101, "PLC-A"), (102, "PLC-A"), (201, "PLC-A"), (301, "PLC-B"), (401, "PLC-C"), (402, "PLC-C"))},
    "PE403": ("bool", "PLC-C", "instant"), "WIT403": ("kg", "PLC-C", "instant"),
}
COMMANDS = {
    **{k: "PLC-A" for k in ("P101", "P102", "P201", "AG201", "DV201")},
    **{k: "PLC-B" for k in ("H301", "P501", "C501", "P301", "DV301")},
    **{k: "PLC-C" for k in ("P401", "XV402", "M403", "STOP403", "DV401", "DV402")},
    "XV101": "utility", "XV102": "utility",
}


def load_spec(path=DEFAULT, overrides=None):
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    if spec["version"] != "batchline-v1":
        raise ValueError("Unsupported scenario version")
    for name, value in (overrides or {}).items():
        if name not in spec["parameters"] or not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"Invalid parameter override: {name}")
        spec["parameters"][name]["value"] = value
    p = {k: v["value"] for k, v in spec["parameters"].items()}
    for clock in ("scan_dt", "log_dt"):
        ratio = p[clock] / p["plant_dt"]
        if ratio < 1 or abs(ratio - round(ratio)) > 1e-8:
            raise ValueError(f"{clock} must be an integer multiple of plant_dt")
    if not 0 < p["refill_low"] < p["refill_high"] < p["feed_capacity"]:
        raise ValueError("Invalid replenishment thresholds")
    if not p["heel"] < p["heater_low"] < p["reactor_capacity"] or not p["dose_target"] < p["dose_capacity"]:
        raise ValueError("Invalid equipment bounds")
    return spec, p


def io_rows():
    _, p = load_spec()
    rows = []
    for tag, (unit, owner, lag) in SENSORS.items():
        maximum = 1 if unit == "bool" else (100 if unit == "degC" else (0.25 if unit == "kg/s" else 100))
        inventory_ranges = {"LIT101": p["feed_capacity"], "LIT102": p["feed_capacity"],
                            "LIT201": p["mix_capacity"], "LIT301": p["reactor_capacity"],
                            "LIT401": p["buffer_capacity"], "LIT402": p["dose_capacity"]}
        if tag in inventory_ranges:
            maximum = inventory_ranges[tag] * 1000 / p["rho"]
        if tag == "WIT403":
            maximum = p["container_capacity"]
        rows.append(dict(tag=tag, owner=owner, direction="input", unit=unit, type="bool" if unit == "bool" else "float64",
                         range_min=0, range_max=maximum, sample_s=p["scan_dt"], lag=lag, source="physical transmitter -> PLC image",
                         failure="not injected in nominal v1; future policy must specify", protection="ordinary process channel"))
    for tag, owner in COMMANDS.items():
        rows.append(dict(tag=tag, owner=owner, direction="output", unit="duty_0_to_1", type="float64",
                         range_min=0, range_max=1, sample_s=p["scan_dt"], lag="heater_tau for H301; zero otherwise", source="PLC request -> device gate -> physical actuator",
                         failure="zero on operator stop except utility cooling/refill", protection="I01 final heater cutout; other normal permissives in PLC"))
    for tag, source in (("LSL301", "independent true R inventory"), ("TSHH301", "independent true R temperature")):
        rows.append(dict(tag=tag, owner="independent-protection", direction="input", unit="bool", type="bool",
                         range_min=0, range_max=1, sample_s=p["plant_dt"],
                         lag="instant", source=source, failure="not bypassed by ordinary PLC commands", protection="I01 final heater cutout"))
    return rows


def write_io(path=None):
    path = Path(path or ROOT / "configs/scenarios/batchline_io.csv")
    rows = io_rows()
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


if __name__ == "__main__":
    print(write_io())

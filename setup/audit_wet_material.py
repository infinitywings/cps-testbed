"""Independent direct-port stock/trace/U/heat and material-property readback."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(folder, expected_model):
    manifest = json.loads((folder / "manifest.json").read_text())
    artifact = folder / manifest["artifact"]
    valid = manifest["passed"] and manifest["model"] == expected_model and sha(artifact) == manifest["artifact_sha256"]
    valid &= all(sha(folder / name) == digest for name, digest in manifest["extra_source_sha256"].items())
    return manifest, artifact, valid


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--transfer", type=Path, required=True)
    p.add_argument("--properties", type=Path, required=True)
    p.add_argument("--plan", type=Path, default=Path("configs/design/wet_material_ports_v1.json"))
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    source = Path(__file__).read_bytes()
    (a.output / "executed_reader.py").write_bytes(source)
    (a.output / "plan.json").write_bytes(a.plan.read_bytes())
    plan = json.loads(a.plan.read_text())
    tm, transfer, tv = build(a.transfer, plan["transfer_reference_model"])
    pm, properties, pv = build(a.properties, plan["property_reference_model"])
    tank_fields = "mass tracerMass energy fraction temperature level boundaryMass boundaryTracer boundaryEnthalpy mechanicalExchange heat".split()
    pipe_fields = "mass tracerMass energy mechanicalExchange outletFlow".split()
    required = {"time", "transfer.command", "heater.Q_flow"}
    required |= {f"{name}.{field}" for name in ("source", "receiver") for field in tank_fields}
    required |= {"transfer." + field for field in pipe_fields}
    checks = {"transfer_build_and_source": tv, "property_build_and_source": pv,
              "same_material_definition": tm["extra_source_sha256"] == pm["extra_source_sha256"],
              "finite_positive_inventory": True, "actual_schedule": True}
    maximum = {"global": [0., 0., 0.], "per_tank": [0., 0., 0.]}
    initial = final = None
    rows = 0
    with transfer.open(newline="") as stream:
        reader = csv.DictReader(stream)
        missing = sorted(required - set(reader.fieldnames))
        if missing:
            (a.output / "readback.json").write_text(json.dumps({"passed": False, "missing_transfer_columns": missing}, indent=2) + "\n")
            raise SystemExit(1)
        for raw in reader:
            row = {name: float(raw[name]) for name in required}
            initial = row if initial is None else initial
            t = row["time"]
            for key, field, amplitude in (("source_valve_open_interval_s", "transfer.command", 1.), ("receiver_heat_interval_s", "heater.Q_flow", plan["receiver_heat_W"])):
                lo, hi = plan[key]
                allowed = {0., amplitude} if any(abs(t - edge) < 1e-8 for edge in (lo, hi)) else {amplitude if lo <= t < hi else 0.}
                checks["actual_schedule"] &= row[field] in allowed
            checks["finite_positive_inventory"] &= all(math.isfinite(v) for v in row.values()) and all(row[name + ".mass"] > 0 for name in ("source", "receiver", "transfer"))
            checks["finite_positive_inventory"] &= all(row[name + ".tracerMass"] >= -plan["tracer_residual_tolerance_kg"] and 0 <= row[name + ".fraction"] <= plan["source_initial_T_fraction"] * (1 + 1e-7) for name in ("source", "receiver"))
            for j, (stored, flow) in enumerate((("mass", "boundaryMass"), ("tracerMass", "boundaryTracer"), ("energy", "boundaryEnthalpy"))):
                for name in ("source", "receiver"):
                    residual = row[name + "." + stored] - initial[name + "." + stored] - row[name + "." + flow]
                    if j == 2:
                        residual -= row[name + ".mechanicalExchange"] + row[name + ".heat"]
                    maximum["per_tank"][j] = max(maximum["per_tank"][j], abs(residual))
                residual = sum(row[name + "." + stored] - initial[name + "." + stored] for name in ("source", "receiver", "transfer"))
                if j == 2:
                    residual -= sum(row[name + ".mechanicalExchange"] for name in ("source", "receiver", "transfer")) + row["source.heat"] + row["receiver.heat"]
                maximum["global"][j] = max(maximum["global"][j], abs(residual))
            final = row
            rows += 1
    limits = [plan["mass_residual_tolerance_kg"], plan["tracer_residual_tolerance_kg"], plan["energy_residual_tolerance_J"]]
    checks.update(full_transfer_horizon=initial is not None and initial["time"] == 0 and abs(final["time"] - plan["transfer_end_s"]) < 1e-8,
                  conservation=all(v <= t for values in maximum.values() for v, t in zip(values, limits)),
                  actual_source_transfer=initial["source.mass"] - final["source.mass"] > plan["minimum_source_mass_transfer_kg"],
                  receiver_physical_trace_gain=final["receiver.tracerMass"] - initial["receiver.tracerMass"] > plan["minimum_receiver_tracer_gain_kg"],
                  measured_heat=abs(final["receiver.heat"] - plan["expected_heat_J"]) <= plan["energy_residual_tolerance_J"])
    errors = {"traced_vs_base_density": 0., "traced_vs_base_h": 0., "IF97_density": 0., "IF97_h": 0.}
    count = 0
    required_properties = {"shiftT", "shiftP", "time"} | {f"{field}[{i},{j}]" for field in ("density", "enthalpy", "baseDensity", "baseEnthalpy", "IF97Density", "IF97Enthalpy") for i in range(1, 7) for j in range(1, 4)}
    with properties.open(newline="") as stream:
        reader = csv.DictReader(stream)
        missing = sorted(required_properties - set(reader.fieldnames))
        checks["property_columns_present"] = not missing
        checks["property_shifts_observed_zero"] = True
        if not missing:
            for raw in reader:
                checks["property_shifts_observed_zero"] &= float(raw["shiftT"]) == 0 and float(raw["shiftP"]) == 0
                for i in range(1, 7):
                    for j in range(1, 4):
                        cell = lambda field: float(raw[f"{field}[{i},{j}]"])
                        for key, x, reference in (("traced_vs_base_density", cell("density"), cell("baseDensity")), ("traced_vs_base_h", cell("enthalpy"), cell("baseEnthalpy")), ("IF97_density", cell("density"), cell("IF97Density")), ("IF97_h", cell("enthalpy"), cell("IF97Enthalpy"))):
                            errors[key] = max(errors[key], abs(x - reference) / abs(reference))
                count += 1
    checks.update(property_rows_present=count > 0,
                  trace_does_not_change_water_EOS=max(errors["traced_vs_base_density"], errors["traced_vs_base_h"]) <= plan["maximum_traced_vs_base_relative_property_difference"],
                  density_reference=errors["IF97_density"] <= plan["maximum_IF97_relative_density_error"],
                  enthalpy_reference=errors["IF97_h"] <= plan["maximum_IF97_relative_enthalpy_error"],
                  reader_unchanged=source == Path(__file__).read_bytes())
    warning_lines = [s for s in (a.transfer / "compiler.log").read_text().splitlines() if "mC_scaled" in s and "min constraint" in s]
    report = {"passed": all(checks.values()), "checks": checks, "scope": plan["scope"], "whole_testbed_qualified": False,
              "maximum_residuals_kg_kg_J": maximum, "maximum_relative_property_errors": errors,
              "unique_property_points": 18, "property_logging_rows_not_replicates": count, "transfer_rows": rows,
              "source_mass_withdrawn_kg": initial["source.mass"] - final["source.mass"],
              "receiver_tracer_gain_kg": final["receiver.tracerMass"] - initial["receiver.tracerMass"],
              "actual_heat_J": final["receiver.heat"], "zero_trace_initialization_warnings": warning_lines,
              "warning_interpretation": "MSL metadata lower bound eps on scaled trace mass warns for declared pure-water zero; no artificial trace floor or clipped state was applied. Physical checks use nonnegative mass within frozen numerical tolerance.",
              "transfer_csv_sha256": sha(transfer), "property_csv_sha256": sha(properties), "reader_source_sha256": hashlib.sha256(source).hexdigest(), "plan_sha256": sha(a.plan)}
    (a.output / "readback.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()

"""Reconstruct finite source debit, hydraulic interface and combined inventories."""
import argparse
import gzip
import hashlib
import json
import math
import re
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def residuals(initial, current, lane):
    s, d = current[lane]["source"], current[lane]["dosing"]
    a, b = initial[lane]["source"], initial[lane]["dosing"]
    output = []
    source_only = []
    interface = []
    for stored, outgoing, incoming in (("storedMass", "outletMass", "inletMass"),
                                       ("storedTracer", "outletTracer", "inletTracer"),
                                       ("storedEnergy", "outletEnergy", "inletEnergy")):
        source_work = s["mechanicalExchange"] - a["mechanicalExchange"] if stored == "storedEnergy" else 0.
        dosing_work = d["mechanicalExchange"] - b["mechanicalExchange"] if stored == "storedEnergy" else 0.
        source_only.append(s[stored] + s[outgoing] - a[stored] - a[outgoing] - source_work)
        interface.append((s[outgoing] - a[outgoing]) - (d[incoming] - b[incoming]))
        output.append(s[stored] + d[stored] + d[outgoing] - a[stored] - b[stored] - b[outgoing]
                      - source_work - dosing_work)
    return source_only, interface, output


def audit_run(base, record, plan):
    directory = base / record["directory"]
    result = json.loads((directory / record.get("result_file", "result.json")).read_text())
    native_tolerances = []
    if plan.get("fmi_backend") == "cs" and (directory / "native.log").is_file():
        native_tolerances = sorted({float(x) for x in re.findall(r"Using relative error tolerance\s+([0-9.eE+-]+)", (directory / "native.log").read_text(errors="replace"))})
    cs_tolerance_ok = bool(native_tolerances) and all(abs(v - plan["solver_tolerance"]) <= 1e-18 for v in native_tolerances) if plan.get("fmi_backend") == "cs" else True
    if not result["completed"] or not (directory / "initial.json").is_file() or not (directory / "trace.jsonl.gz").is_file():
        return {"case": record["case"], "dt": record["dt"], "passed": False,
                "checks": {"producer_completed_and_primary_data_present": False, "observed_solver_tolerance_matches_plan": cs_tolerance_ok},
                "observed_native_solver_tolerances": native_tolerances,
                "producer_error": result.get("error"),
                "source_delivered_kg": {"A": None, "B": None},
                "dosing_delivered_kg": {"A": None, "B": None}}
    initial = json.loads((directory / "initial.json").read_text())
    checks = {"producer_completed": result["completed"],
              "observed_solver_tolerance_matches_plan": cs_tolerance_ok,
              "trace_hash_matches": sha(directory / "trace.jsonl.gz") == record["trace_sha256"],
              "canonical_clock_and_commands": True, "finite_positive_stocks": True,
              "physical_species_and_flow_envelope": True, "final_primary_matches_result": True}
    if "maximum_internal_steps_per_cvode_call" in plan:
        def budget_matches(snapshot):
            budget = snapshot.get("cvode_work_budget", {})
            expected = plan["maximum_internal_steps_per_cvode_call"]
            return budget.get("requested_max_internal_steps") == expected and budget.get("applied_max_internal_steps") == expected and budget.get("setter_return_code") == 0
        checks["declared_internal_work_budget_confirmed"] = budget_matches(initial)
    maximum = {key: [0., 0., 0.] for key in ("source", "interface", "combined")}
    pressure_error = flow_error = h_error = 0.
    closing = {}
    count = 0
    last = initial
    with gzip.open(directory / "trace.jsonl.gz", "rt", encoding="utf-8") as stream:
        for count, line in enumerate(stream, 1):
            row = json.loads(line)
            snapshot = row["snapshot"]
            if "maximum_internal_steps_per_cvode_call" in plan:
                checks["declared_internal_work_budget_confirmed"] &= budget_matches(snapshot)
            dt, t0 = record["dt"], (count - 1) * record["dt"]
            case = plan["cases"][record["case"]]
            expected_src = float(case["source_open_interval_s"][0] <= t0 < case["source_open_interval_s"][1])
            expected_dst = float(case["dosing_open_interval_s"][0] <= t0 < case["dosing_open_interval_s"][1])
            checks["canonical_clock_and_commands"] &= (row["tick"] == count
                and abs(snapshot["time"] - count * dt) < 1e-7 and snapshot["dt"] == dt
                and row["source_command"] == expected_src and row["dosing_command"] == expected_dst)
            # Capture the exact last boundary before the command closes.
            if abs(snapshot["time"] - plan["source_command_close_s"]) < 1e-7:
                closing = {lane: snapshot[lane]["source"]["outletMass"] for lane in ("A", "B")}
            for lane in ("A", "B"):
                s, d = snapshot[lane]["source"], snapshot[lane]["dosing"]
                all_values = [*s.values(), *d.values(), *(snapshot[lane][field] for field in
                              ("interfacePressureError", "interfaceFlowError", "interfaceEnthalpyError"))]
                checks["finite_positive_stocks"] &= (all(math.isfinite(v) for v in all_values)
                    and min(s["stockMass"], s["hoseMass"], d["bufferMass"], d["hoseMass"], d["cupMass"]) > 0
                    and s["storedMass"] <= initial[lane]["source"]["storedMass"] + plan["mass_residual_tolerance_kg"])
                checks["physical_species_and_flow_envelope"] &= (
                    0 <= s["outletFraction"] <= 1e-4 and 0 <= d["nozzleFraction"] <= 1e-4
                    and -1e-10 <= s["outletFlow"] <= .05)
                values = residuals(initial, snapshot, lane)
                for key, triplet in zip(maximum, values):
                    maximum[key] = [max(old, abs(new)) for old, new in zip(maximum[key], triplet)]
                pressure_error = max(pressure_error, abs(snapshot[lane]["interfacePressureError"]))
                flow_error = max(flow_error, abs(snapshot[lane]["interfaceFlowError"]))
                if s["outletFlow"] > 1e-8:
                    h_error = max(h_error, abs(snapshot[lane]["interfaceEnthalpyError"]))
            last = snapshot
    checks["canonical_clock_and_commands"] &= count == round(plan["end_s"] / record["dt"])
    checks["final_primary_matches_result"] = last == result.get("final")
    tolerances = [plan["mass_residual_tolerance_kg"], plan["tracer_residual_tolerance_kg"], plan["energy_residual_tolerance_J"]]
    interface_limits = [plan["maximum_interface_mass_difference_kg"], plan["maximum_interface_tracer_difference_kg"],
                        plan["maximum_interface_energy_difference_J"]]
    checks.update(source_conservation=all(v <= t for v, t in zip(maximum["source"], tolerances)),
                  source_debit_equals_actual_dosing_credit=all(v <= t for v, t in zip(maximum["interface"], interface_limits)),
                  combined_conservation=all(v <= t for v, t in zip(maximum["combined"], tolerances)),
                  pressure_feedback=pressure_error <= plan["maximum_interface_pressure_difference_Pa"],
                  actual_mass_flow_interface=flow_error <= plan["maximum_interface_flow_difference_kg_s"],
                  actual_stream_enthalpy_interface=h_error <= plan["maximum_interface_enthalpy_difference_J_kg"])
    tail = {lane: last[lane]["source"]["outletMass"] - closing[lane] if lane in closing else None for lane in ("A", "B")}
    checks["measured_closing_tail_retained"] = all(v is not None and v > plan["minimum_measured_closing_tail_kg"] for v in tail.values())
    checks["actual_finite_stock_transfer"] = all(last[lane]["source"]["outletMass"] > plan["minimum_actual_source_transfer_kg"] for lane in ("A", "B"))
    return {"case": record["case"], "dt": record["dt"], "passed": all(checks.values()), "checks": checks,
            "maximum_residuals_kg_kg_J": maximum, "maximum_pressure_error_Pa": pressure_error,
            "maximum_flow_error_kg_s": flow_error, "maximum_enthalpy_error_J_kg": h_error,
            "closing_tail_kg": tail, "samples": count,
            "source_delivered_kg": {lane: last[lane]["source"]["outletMass"] for lane in ("A", "B")},
            "dosing_delivered_kg": {lane: last[lane]["dosing"]["outletMass"] for lane in ("A", "B")}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("case", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        raise ValueError("Preserve original independent readbacks; use a fresh output")
    source_hash = sha(Path(__file__))
    manifest = json.loads((a.case / "manifest.json").read_text())
    plan = manifest["plan"]
    snapshots_ok = all(sha(a.case / "source" / path) == expected for path, expected in manifest["source_sha256"].items())
    runs = [audit_run(a.case, record, plan) for record in manifest["runs"]]
    required = {(case, dt) for case in plan["cases"] for dt in plan["communication_steps_s"]}
    coverage = {(r["case"], r["dt"]) for r in runs} == required and len(runs) == len(required)
    step_differences = {}
    backpressure = {}
    for case in plan["cases"]:
        selected = [r for r in runs if r["case"] == case]
        available = selected and all(r[key][lane] is not None for r in selected
                                    for key in ("source_delivered_kg", "dosing_delivered_kg") for lane in ("A", "B"))
        step_differences[case] = (max(abs(x[key][lane] - y[key][lane]) for x in selected for y in selected
                                    for key in ("source_delivered_kg", "dosing_delivered_kg") for lane in ("A", "B"))
                                  if available else None)
    for dt in plan["communication_steps_s"]:
        normal = next((r for r in runs if r["case"] == "normal" and r["dt"] == dt), None)
        blocked = next((r for r in runs if r["case"] == "receiver_blocked" and r["dt"] == dt), None)
        backpressure[str(dt)] = {lane: (normal["source_delivered_kg"][lane] - blocked["source_delivered_kg"][lane]
                                       if normal is not None and blocked is not None and normal["source_delivered_kg"][lane] is not None and blocked["source_delivered_kg"][lane] is not None
                                       else None) for lane in ("A", "B")}
    checks = {"source_snapshots_match": snapshots_ok, "all_required_runs": coverage,
              "all_run_checks": bool(runs) and all(r["passed"] for r in runs),
              "communication_step_convergence": all(v is not None and v <= plan["maximum_step_difference_mass_kg"] for v in step_differences.values()),
              "receiver_blockage_physically_reduces_source_transfer": all(v is not None and v >= plan["minimum_backpressure_transfer_reduction_kg"] for d in backpressure.values() for v in d.values()),
              "reader_source_unchanged": source_hash == sha(Path(__file__))}
    report = {"passed": all(checks.values()), "scope": plan["scope"], "whole_testbed_qualified": False,
              "checks": checks, "runs": runs, "step_differences_kg": step_differences,
              "backpressure_transfer_reduction_kg": backpressure, "reader_source_sha256": source_hash,
              "producer_manifest_sha256": sha(a.case / "manifest.json")}
    a.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2), flush=True)
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()

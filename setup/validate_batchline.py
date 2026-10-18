"""Freeze/run/audit a nominal S1/S2 engineering study. Existing outputs are immutable."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.batchline.__main__ import execute, save_json
from sim.batchline.spec import DEFAULT


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def jsonlines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=False)
    sources = sorted((ROOT / "sim/batchline").glob("*.py")) + [DEFAULT, ROOT / "configs/scenarios/batchline_io.csv", ROOT / "docs/scenarios/BATCHLINE_SPEC.md", Path(__file__)]
    runs = []
    for stage in ("S1", "S2"):
        for profile in ("nominal", "cool", "warm", "stop_resume", "downstream_block", "capacity"):
            for seed in (8100, 8101, 8102):
                runs.append(dict(name=f"{stage}_{profile}_{seed}", stage=stage, profile=profile, seed=seed,
                                 hours=8 if profile == "capacity" else 4, kind="qualification"))
        for dt in (0.1, 0.05):
            runs.append(dict(name=f"{stage}_refinement_{dt}", stage=stage, profile="nominal", seed=8200, hours=2,
                             overrides={"plant_dt": dt}, options={"noise_scale": 0, "ambient_amplitude_c": 0}, kind="refinement"))
    runs.append(dict(name="S2_half_chiller_8100", stage="S2", profile="capacity", seed=8100, hours=8,
                     overrides={"chiller_w": 1500}, kind="mechanism-ablation"))
    plan = {"version": "batchline-nominal-qualification-v1", "date": "2026-10-18", "runs": runs,
            "source_hashes": {p.relative_to(ROOT).as_posix(): sha(p) for p in sources},
            "criteria": {"relative_mass": 1e-6, "relative_tracer": 1e-6, "relative_energy": 1e-3,
                         "nominal_spill_kg": 1e-9, "bad_product_kg": 1e-8,
                         "refinement_product_relative_target": 0.001, "refinement_event_target_s": 0.2},
            "coverage": "Each qualification cell: both recipes, all stage-specific modes, at least one refill and changeover. Scheduled disturbances: delivery resumes afterwards; stopped command slots are zero. Capacity: unlimited receivers, report final 6h of 8h and inventory/end effects.",
            "interpretation": "Engineering nominal validation, not detector-FAR qualification or attack difficulty. Three seeds are not a population reliability guarantee. Failure and any step-sensitive event/count difference are retained. Half-chiller is a separate resource-ablation diagnostic."}
    save_json(directory / "plan.json", plan)
    for p in sources:
        dest = directory / "source" / p.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    print(json.dumps({"runs": len(runs), "simulated_hours": sum(r["hours"] for r in runs), "plan_sha256": sha(directory / "plan.json")}))


def worker(directory, row):
    result = execute(Path(directory) / "runs" / row["name"], stage=row["stage"], seed=row["seed"], profile=row["profile"], hours=row["hours"],
                     overrides=row.get("overrides"), options=row.get("options"))
    return {"name": row["name"], "checks": result["checks"], "good_kg": result["stats"].get("good_kg", 0), "wall_seconds": result["wall_seconds"]}


def run(directory, workers):
    plan = load(directory / "plan.json")
    for name, value in plan["source_hashes"].items():
        if sha(ROOT / name) != value:
            raise ValueError(f"Frozen source changed: {name}; use a new version/plan")
    attempted = [r for r in plan["runs"] if not (directory / "runs" / r["name"]).exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(worker, str(directory), row): row for row in attempted}
        for future in as_completed(pending):
            row = pending[future]
            try:
                result = future.result()
            except Exception as error:
                result = {"name": row["name"], "failure": repr(error)}
            with (directory / "attempts.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(result) + "\n")
            print(json.dumps(result), flush=True)
    audit(directory)


def read_csv(path):
    with Path(path).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def audit_run(path, row, plan):
    summary, manifest = load(path / "summary.json"), load(path / "manifest.json")
    p = {k: v["value"] for k, v in load(path / "resolved_spec.json")["parameters"].items()}
    options = load(path / "resolved_options.json")
    for name, value in manifest["source_hashes"].items():
        assert value == plan["source_hashes"][name] and sha(path / "source" / name) == value
    assert summary["stage"] == row["stage"] and summary["seed"] == row["seed"] and summary["seconds"] == row["hours"] * 3600
    for key in ("stage", "seed", "profile", "hours"):
        assert manifest[key] == row[key]
    assert manifest["overrides"] == row.get("overrides", {}) and manifest["options"] == row.get("options", {})
    initial = [2 * p["feed_initial"] + p["coolant_mass"], p["feed_initial"],
               (2 * p["feed_initial"] * options["ambient_c"] + p["coolant_mass"] * p["coolant_target"]) * p["cp"]]
    maxima = [0.0, 0.0, 0.0]
    ledger = jsonlines(path / "accounting.jsonl")
    assert ledger[0]["time_s"] == 0 and ledger[-1]["time_s"] == summary["seconds"]
    for entry in ledger:
        for j, suffix in enumerate(("mass_kg", "tracer_kg", "energy_j")):
            predicted = initial[j] + entry[f"incoming_{suffix}"] - sum(entry[f"{sink}_{suffix}"] for sink in ("product", "waste", "spill"))
            if j == 2:
                predicted += entry["heater_j"] - entry["chiller_j"] + entry["ambient_j"]
            maxima[j] = max(maxima[j], abs(entry[f"inventory_{suffix}"] - predicted))
    final = load(path / "final_inventory.json")
    for j, suffix in enumerate(("mass_kg", "tracer_kg", "energy_j")):
        assert abs(sum(t[j] for t in final) - ledger[-1][f"inventory_{suffix}"]) < (1e-6 if j == 2 else 1e-9)
    products = jsonlines(path / "products.jsonl")
    product_mass = sum(r["mass_kg"] for r in products)
    product_tracer = sum(r["mass_kg"] * r["b_fraction"] for r in products)
    product_energy = sum(r["mass_kg"] * p["cp"] * r["temperature_c"] for r in products)
    for value, suffix in zip((product_mass, product_tracer, product_energy), ("mass_kg", "tracer_kg", "energy_j")):
        assert abs(value - ledger[-1][f"product_{suffix}"]) < max(1e-7, abs(value) * 1e-11)
    assert abs(sum(r["good_kg"] for r in products) - summary["stats"].get("good_kg", 0)) < 1e-7
    states = {k: {"IDLE" if k in "ab" else "WAIT"} for k in "abc"}
    transitions = jsonlines(path / "transitions.jsonl")
    for event in transitions:
        states[event["machine"]].update([event["from"], event["to"]])
    expected = {"a": {"IDLE", "DOSE", "MIX", "READY", "TRANSFER", "CLEAN"},
                "b": {"IDLE", "RECEIVE", "HEAT", "HOLD", "COOL", "READY", "DISCHARGE", "CLEAN"},
                "c": {"WAIT", "INDEX", "FILL", "SETTLE", "RELEASE"} if row["stage"] == "S2" else {"WAIT"}}
    modes_ok = all(expected[k] <= states[k] for k in states)
    coverage_ok = modes_ok and {r["recipe"] for r in products} == {"R1", "R2"} and sum(summary["boundary_events"].values()) > 0 and summary["coverage"].get("changeover_purge", 0) > 0
    trace = read_csv(path / "telemetry.csv")
    stop_ok = True
    stop_commands = ("P101", "P102", "P201", "P301", "P401", "H301", "XV402", "M403")
    for start, end in options.get("stops", []):
        observed = [r for r in trace if start <= float(r["command_issued_s"]) < end]
        stop_ok &= bool(observed) and all(float(r[f"request_{k}"]) == 0 for r in observed for k in stop_commands)
    recovery_ok = all(any(r["time_s"] > end for r in products) for start, end in options.get("stops", []) + options.get("blocks", []))
    if row["profile"] == "downstream_block":
        recovery_ok &= summary["coverage"].get("buffer_wait", 0) > 0
    after = [r for r in trace if float(r["time_s"]) == 7200]
    steady_rate = ((summary["stats"].get("good_kg", 0) - float(after[0]["good_kg"])) / (row["hours"] - 2)) if row["hours"] > 2 else None
    checks = summary["checks"]
    physical_ok = all(checks.values()) and maxima[0] <= 1e-6 * (initial[0] + ledger[-1]["incoming_mass_kg"]) and maxima[1] <= 1e-6 * (initial[0] + ledger[-1]["incoming_mass_kg"]) and maxima[2] <= 1e-3 * max(initial[2], 1)
    return {"name": row["name"], "stage": row["stage"], "profile": row["profile"], "kind": row["kind"], "seed": row["seed"],
            "physical_pass": physical_ok, "coverage_pass": coverage_ok, "stop_and_recovery_pass": bool(stop_ok and recovery_ok),
            "good_kg": summary["stats"].get("good_kg", 0), "bad_kg": summary["stats"].get("bad_kg", 0),
            "product_kg": product_mass, "bottles": summary["stats"].get("bottles", None), "waste_kg": ledger[-1]["waste_mass_kg"],
            "first_good_output_s": summary["first_good_output_s"], "rate_after_2h_kg_h": steady_rate,
            "ledger_max_residuals": maxima, "queued_orders": summary["queued_orders"], "unserved_demand_kg": summary["stats"].get("unserved_demand_kg"),
            "coverage": summary["coverage"], "wall_seconds": summary["wall_seconds"]}


def audit(directory):
    plan = load(directory / "plan.json")
    rows, failures = [], []
    for run in plan["runs"]:
        path = directory / "runs" / run["name"]
        try:
            rows.append(audit_run(path, run, plan))
        except Exception as exc:
            failures.append({"name": run["name"], "error": repr(exc)})
    refinements = []
    for stage in ("S1", "S2"):
        a, b = (directory / "runs" / f"{stage}_refinement_{dt}" for dt in (0.1, 0.05))
        if not (a / "summary.json").exists() or not (b / "summary.json").exists():
            continue
        sa, sb = load(a / "summary.json"), load(b / "summary.json")
        delta = abs(sa["stats"].get("good_kg", 0) - sb["stats"].get("good_kg", 0)) / max(1, sb["stats"].get("good_kg", 0))
        ea = [r for r in jsonlines(a / "transitions.jsonl") if r["machine"] in "ab"]
        eb = [r for r in jsonlines(b / "transitions.jsonl") if r["machine"] in "ab"]
        same = [(r["machine"], r["from"], r["to"]) for r in ea] == [(r["machine"], r["from"], r["to"]) for r in eb]
        maximum = max((abs(x["time_s"] - y["time_s"]) for x, y in zip(ea, eb)), default=0) if same else None
        refinements.append({"stage": stage, "relative_product_difference": delta, "same_process_transition_sequence": same,
                            "maximum_process_event_delta_s": maximum, "product_target_met": delta <= plan["criteria"]["refinement_product_relative_target"],
                            "one_scan_event_target_met": maximum is not None and maximum <= plan["criteria"]["refinement_event_target_s"] + 1e-8,
                            "bottle_count_difference": sa["stats"].get("bottles", 0) - sb["stats"].get("bottles", 0)})
    by_name = {r["name"]: r for r in rows}
    ablation = None
    if "S2_capacity_8100" in by_name and "S2_half_chiller_8100" in by_name:
        full, half = by_name["S2_capacity_8100"], by_name["S2_half_chiller_8100"]
        ablation = {"full_chiller_rate_kg_h": full["rate_after_2h_kg_h"], "half_chiller_rate_kg_h": half["rate_after_2h_kg_h"],
                    "interpretation": "Same seed and source, only chiller_w changed; finite-horizon throughput diagnostic, not an attack or general causal estimate."}
    primary = [r for r in rows if r["kind"] == "qualification"]
    result = {"plan_sha256": sha(directory / "plan.json"), "planned": len(plan["runs"]), "artifact_verified": len(rows),
              "failures": failures, "qualification_cells": len(primary),
              "qualification_passed": sum(r["physical_pass"] and r["coverage_pass"] and r["stop_and_recovery_pass"] for r in primary),
              "refinements": refinements, "utility_ablation": ablation, "runs": rows,
              "limits": "Engineering sample only; no FAR/attack/hardware validity claim. Refined-step discrepancies are separately reported, not erased by aggregate qualification."}
    save_json(directory / "audit.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "run", "audit"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--workers", type=int, choices=[1, 2, 3, 4], default=2)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.action == "prepare":
        prepare(directory)
    elif args.action == "run":
        run(directory, args.workers)
    else:
        audit(directory)

"""Frozen M1 plant-wide experiments and offline conservation/custody/causality audit."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def audit_run(path, criteria):
    summary = json.loads((path / "summary.json").read_text())
    physical = json.loads((path / "final_physical_state.json").read_text())
    manifest = json.loads((path / "manifest.json").read_text())
    items = {i["id"]: i for i in read_jsonl(path / "items.jsonl")}
    jobs = read_jsonl(path / "jobs.jsonl")
    trace = read_jsonl(path / "trace.jsonl")
    active = physical["active_job"]["items"] if physical["active_job"] else []
    queued = physical["queue_ids"]
    complete = [i for job in jobs for i in job["items"]]
    current = sum((np.array(v["inventory"]).sum(axis=0)[:3] for v in physical["lines"].values()), start=np.zeros(3))
    current += [physical["hot_mass_kg"] + physical["cold_mass_kg"] + physical["water_kg"], 0,
                physical["hot_energy_j"] + physical["cold_energy_j"] + physical["water_kg"] * physical["cp"] * physical["water_c"]]
    current += sum((np.array(items[i]["packet"])[:3] for i in active + queued), start=np.zeros(3))
    b = summary["balance"]
    expected = np.array(b["initial"]) + b["incoming"] - np.array(b["outgoing"])
    expected[2] += b["heater_j"] + b["chiller_electric_j"] - b["rejected_heat_j"] + b["ambient_j"]
    limits = np.array([criteria["relative_mass_max"], criteria["relative_tracer_max"], criteria["relative_energy_max"]])
    lineage = max((abs(sum(i["batch_lineage_kg"].values()) - i["packet"][0]) for i in items.values()), default=0)
    custody = len(complete) == len(set(complete)) and len(queued + active + complete) == len(set(queued + active + complete)) and set(queued + active + complete) == set(items)
    chronology = all(all(items[i]["queued_at"] <= j["started_at"] <= j["completed_at"] for i in j["items"]) for j in jobs)
    dry_completion = all(j["backend"] == "event-service" and j["evidence"]["model"] == "declared_service_duration" for j in jobs)
    measured_window = [j for j in jobs if 14400 < j["completed_at"] <= 28800]
    hours = min(4, max(0, summary["seconds"] / 3600 - 4))
    rate = sum(len(j["items"]) for j in measured_window) / hours if hours else None
    terminal_orders = sum(v["orders"] for v in (trace[-1]["A"], trace[-1]["B"]))
    checks = {
        "closed_balance": bool(np.all(np.array(b["relative"]) <= limits)),
        "sampled_balance": all(np.all(np.array(row["relative_balance"]) <= limits) for row in trace),
        "independent_inventory": bool(np.allclose(current, b["inventory"], rtol=0, atol=1e-6)),
        "independent_residual": bool(np.allclose(current - expected, b["residual"], rtol=0, atol=1e-6)),
        "nonnegative": summary["minimum_mass_kg"] >= -1e-9,
        "finite_queue": max(row["queue"] for row in trace) <= manifest["resolved_config"]["downstream"]["queue_slots"],
        "unique_custody": custody,
        "causal_item_timing": chronology,
        "lineage": lineage <= criteria["lineage_mass_error_kg_max"],
        "service_evidence_labelled": dry_completion,
        "good_production": summary["shipped_kg"] > 0 and summary["rejected_kg"] < 1e-8,
    }
    if manifest["case"] == "nominal" and summary["seconds"] >= 28800:
        checks["sustained_demand"] = rate >= criteria["nominal_containers_per_hour_hours4to8_min"]
        checks["bounded_terminal_orders"] = terminal_orders <= criteria["nominal_remaining_orders_max"]
    return {"passed": all(checks.values()), "checks": checks, "shipped_kg": summary["shipped_kg"], "jobs": len(jobs),
            "relative_balance": b["relative"], "lineage_max_error_kg": lineage, "containers_per_hour_hours4to8": rate,
            "terminal_orders": terminal_orders, "kg_per_hour_hours4to8": sum(j["contents_kg"] for j in measured_window) / hours if hours else None}


def phase_duration(path, start, end):
    transitions = json.loads((path / "B_transitions.json").read_text())
    t0 = next(r["time_s"] for r in transitions if r["machine"] == "b" and r["to"] == start)
    t1 = next(r["time_s"] for r in transitions if r["machine"] == "b" and r["to"] == end and r["time_s"] > t0)
    return t1 - t0


def final_audit(out):
    plan = json.loads((out / "plan.json").read_text())
    c = plan["criteria"]
    runs = {r["id"]: audit_run(out / r["id"], c) for r in plan["runs"]}
    base = out / "nominal_100"
    base_heat = phase_duration(base, "HEAT", "HOLD")
    base_cool = phase_duration(base, "COOL", "READY")
    heat_effect = base_heat - phase_duration(out / "line_A_off_100", "HEAT", "HOLD")
    half_heat = phase_duration(out / "heat_half_100", "HEAT", "HOLD") - base_heat
    half_cool = phase_duration(out / "cold_half_100", "COOL", "READY") - base_cool
    pause_path = out / "robot_pause_100"
    events = read_jsonl(pause_path / "events.jsonl")
    full = next((e["time_s"] for e in events if e["event"] == "state_change" and e["signal"] == "queue_full" and e["value"] and 14400 <= e["time_s"] < 19800), None)
    upstream = next((e["time_s"] for e in events if full and e["event"] == "state_change" and e["signal"].endswith("_buffer_wait") and e["value"] and full < e["time_s"] < 19800), None)
    resumed = next((e["time_s"] for e in events if e["event"] == "job_completed" and e["time_s"] >= 19800), None)
    base_summary = json.loads((base / "summary.json").read_text())
    pause_summary = json.loads((pause_path / "summary.json").read_text())
    wait_difference = .2 * sum(pause_summary["line_coverage"][n].get("buffer_wait", 0) - base_summary["line_coverage"][n].get("buffer_wait", 0) for n in ["A", "B"])
    mechanisms = {"shared_heating": heat_effect >= c["shared_heat_first_B_heat_delay_s_min"], "reduced_heating": half_heat >= c["reduced_heat_first_B_heat_delay_s_min"],
                  "reduced_cooling": half_cool >= c["reduced_cooling_first_B_cool_delay_s_min"],
                  "backpressure_and_recovery": bool(full and upstream and resumed and wait_difference >= c["backpressure_additional_buffer_wait_s_min"])}
    refined = out / "refinement_100"
    coarse_trace = read_jsonl(base / "trace.jsonl")
    coarse_mass = next(r["shipped_kg"] for r in coarse_trace if r["time_s"] == 14400)
    refined_summary = json.loads((refined / "summary.json").read_text())
    relative_product = abs(refined_summary["shipped_kg"] - coarse_mass) / max(1.0, coarse_mass)
    old_events = json.loads((base / "B_transitions.json").read_text())
    new_events = json.loads((refined / "B_transitions.json").read_text())
    old_events = [e for e in old_events if e["time_s"] <= 14400]
    same_sequence = [(e["machine"], e["from"], e["to"]) for e in old_events] == [(e["machine"], e["from"], e["to"]) for e in new_events]
    event_error = max((abs(a["time_s"] - b["time_s"]) for a, b in zip(old_events, new_events)), default=0) if same_sequence else None
    result = {"primary_passed": all(r["passed"] for r in runs.values()) and all(mechanisms.values()), "runs": runs,
              "coupling_checks": mechanisms, "effects": {"B_heat_shared_minus_alone_s": heat_effect, "B_heat_half_source_minus_base_s": half_heat, "B_cool_half_source_minus_base_s": half_cool,
              "robot_stop_s": 14400, "queue_full_s": full, "upstream_wait_s": upstream, "robot_resume_s": 19800, "delivery_resumed_s": resumed, "additional_buffer_wait_s": wait_difference},
              "secondary_refinement": {"product_relative_difference": relative_product, "same_event_sequence": same_sequence, "max_event_difference_s": event_error,
              "target_met": relative_product <= c["refinement_product_relative_target"] and event_error is not None and event_error <= c["refinement_event_target_s"]}}
    (out / "audit.json").write_text(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    if not args.audit_only:
        out.mkdir(parents=True, exist_ok=False)
        plan = json.loads((ROOT / "configs/scenarios/plantwide_qualification_v1.json").read_text())
        paths = list((ROOT / "sim/plantwide").glob("*.py")) + list((ROOT / "sim/batchline").glob("*.py")) + [ROOT / "configs/scenarios/plantwide_runtime_v1.json", ROOT / "configs/scenarios/batchline_v1.json", Path(__file__)]
        plan["source_hashes"] = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        plan["frozen_at"] = datetime.now(timezone.utc).isoformat()
        (out / "plan.json").write_text(json.dumps(plan, indent=2))
        for run in plan["runs"]:
            assert all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest for name, digest in plan["source_hashes"].items()), "Frozen sources changed"
            cmd = [sys.executable, "-m", "sim.plantwide.run", "--output", str(out / run["id"]), "--case", run["case"], "--seed", str(run["seed"]), "--hours", str(run["hours"]), "--dt", str(run["dt"])]
            with (out / (run["id"] + ".log")).open("w") as stream:
                process = subprocess.run(cmd, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            if process.returncode:
                raise RuntimeError(f"Run failed: {run['id']}; original directory retained")
            print(json.dumps({"run": run["id"], "audit": audit_run(out / run["id"], plan["criteria"])}), flush=True)
    report = final_audit(out)
    print(json.dumps({k: v for k, v in report.items() if k != "runs"}, indent=2))
    return 0 if report["primary_passed"] else 1


if __name__ == "__main__": sys.exit(main())

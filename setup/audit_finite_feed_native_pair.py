"""Join independently checked native references and reconstruct physical backpressure."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--normal", type=Path, required=True)
    p.add_argument("--blocked", type=Path, required=True)
    p.add_argument("--normal-readback", type=Path, required=True)
    p.add_argument("--blocked-readback", type=Path, required=True)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        raise ValueError("Use a fresh paired readback")
    plan = json.loads(a.plan.read_text())
    reports = {}
    source_hashes = []
    for case, folder, readback in (("normal", a.normal, a.normal_readback), ("receiver_blocked", a.blocked, a.blocked_readback)):
        r = json.loads(readback.read_text())
        build = json.loads((folder / "manifest.json").read_text())
        artifact = folder / build["artifact"]
        if not r["passed"] or r["case"] != case or r["plan_sha256"] != sha(a.plan) or sha(artifact) != r["native_artifact_sha256"]:
            raise ValueError("Matching independent full native readback required")
        if sha(readback.parent / "reader.py") != r["reader_source_sha256"]:
            raise ValueError("Executed independent reader differs")
        source_hashes.append(build["extra_source_sha256"])
        with artifact.open(newline="") as stream:
            rows = csv.DictReader(stream)
            close = final = causal = None
            for row in rows:
                t = float(row["time"])
                if abs(t - plan["source_command_close_s"]) < 1e-7:
                    close = row
                if abs(t - 250.) < 1e-7:
                    causal = row
                final = row
        if close is None or causal is None or abs(float(final["time"]) - plan["end_s"]) > 1e-7:
            raise ValueError("Full closing-tail and open-flow observations required")
        reports[case] = {"tail_kg": {L: float(final[f"plant.{L}.source.outletMass"]) - float(close[f"plant.{L}.source.outletMass"]) for L in ("A", "B")},
                         "source_total_kg": r["source_delivered_kg"],
                         "open_flow_witness_250s": {L: {"receiver_pressure_Pa": float(causal[f"plant.{L}.dosing.receivingInletPressure"]),
                                                        "source_flow_kg_s": float(causal[f"plant.{L}.source.outletFlow"]),
                                                        "source_valve_position": float(causal[f"plant.{L}.source.valvePosition"])} for L in ("A", "B")},
                         "native_artifact_sha256": r["native_artifact_sha256"], "readback_sha256": sha(readback)}
    delta = {L: reports["normal"]["source_total_kg"][L] - reports["receiver_blocked"]["source_total_kg"][L] for L in ("A", "B")}
    normal = reports["normal"]["open_flow_witness_250s"]
    blocked = reports["receiver_blocked"]["open_flow_witness_250s"]
    checks = {"same_physical_source_snapshots": source_hashes[0] == source_hashes[1],
              "closing_tails_retained": all(v > plan["minimum_measured_closing_tail_kg"] for r in reports.values() for v in r["tail_kg"].values()),
              "receiver_backpressure_reduces_source_transfer": all(v >= plan["minimum_backpressure_transfer_reduction_kg"] for v in delta.values()),
              "same_open_source_valves_at_causal_witness": all(abs(normal[L]["source_valve_position"] - blocked[L]["source_valve_position"]) < 1e-8 and normal[L]["source_valve_position"] > .99 for L in ("A", "B")),
              "higher_receiving_pressure_lower_source_flow": all(blocked[L]["receiver_pressure_Pa"] > normal[L]["receiver_pressure_Pa"] and blocked[L]["source_flow_kg_s"] < normal[L]["source_flow_kg_s"] for L in ("A", "B"))}
    result = {"passed": all(checks.values()), "checks": checks, "reports": reports,
              "reduced_source_transfer_kg": delta,
              "scope": "Paired full native references: closing tails and physical pressure propagation only; no completed FMI/whole-factory or attack qualification",
              "whole_testbed_qualified": False, "reader_source_sha256": sha(Path(__file__)), "plan_sha256": sha(a.plan)}
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()

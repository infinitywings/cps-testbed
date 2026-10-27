"""Independent full-horizon native CSV check, without claiming FMI equivalence."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

SOURCE = "storedMass storedTracer storedEnergy stockMass stockLevel hoseMass valvePosition outletFlow outletEnthalpy outletFraction outletMass outletTracer outletEnergy mechanicalExchange".split()
DOSING = "bufferMass hoseMass cupMass storedMass storedTracer storedEnergy valvePosition nozzleFlow nozzleFraction nozzleEnthalpy nozzleDensity outletMass outletTracer outletEnergy inletMass inletTracer inletEnergy mechanicalExchange receivingInletPressure receivingInletEnthalpy".split()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    p.add_argument("--case", choices=("normal", "receiver_blocked"), required=True)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--fixture", choices=("CPSFiniteFeedReference", "CPSFiniteFeedReferenceV2"), default="CPSFiniteFeedReference")
    p.add_argument("--prefix", choices=("", "plant."), default="")
    a = p.parse_args()
    if a.output.exists():
        raise ValueError("Preserve original readbacks")
    reader_hash = sha(Path(__file__))
    plan = json.loads(a.plan.read_text())
    build = json.loads((a.build / "manifest.json").read_text())
    artifact = a.build / build["artifact"]
    checks = {"successful_native_build_and_run": build["passed"],
              "model_matches_case": build["model"] == a.fixture + "." + ("Normal" if a.case == "normal" else "Blocked"),
              "fixture_path_mapping_matches": (a.fixture == "CPSFiniteFeedReferenceV2") == (a.prefix == "plant."),
              "artifact_hash_matches": sha(artifact) == build["artifact_sha256"],
              "base_source_matches": sha(a.build / "CPSProcess.mo") == build["source_sha256"],
              "extra_source_snapshots_match": all(sha(a.build / n) == h for n, h in build["extra_source_sha256"].items()),
              "finite_positive_samples": True, "monotonic_dense_clock": True, "actual_frozen_commands": True}
    needed = {"time", "sourceA", "sourceB", "commandA", "commandB"}
    needed |= {f"{L}.{g}.{f}" for L in ("A", "B") for g, fields in (("source", SOURCE), ("dosing", DOSING)) for f in fields}
    needed |= {f"{L}.{f}" for L in ("A", "B") for f in ("source.receiver.ports[1].p", "dosing.hydraulic.upstream.ports[1].p", "dosing.hydraulic.upstream.ports[1].m_flow")}
    maximum = {k: [0., 0., 0.] for k in ("source", "interface", "combined")}
    pressure = flow = enthalpy = 0.
    previous = None
    initial = final = None
    count = 0
    with artifact.open(newline="") as stream:
        reader = csv.DictReader(stream)
        mapping = {name: (a.prefix + name if name != "time" else name) for name in needed}
        missing = sorted(set(mapping.values()) - set(reader.fieldnames))
        checks["required_raw_columns_present"] = not missing
        if missing:
            report = {"passed": False, "checks": checks, "missing": missing, "scope": "Native reference inconclusive: missing raw observations"}
            a.output.write_text(json.dumps(report, indent=2) + "\n")
            raise SystemExit(1)
        for raw in reader:
            row = {name: float(raw[mapping[name]]) for name in needed}
            t = row["time"]
            checks["finite_positive_samples"] &= all(math.isfinite(v) for v in row.values())
            checks["monotonic_dense_clock"] &= previous is None or -1e-9 <= t - previous <= .100001
            previous = t
            if initial is None:
                initial = row
            profile = plan["cases"][a.case]
            for prefix, key in (("source", "source_open_interval_s"), ("command", "dosing_open_interval_s")):
                lo, hi = profile[key]
                allowed = {0., 1.} if any(abs(t - edge) < 1e-8 for edge in (lo, hi)) else {float(lo <= t < hi)}
                checks["actual_frozen_commands"] &= all(row[prefix + L] in allowed for L in ("A", "B"))
            for L in ("A", "B"):
                s = {f: row[f"{L}.source.{f}"] for f in SOURCE}
                d = {f: row[f"{L}.dosing.{f}"] for f in DOSING}
                checks["finite_positive_samples"] &= min(s["stockMass"], s["hoseMass"], d["bufferMass"], d["hoseMass"], d["cupMass"]) > 0
                for j, (stored, exported, received) in enumerate((("storedMass", "outletMass", "inletMass"), ("storedTracer", "outletTracer", "inletTracer"), ("storedEnergy", "outletEnergy", "inletEnergy"))):
                    source_work = s["mechanicalExchange"] - initial[f"{L}.source.mechanicalExchange"] if j == 2 else 0.
                    dosing_work = d["mechanicalExchange"] - initial[f"{L}.dosing.mechanicalExchange"] if j == 2 else 0.
                    source = s[stored] + s[exported] - initial[f"{L}.source.{stored}"] - initial[f"{L}.source.{exported}"] - source_work
                    interface = s[exported] - initial[f"{L}.source.{exported}"] - d[received] + initial[f"{L}.dosing.{received}"]
                    combined = s[stored] + d[stored] + d[exported] - initial[f"{L}.source.{stored}"] - initial[f"{L}.dosing.{stored}"] - initial[f"{L}.dosing.{exported}"] - source_work - dosing_work
                    for key, value in (("source", source), ("interface", interface), ("combined", combined)):
                        maximum[key][j] = max(maximum[key][j], abs(value))
                pressure = max(pressure, abs(row[f"{L}.source.receiver.ports[1].p"] - row[f"{L}.dosing.hydraulic.upstream.ports[1].p"]))
                flow = max(flow, abs(s["outletFlow"] + row[f"{L}.dosing.hydraulic.upstream.ports[1].m_flow"]))
                if s["outletFlow"] > 1e-8:
                    enthalpy = max(enthalpy, abs(s["outletEnthalpy"] - d["receivingInletEnthalpy"]))
            final = row
            count += 1
    tolerances = [plan["mass_residual_tolerance_kg"], plan["tracer_residual_tolerance_kg"], plan["energy_residual_tolerance_J"]]
    interface_limits = [plan["maximum_interface_mass_difference_kg"], plan["maximum_interface_tracer_difference_kg"], plan["maximum_interface_energy_difference_J"]]
    checks.update(full_frozen_horizon=initial is not None and initial["time"] == 0 and abs(final["time"] - plan["end_s"]) < 1e-8,
                  source_conservation=all(v <= t for v, t in zip(maximum["source"], tolerances)),
                  source_debit_equals_credit=all(v <= t for v, t in zip(maximum["interface"], interface_limits)),
                  combined_conservation=all(v <= t for v, t in zip(maximum["combined"], tolerances)),
                  actual_pressure_interface=pressure <= plan["maximum_interface_pressure_difference_Pa"],
                  actual_mass_flow_interface=flow <= plan["maximum_interface_flow_difference_kg_s"],
                  actual_enthalpy_interface=enthalpy <= plan["maximum_interface_enthalpy_difference_J_kg"],
                  actual_source_transfer=final is not None and all(final[f"{L}.source.outletMass"] > plan["minimum_actual_source_transfer_kg"] for L in ("A", "B")),
                  reader_unchanged=reader_hash == sha(Path(__file__)))
    report = {"passed": all(checks.values()), "scope": "Full native reference at output samples, conservation/commands/interface ONLY; not full FMI matrix, equivalence, upstream recipe or whole testbed qualification",
              "whole_testbed_qualified": False, "checks": checks, "case": a.case, "fixture": a.fixture, "raw_prefix": a.prefix, "sample_count": count,
              "end_s": final["time"] if final else None, "maximum_residuals_kg_kg_J": maximum,
              "maximum_interface_errors_Pa_kg_s_J_kg": [pressure, flow, enthalpy],
              "source_delivered_kg": {L: final[f"{L}.source.outletMass"] for L in ("A", "B")},
              "dosing_delivered_kg": {L: final[f"{L}.dosing.outletMass"] for L in ("A", "B")},
              "reader_source_sha256": reader_hash, "native_artifact_sha256": build["artifact_sha256"], "plan_sha256": sha(a.plan)}
    a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()

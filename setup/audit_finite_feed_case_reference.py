"""A completed individual FMI case versus a complete native reference, not a matrix verdict."""
import argparse
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("matrix", type=Path)
    p.add_argument("--case", choices=("normal", "receiver_blocked"), required=True)
    p.add_argument("--dt", type=float, required=True)
    p.add_argument("--native-build", type=Path, required=True)
    p.add_argument("--native-readback", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    (a.output / "executed_reader.py").write_bytes(Path(__file__).read_bytes())
    dependency = Path(__file__).with_name("audit_finite_feed.py")
    saved = a.output / "frozen_balance_reader.py"
    saved.write_bytes(dependency.read_bytes())
    spec = importlib.util.spec_from_file_location("frozen_finite_feed_balance", saved)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    manifest_bytes = (a.matrix / "manifest.json").read_bytes()
    (a.output / "producer_manifest_snapshot.json").write_bytes(manifest_bytes)
    manifest = json.loads(manifest_bytes)
    record = next(r for r in manifest["runs"] if r["case"] == a.case and r["dt"] == a.dt)
    if not record["completed"]:
        raise ValueError("A completed full individual case is required")
    sources_match = all(sha(a.matrix / "source" / path) == h for path, h in manifest["source_sha256"].items())
    assessment = module.audit_run(a.matrix, record, manifest["plan"])
    native = json.loads(a.native_readback.read_text())
    build = json.loads((a.native_build / "manifest.json").read_text())
    artifact = a.native_build / build["artifact"]
    if not native["passed"] or native["case"] != a.case or native["fixture"] != "CPSFiniteFeedReferenceV2" or sha(artifact) != native["native_artifact_sha256"]:
        raise ValueError("Matching complete corrected native reference required")
    if sha(a.native_readback.parent / "reader.py") != native["reader_source_sha256"]:
        raise ValueError("Native executed reader hash differs")
    counters = ("outletMass", "outletTracer", "outletEnergy")
    times = {}
    with artifact.open(newline="") as stream:
        for row in csv.DictReader(stream):
            t = float(row["time"])
            tick = round(t * 10)
            if abs(t - tick / 10) < 1e-8:
                times[tick] = {L: {group: [float(row[f"plant.{L}.{group}.{n}"]) for n in counters]
                                  for group in ("source", "dosing")} for L in ("A", "B")}
    maximum = {group: [0., 0., 0.] for group in ("source", "dosing")}
    sampled = 0
    with gzip.open(a.matrix / record["directory"] / "trace.jsonl.gz", "rt") as stream:
        for line in stream:
            snapshot = json.loads(line)["snapshot"]
            tick = round(snapshot["time"] * 10)
            if abs(snapshot["time"] - tick / 10) > 1e-7:
                continue
            if tick not in times:
                raise ValueError("Native reference missing common observation time")
            for L in ("A", "B"):
                for group in maximum:
                    for j, field in enumerate(counters):
                        maximum[group][j] = max(maximum[group][j], abs(snapshot[L][group][field] - times[tick][L][group][j]))
            sampled += 1
    limits = manifest["plan"]["maximum_reference_counter_differences_kg_kg_J"]
    checks = {"full_individual_physical_case_passes": assessment["passed"], "producer_snapshots_match": sources_match,
              "all_common_full_horizon_samples": sampled == round(manifest["plan"]["end_s"] * 10),
              "source_reference_counters": all(v <= t for v, t in zip(maximum["source"], limits)),
              "dosing_reference_counters": all(v <= t for v, t in zip(maximum["dosing"], limits)),
              "frozen_balance_reader_unchanged": sha(saved) == sha(dependency)}
    result = {"passed": all(checks.values()), "qualification_scope": "single_completed_FMI_case_and_native_reference_only",
              "matrix_qualified": False, "whole_testbed_qualified": False, "case": a.case, "dt": a.dt,
              "checks": checks, "physical_case": assessment, "maximum_counter_reference_errors_kg_kg_J": maximum,
              "common_samples": sampled, "producer_manifest_snapshot_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
              "native_reference_readback_sha256": sha(a.native_readback), "reader_source_sha256": sha(Path(__file__)),
              "balance_reader_source_sha256": sha(saved)}
    (a.output / "readback.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()

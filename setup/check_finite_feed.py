"""Record fresh finite-source/dosing runs. Independent audit owns the verdict."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import time
import traceback

from sim.materialflow.finite_feed import FiniteFeedDosing

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--fmu", type=Path, required=True)
    p.add_argument("--build-manifest", type=Path, required=True)
    p.add_argument("--plan", type=Path, default=Path("configs/design/finite_feed_dosing_v1.json"))
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    plan = json.loads(a.plan.read_text())
    build = json.loads(a.build_manifest.read_text())
    if not build["passed"] or build["model"] != plan["model"] or build["artifact_sha256"] != digest(a.fmu):
        raise ValueError("Matching compiled finite-feed model required")
    sources = [Path(__file__), ROOT / "sim/materialflow/finite_feed.py", ROOT / "sim/materialflow/wet_worker.py",
               ROOT / "sim/processnet/model_exchange.py", ROOT / "sim/processnet/fmi.py",
               ROOT / "sim/processnet/state_domains.py", ROOT / plan["source"], a.plan, a.build_manifest]
    sources += [ROOT / path for path in plan["dependencies"]]
    hashes = {}
    for source in sources:
        relative = source.resolve().relative_to(ROOT).as_posix()
        hashes[relative] = digest(source)
        destination = a.output / "source" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
    for source in (ROOT / plan["source"], *(ROOT / s for s in plan["dependencies"][1:])):
        if build["extra_source_sha256"].get(source.name) != digest(source):
            raise ValueError("Compiled extra source differs from executing source snapshot")
    if build["source_sha256"] != digest(ROOT / plan["dependencies"][0]):
        raise ValueError("Compiled base source differs")
    manifest = {"plan": plan, "source_sha256": hashes, "fmu_sha256": digest(a.fmu),
                "scope": plan["scope"], "whole_testbed_qualified": False, "runs": []}
    (a.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for case, profile in plan["cases"].items():
        for dt in plan["communication_steps_s"]:
            label = f"{case}_{dt}"
            out = a.output / label
            out.mkdir(exist_ok=False)
            started = time.monotonic()
            owner = None
            result = {"case": case, "dt": dt, "completed": False}
            try:
                owner = FiniteFeedDosing(a.fmu, manifest["fmu_sha256"], dt)
                (out / "initial.json").write_text(json.dumps(owner.initial, indent=2) + "\n")
                ticks = round(plan["end_s"] / dt)
                if abs(ticks * dt - plan["end_s"]) > 1e-8:
                    raise ValueError("Horizon does not align with communication clock")
                with gzip.open(out / "trace.jsonl.gz", "xt", encoding="utf-8") as stream:
                    for tick in range(ticks):
                        if time.monotonic() - started > plan["maximum_wall_s_per_case"]:
                            raise TimeoutError("Frozen finite-feed wall budget exhausted")
                        now = tick * dt
                        src = float(profile["source_open_interval_s"][0] <= now < profile["source_open_interval_s"][1])
                        dst = float(profile["dosing_open_interval_s"][0] <= now < profile["dosing_open_interval_s"][1])
                        snapshot = owner.step({"A": src, "B": src}, {"A": dst, "B": dst})
                        stream.write(json.dumps({"tick": tick + 1, "source_command": src, "dosing_command": dst,
                                                 "snapshot": snapshot}, allow_nan=False) + "\n")
                result.update(completed=True, final=snapshot, samples=ticks)
            except Exception as exc:
                result.update(error=repr(exc), traceback=traceback.format_exc())
            finally:
                if owner:
                    owner.close()
                result["wall_s"] = time.monotonic() - started
                (out / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
                result["trace_sha256"] = digest(out / "trace.jsonl.gz") if (out / "trace.jsonl.gz").exists() else None
                manifest["runs"].append({"directory": label, **result})
                (a.output / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
                print(json.dumps({"case": case, "dt": dt, "completed": result["completed"],
                                  "error": result.get("error"), "wall_s": result["wall_s"]}), flush=True)
    raise SystemExit(0 if all(r["completed"] for r in manifest["runs"]) else 1)


if __name__ == "__main__":
    main()

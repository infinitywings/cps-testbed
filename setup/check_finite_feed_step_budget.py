"""Fresh numerical work-budget study; prior running producers stay unchanged."""
import argparse
import ctypes
import gzip
import json
import multiprocessing
import os
from pathlib import Path
import sys
import time
import traceback

from setup.check_finite_feed import ROOT, digest
from sim.materialflow.finite_feed_step_budget import StepBudgetFiniteFeed, validate_step_budget


def worker(output, manifest, case, dt, fmu):
    out = Path(output)
    owner = None
    started = time.monotonic()
    result = {"case": case, "dt": dt, "completed": False}
    with (out / "native.log").open("w", encoding="utf-8") as log:
        sys.stdout.flush()
        sys.stderr.flush()
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
        try:
            for relative, expected in manifest["source_sha256"].items():
                if digest(ROOT / relative) != expected:
                    raise ValueError("Worker source changed after snapshot: " + relative)
            plan = manifest["plan"]
            profile = plan["cases"][case]
            owner = StepBudgetFiniteFeed(fmu, manifest["fmu_sha256"], dt,
                                     max_internal_steps=plan["maximum_internal_steps_per_cvode_call"],
                                     backend=plan.get("fmi_backend", "me"), tolerance=plan.get("solver_tolerance", 1e-10))
            (out / "initial.json").write_text(json.dumps(owner.initial, indent=2) + "\n")
            ticks = round(plan["end_s"] / dt)
            if abs(ticks * dt - plan["end_s"]) > 1e-8:
                raise ValueError("Horizon not on communication clock")
            with gzip.open(out / "trace.jsonl.gz", "xt", encoding="utf-8") as stream:
                for tick in range(ticks):
                    now = tick * dt
                    src = float(profile["source_open_interval_s"][0] <= now < profile["source_open_interval_s"][1])
                    dst = float(profile["dosing_open_interval_s"][0] <= now < profile["dosing_open_interval_s"][1])
                    snapshot = owner.step({"A": src, "B": src}, {"A": dst, "B": dst})
                    stream.write(json.dumps({"tick": tick + 1, "source_command": src,
                                             "dosing_command": dst, "snapshot": snapshot}, allow_nan=False) + "\n")
                    if tick % 100 == 0:
                        (out / "progress.json").write_text(json.dumps({"sim_s": snapshot["time"], "samples": tick + 1}) + "\n")
            result.update(completed=True, final=snapshot, samples=ticks)
        except Exception as exc:
            result.update(error=repr(exc), traceback=traceback.format_exc())
            traceback.print_exc()
        finally:
            if owner:
                owner.close()
            result["wall_s"] = time.monotonic() - started
            (out / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
            sys.stdout.flush()
            sys.stderr.flush()
            ctypes.CDLL(None).fflush(None)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--fmu", type=Path, required=True)
    p.add_argument("--build-manifest", type=Path, required=True)
    p.add_argument("--plan", type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    plan = json.loads(a.plan.read_text())
    build = json.loads(a.build_manifest.read_text())
    validate_step_budget(plan["maximum_internal_steps_per_cvode_call"])
    if plan.get("fmi_backend") != "me":
        raise ValueError("This fresh study requires the declared Model Exchange backend")
    if not build["passed"] or build["model"] != plan["model"] or build["artifact_sha256"] != digest(a.fmu):
        raise ValueError("Matching compiled finite-feed model required")
    if build["export_mode"] != "FMI2-" + plan.get("fmi_backend", "me"):
        raise ValueError("Compiled FMI interface differs from the declared numerical backend")
    sources = [Path(__file__), ROOT / "setup/check_finite_feed.py", ROOT / "sim/materialflow/finite_feed_step_budget.py", ROOT / "sim/materialflow/finite_feed.py",
               ROOT / "sim/materialflow/wet_worker.py", ROOT / "sim/processnet/model_exchange.py",
               ROOT / "sim/processnet/fmi.py", ROOT / "sim/processnet/state_domains.py", ROOT / plan["source"],
               a.plan, a.build_manifest, *(ROOT / s for s in plan["dependencies"])]
    hashes = {}
    for source in sources:
        relative = source.resolve().relative_to(ROOT).as_posix()
        hashes[relative] = digest(source)
        target = a.output / "source" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    for source in (ROOT / plan["source"], *(ROOT / s for s in plan["dependencies"][1:])):
        if build["extra_source_sha256"].get(source.name) != digest(source):
            raise ValueError("Compiled source differs from snapshot")
    if build["source_sha256"] != digest(ROOT / plan["dependencies"][0]):
        raise ValueError("Compiled base source differs")
    manifest = {"plan": plan, "source_sha256": hashes, "fmu_sha256": digest(a.fmu),
                "scope": plan["scope"], "whole_testbed_qualified": False,
                "budget_enforcement": "Dedicated owned child per case; parent enforces wall limit even inside FMI", "runs": []}
    manifest_path = a.output / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    context = multiprocessing.get_context("spawn")
    for case in plan["cases"]:
        for dt in plan["communication_steps_s"]:
            label = f"{case}_{dt}"
            out = a.output / label
            out.mkdir(exist_ok=False)
            process = context.Process(target=worker, args=(str(out), manifest, case, dt, str(a.fmu)))
            started = time.monotonic()
            process.start()
            process.join(plan["maximum_wall_s_per_case"])
            expired = process.is_alive()
            if expired:
                process.terminate()
                process.join(10)
                if process.is_alive():
                    process.kill()
                    process.join(10)
            if process.is_alive():
                raise RuntimeError("Owned candidate child did not stop; do not launch another")
            result_file = "result.json"
            if expired or not (out / result_file).is_file():
                result_file = "external_stop_result.json"
                result = {"case": case, "dt": dt, "completed": False,
                          "error": "predeclared_case_wall_budget_exceeded" if expired else "worker_exited_without_result",
                          "child_pid": process.pid, "child_exitcode": process.exitcode,
                          "wall_s": time.monotonic() - started, "primary_data_may_be_partial": True}
                (out / result_file).write_text(json.dumps(result, indent=2) + "\n")
            else:
                result = json.loads((out / result_file).read_text())
            record = {"directory": label, "result_file": result_file, **result,
                      "trace_sha256": digest(out / "trace.jsonl.gz") if (out / "trace.jsonl.gz").exists() else None}
            manifest["runs"].append(record)
            manifest_path.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
            print(json.dumps({k: record.get(k) for k in ("case", "dt", "completed", "error", "wall_s")}), flush=True)
    raise SystemExit(0 if all(r["completed"] for r in manifest["runs"]) else 1)


if __name__ == "__main__":
    main()

"""Read-only callback timing on a fresh trajectory; never changes RHS or states."""
import argparse
import ctypes
import json
import multiprocessing
import os
from pathlib import Path
import sys
import time
import traceback

from sim.materialflow.finite_feed import FiniteFeedDosing
from setup.check_finite_feed import digest


def worker(folder, fmu, plan):
    out = Path(folder)
    owner = None
    started = time.monotonic()
    result = {"completed": False, "scope": "Fresh same-physics solver diagnostic only; not qualification"}
    with (out / "native.log").open("w") as native, (out / "callbacks.jsonl").open("x", buffering=1) as log:
        sys.stdout.flush()
        sys.stderr.flush()
        os.dup2(native.fileno(), 1)
        os.dup2(native.fileno(), 2)
        try:
            owner = FiniteFeedDosing(fmu, digest(Path(fmu)), .1)
            solver = owner.model.solver
            counters = {"rhs": 0, "roots": 0, "rhs_wall_s": 0., "roots_wall_s": 0., "trial_time": 0.}
            (out / "initial.json").write_text(json.dumps(owner.initial, indent=2) + "\n")
            last_log = [0.]
            def record():
                now = time.monotonic()
                if now - last_log[0] >= 1.:
                    log.write(json.dumps({"wall_s": now - started, "last_communication_time": owner.model.time,
                                          "solver_events": owner.model.events, **counters}) + "\n")
                    last_log[0] = now
            original_time, original_dx, original_z = solver.set_time, solver.get_dx, solver.get_z
            def set_time(t):
                counters["trial_time"] = float(t)
                return original_time(t)
            def get_dx(*args):
                begin = time.monotonic()
                value = original_dx(*args)
                counters["rhs"] += 1
                counters["rhs_wall_s"] += time.monotonic() - begin
                record()
                return value
            def get_z(*args):
                begin = time.monotonic()
                value = original_z(*args)
                counters["roots"] += 1
                counters["roots_wall_s"] += time.monotonic() - begin
                record()
                return value
            solver.set_time, solver.get_dx, solver.get_z = set_time, get_dx, get_z
            for tick in range(round(plan["end_s"] / .1)):
                now = tick * .1
                profile = plan["cases"]["normal"]
                src = float(profile["source_open_interval_s"][0] <= now < profile["source_open_interval_s"][1])
                dst = float(profile["dosing_open_interval_s"][0] <= now < profile["dosing_open_interval_s"][1])
                current = owner.step({"A": src, "B": src}, {"A": dst, "B": dst})
            result.update(completed=True, final=current)
        except Exception as exc:
            result.update(error=repr(exc), traceback=traceback.format_exc())
        finally:
            if owner:
                owner.close()
            result["wall_s"] = time.monotonic() - started
            (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
            sys.stdout.flush()
            sys.stderr.flush()
            ctypes.CDLL(None).fflush(None)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--fmu", type=Path, required=True)
    p.add_argument("--plan", type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    plan = json.loads(a.plan.read_text())
    manifest = {"scope": "Read-only callback-timing diagnostic, separate from qualification",
                "fmu_sha256": digest(a.fmu), "plan_sha256": digest(a.plan), "diagnostic_source_sha256": digest(Path(__file__)),
                "physics_or_command_changes": False, "timeout_s": plan["maximum_wall_s_per_case"]}
    (a.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (a.output / "executed_diagnostic.py").write_bytes(Path(__file__).read_bytes())
    process = multiprocessing.get_context("spawn").Process(target=worker, args=(str(a.output), str(a.fmu), plan))
    process.start()
    process.join(plan["maximum_wall_s_per_case"])
    if process.is_alive():
        process.terminate()
        process.join(10)
        if process.is_alive():
            process.kill()
            process.join(10)
        (a.output / "external_stop.json").write_text(json.dumps({"reason": "predeclared_wall_budget", "child_pid": process.pid,
                                                                 "child_exitcode": process.exitcode, "qualified": False}) + "\n")
    print(json.dumps({"child_exitcode": process.exitcode, "diagnostic_only": True}), flush=True)


if __name__ == "__main__":
    main()

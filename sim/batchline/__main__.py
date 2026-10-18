"""Run a nominal line, preserving every new experiment in its own directory."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time

from .plant import BatchLine, PROFILES
from .spec import ROOT, DEFAULT


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def execute(directory, stage="S2", seed=0, profile="nominal", hours=2.0, overrides=None, options=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    source = list((ROOT / "sim/batchline").glob("*.py")) + [DEFAULT, ROOT / "docs/scenarios/BATCHLINE_SPEC.md", ROOT / "configs/scenarios/batchline_io.csv"]
    hashes = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in source}
    manifest = {"stage": stage, "seed": seed, "profile": profile, "hours": hours, "overrides": overrides or {},
                "options": options or {}, "source_hashes": hashes, "python": platform.python_version(),
                "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "scope": "nominal software engineering validation, not detector/attack/hardware certification"}
    save_json(directory / "manifest.json", manifest)
    for path in source:
        target = directory / "source" / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    started = time.perf_counter()
    line = BatchLine(stage, seed, profile, overrides, options)
    save_json(directory / "resolved_spec.json", line.spec)
    save_json(directory / "resolved_options.json", {**line.options, "pump_wear": line.wear.tolist(), "ambient_phase": line.ambient_phase})
    try:
        line.run(hours * 3600)
        line._flush_stream()
        summary = line.summary()
        summary["wall_seconds"] = time.perf_counter() - started
        save_json(directory / "summary.json", summary)
    except Exception as exc:
        save_json(directory / "failure.json", {"error": repr(exc), "time_s": line.time})
        raise
    finally:
        with (directory / "telemetry.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(line.trace[0]))
            writer.writeheader()
            writer.writerows(line.trace)
        for name, rows in (("products", line.products), ("events", line.events), ("transitions", line.controller.transitions), ("accounting", line.accounting)):
            with (directory / f"{name}.jsonl").open("w", encoding="utf-8") as stream:
                for row in rows:
                    stream.write(json.dumps(row, allow_nan=False) + "\n")
        save_json(directory / "final_inventory.json", line.inv.x.tolist())
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["S1", "S2"], default="S2")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--profile", choices=list(PROFILES), default="nominal")
    parser.add_argument("--hours", type=float, default=2)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = execute(args.output, args.stage, args.seed, args.profile, args.hours)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

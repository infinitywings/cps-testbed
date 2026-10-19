"""Record a fresh whole-plant run, including resolved assumptions and source hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from .plant import WholePlant, ROOT


def save(plant, output):
    (output / "summary.json").write_text(json.dumps(plant.summary(), indent=2), encoding="utf-8")
    physical = {"lines": {line.name: {"inventory": line.inv.x.tolist(), "lineage": line.inv.lineage} for line in plant.lines},
                "hot_mass_kg": plant.spec["utilities"]["hot_mass_kg"], "cold_mass_kg": plant.spec["utilities"]["cold_mass_kg"],
                "hot_energy_j": plant.hot_energy, "cold_energy_j": plant.cold_energy, "water_kg": plant.water_mass,
                "water_c": plant.spec["water"]["temperature_c"], "cp": plant.cp,
                "queue_ids": list(plant.downstream.queue), "active_job": plant.downstream.active}
    if getattr(plant, "cip", None) is not None:
        physical["cip"] = plant.cip.physical_state()
        with (output / "cip_cycles.jsonl").open("w") as stream:
            for row in plant.cip.cycles: stream.write(json.dumps(row) + "\n")
    (output / "final_physical_state.json").write_text(json.dumps(physical, indent=2))
    for name, rows in (("trace", plant.trace), ("events", plant.events), ("jobs", plant.downstream.completed)):
        with (output / (name + ".jsonl")).open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row) + "\n")
    with (output / "items.jsonl").open("w", encoding="utf-8") as stream:
        for item in plant.downstream.items.values():
            stream.write(json.dumps({**item, "packet": item["packet"].tolist()}) + "\n")
    for line in plant.lines:
        (output / f"{line.name}_transitions.json").write_text(json.dumps(line.controller.transitions, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hours", type=float, default=2)
    parser.add_argument("--seed", type=int, default=100)
    parser.add_argument("--case", choices=["nominal", "capacity", "line_A_off", "heat_half", "cold_half", "robot_pause"], default="nominal")
    parser.add_argument("--dt", type=float, default=.1)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    options, overrides = {}, {}
    if args.case == "capacity": options["saturation"] = True
    if args.case == "line_A_off": options["disabled_lines"] = ["A"]
    if args.case == "heat_half": overrides = {"utilities": {"heater_w": 4500.0}}
    if args.case == "cold_half": overrides = {"utilities": {"chiller_w": 1500.0}}
    if args.case == "robot_pause": options["robot_stops"] = [[14400.0, 19800.0]]
    config = json.loads((ROOT / "configs/scenarios/plantwide_runtime_v1.json").read_text())
    config["plant_dt_s"] = args.dt
    plant = WholePlant(args.seed, config=config, overrides=overrides, options=options)
    paths = list((ROOT / "sim/plantwide").glob("*.py")) + list((ROOT / "sim/batchline").glob("*.py")) + [ROOT / "configs/scenarios/plantwide_runtime_v1.json", ROOT / "configs/scenarios/batchline_v1.json"]
    manifest = {"case": args.case, "seed": args.seed, "hours": args.hours, "resolved_config": plant.spec, "resolved_options": plant.options,
                "git_base": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "source_hashes": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    for path in paths:
        target = output / "source" / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    start = time.monotonic()
    try:
        plant.run(args.hours * 3600)
        save(plant, output)
    except Exception as exc:
        (output / "failure.json").write_text(json.dumps({"error": repr(exc), "time_s": plant.time}))
        raise
    report = plant.summary()
    report["wall_seconds"] = time.monotonic() - start
    print(json.dumps(report, indent=2))


if __name__ == "__main__": main()

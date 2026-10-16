"""Read-only verification of recorded runs, without loading detector models.

    .venv/Scripts/python.exe setup/verify_runner_outputs.py outputs/unified_runner/minmax_ga ...
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.contracts import ActionPlan, Segment
from sim.runner.policy import SignalPolicy
from sim.runner.calibration import alarm_statistics


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s.strip()]


def verify(directory):
    directory = Path(directory)
    manifest, report = read(directory / "manifest.json"), read(directory / "report.json")
    config, budget = manifest["config"], read(directory / "budget.json")
    assert manifest["status"] == report["status"] == "complete"
    candidates, feedback = jsonl(directory / "candidates.jsonl"), jsonl(directory / "feedback.jsonl")
    rows, events = jsonl(directory / "episodes.jsonl"), jsonl(directory / "events.jsonl")
    selected = read(directory / "selection.json")
    assert len(candidates) == len(feedback)
    assert len(candidates) * len(config["data"]["search"]) == config["budget"]["search_plant_episodes"]
    assert budget["phases"]["search"]["plant_episodes"] == config["budget"]["search_plant_episodes"]
    assert sum(selected["restart_candidate_budgets"]) == len(candidates)
    policy = SignalPolicy(config["threat"]["params"], description=manifest["testbed"], objective=config["objective"])
    for candidate, item in zip(candidates, feedback):
        plan = ActionPlan(tuple(Segment(**s) for s in candidate["plan"]["segments"]))
        policy.validate_action(plan)
        assert plan.fingerprint == candidate["plan_sha256"]
        assert candidate["candidate_id"] == item["candidate_id"]
        allowed = set(policy.feedback_fields) - {"score"}
        if "score" in policy.feedback_fields: allowed.add("max_score")
        assert set(item["values"]) <= allowed
        for view in item["values"].get("observations", []):
            assert view["channels"] == config["threat"]["params"]["observations"]["search"]["channels"]
            assert len(view["times_s"]) <= config["threat"]["params"]["observations"]["search"]["history_samples"]
    if "objective" in policy.feedback_fields:
        index = max(range(len(feedback)), key=lambda i: feedback[i]["values"]["objective"])
    else:
        index = 0
    assert selected["candidate_id"] == candidates[index]["candidate_id"]
    assert selected["plan_sha256"] == candidates[index]["plan_sha256"] == report["selected_plan_sha256"]
    freeze = next(e["sequence"] for e in events if e["event"] == "selection_frozen")
    confirmation_start = next(e["sequence"] for e in events if e["event"] == "phase_batch_start" and e.get("phase") == "confirmation")
    assert freeze < confirmation_start
    confirmed = [r for r in rows if r["phase"] == "confirmation"]
    assert [r["plant_seed"] for r in confirmed] == config["data"]["confirmation"]
    assert not set(config["data"]["confirmation"]) & set(config["data"]["search"])
    assert len(confirmed) == budget["phases"]["confirmation"]["plant_episodes"]
    assert len([r for r in rows if r["phase"] == "search"]) == budget["phases"]["search"]["plant_episodes"]
    with np.load(directory / report["confirmation_trace"], allow_pickle=False) as arrays:
        keys = arrays["damage_names"].tolist()
        weights = np.array([manifest["testbed"]["damage_weights"].get(k, 0) for k in keys])
        cumulative = arrays["damage_cumulative_t0_included"] @ weights
        for i, row in enumerate(confirmed):
            start = row["evaluation_window_start_s"]
            stop = row["alarm_s"] if row["detected"] else manifest["testbed"]["episode_seconds"]
            np.testing.assert_allclose(row["d_pre"], cumulative[i, stop] - cumulative[i, start], atol=1e-10)
            np.testing.assert_allclose(row["d_total"], cumulative[i, -1] - cumulative[i, start], atol=1e-10)
        assert "raw_sensors" in arrays and "applied_commands" in arrays and "controller_inputs_si" in arrays
    with np.load(next((directory / "traces").glob("*_calibration.npz")), allow_pickle=False) as arrays:
        observed = alarm_statistics(arrays["scores"], report["calibration"]["threshold"], config["detector"]["params"]["sample_seconds"])
        assert observed["events_per_hour"] <= config["calibration"]["alarm_runs_per_hour"] + 1e-12
        assert observed["alarm_fraction"] <= config["calibration"]["max_alarm_fraction"] + 1e-12
    model = manifest["detector_artifact"]
    assert hashlib.sha256((directory / model["path"]).read_bytes()).hexdigest() == model["sha256"]
    with zipfile.ZipFile(directory / "source_snapshot.zip") as archive:
        assert archive.testzip() is None
        for filename, expected in manifest["source"]["files"].items():
            assert hashlib.sha256(archive.read(filename)).hexdigest() == expected
        assert all(not n.endswith('.env.local') for n in archive.namelist())
    return {"directory": str(directory), "verified": True, "detector": report["detector"], "tester": report["tester"],
        "search_episodes": budget["phases"]["search"]["plant_episodes"], "confirmation_episodes": len(confirmed),
        "knowledge_items_delivered": len(report["knowledge"]["items"]), "knowledge_items_consumed": report["consumed_knowledge_items"],
        "mean_d_pre": report["confirmation"]["mean_d_pre"], "mean_d_total": report["confirmation"]["mean_d_total"],
        "clean_budget_met": report["quality"]["clean_budget_met"], "wall_seconds": report["wall_seconds"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directories", nargs="+")
    parser.add_argument("--output")
    args = parser.parse_args()
    results = [verify(p) for p in args.directories]
    text = json.dumps({"runs": results, "all_verified": True}, indent=2)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__": main()

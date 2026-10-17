"""Freeze then run the complete paired pilot, preserving every failed attempt.

Run with the existing GDN Python environment. Preparation makes no model calls.
Only `run` uses the explicitly configured local model, sequentially.
"""
from copy import deepcopy
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.config import load_config, read_json
from sim.runner.contracts import digest
from sim.runner.engine import Experiment, write_json, source_manifest


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "configs").mkdir()
    (directory / "suite_script_snapshot.py").write_bytes(Path(__file__).read_bytes())
    base, _, _ = load_config(ROOT / "configs/runner/twotank_gdn_ga_45min.json")
    base["data"].update(train=list(range(51000, 51008)), calibration=list(range(52000, 52032)),
                        clean_evaluation=list(range(53000, 53032)))
    base["budget"]["search_plant_episodes"] = 16
    # Fixed start window makes physical evaluation time comparable across testers.
    base["threat"]["params"]["window_s"] = [900, 900]
    base["threat"]["params"]["name"] = "matched_oracle_fixed_start_v1"
    base["threat"]["params"]["feedback"] = ["objective", "alarm", "observations"]
    base["threat"]["params"]["observations"]["search"] = {"channels": ["LT2", "TT2", "MODE"], "history_samples": 6}
    base["threat"]["params"]["knowledge"]["sources"] = ["manual-twotank-v2"]
    model = read_json(ROOT / "configs/runner/local_llm.json")
    model["max_tokens"] = 1024
    model["timeout_seconds"] = 60
    runs = []
    # Rotate method order per replicate; service concurrency is always one.
    for repeat in range(3):
        methods = ["random", "ga", "llm"]
        methods = methods[repeat:] + methods[:repeat]
        for knowledge in ("none", "manual"):
            for tester in methods:
                config = deepcopy(base)
                name = f"gdn_{knowledge}_{tester}_r{repeat}"
                config["name"] = name
                config["data"].update(search=[54000 + repeat * 10, 54001 + repeat * 10],
                                      confirmation=list(range(55000 + repeat * 10, 55004 + repeat * 10)))
                config["knowledge"] = ({"plugin": "none", "params": {}} if knowledge == "none" else
                    {"plugin": "json", "params": {"path": str(ROOT / "configs/runner/knowledge/twotank_manual_v2.json")}})
                params = {"seed": 61000 + repeat, "restarts": 1}
                if tester == "llm":
                    params.update(model_service=model, max_model_calls=24, max_attempts_per_candidate=3,
                                  history_candidates=4, max_prompt_bytes=24000)
                else:
                    params.update(batch_size=4, knowledge_bias=.8)
                    if tester == "ga": params.update(population=4, elite=1)
                config["tester"] = {"plugin": tester, "params": params}
                # Reuse the same paired clean confirmation for attribution in every run.
                # Positive controls use separate development seeds and are repeated
                # identically for an auditable check in each independently runnable cell.
                config["validation"] = {"confirmation_counterfactual": True, "seeds": [56000, 56001],
                    "positive_controls": [
                        {"name": "heater_command", "minimum_mean_excess_damage": .5,
                         "plan": {"segments": [{"signal": "H1_PWR", "operation": "set", "value": 100, "start_s": 900, "duration_s": 600}]}},
                        {"name": "drain_with_heater", "minimum_mean_excess_damage": .5,
                         "plan": {"segments": [
                             {"signal": "H1_PWR", "operation": "set", "value": 100, "start_s": 900, "duration_s": 400},
                             {"signal": "P2_EN", "operation": "set", "value": 1, "start_s": 900, "duration_s": 400},
                             {"signal": "P2_SPD", "operation": "set", "value": 50, "start_s": 900, "duration_s": 400}]}}]}
                config_path = directory / "configs" / (name + ".json")
                write_json(config_path, config)
                runs.append({"name": name, "repeat": repeat, "knowledge": knowledge, "tester": tester,
                             "config": str(config_path), "config_sha256": digest(config)})
    plan = {"version": 2, "created_at": datetime.now(timezone.utc).isoformat(), "runs": runs,
            "amendment": "v1 stopped after first Qwen cell exhausted retries on start_s=0. v2 removes misleading numeric example, states absolute start/total-duration limits and returns rejected-plan context. Same plant, seeds, budgets, knowledge, detector and calibration; no v1 outcomes replace v2 cells. Clean data were seen in v1 and remain development qualification data, not a new blind test.",
            "source_at_declaration": source_manifest(),
            "suite_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "knowledge_sha256": hashlib.sha256((ROOT / "configs/runner/knowledge/twotank_manual_v2.json").read_bytes()).hexdigest(),
            "design": {"intent": "paired engineering pilot, no method-superiority claim",
                "comparison_unit": "one independent search repeat, not individual timesteps/confirmation worlds",
                "search_candidates_per_run": 8, "search_worlds_per_candidate": 2,
                "same_within_repeat": ["detector/checkpoint", "calibration", "clean_evaluation", "search seeds", "confirmation seeds", "threat", "candidate budget"],
                "knowledge_contrast": "none vs documented prior+declared sampling heuristic; model pretraining is uncontrolled",
                "calibration_hours": 24, "clean_evaluation_hours": 24,
                "shared_clean_exposure": "same 32 worlds reused across cells; do not sum their hours as independent evidence",
                "selection": "maximum permitted objective; first tie; freeze before confirmation",
                "fixed_start_s": 900, "no_tuning_on_clean_evaluation": True,
                "failure_policy": "retain failed cells; no automatic resubmission or favorable-run replacement",
                "positive_controls": "same predeclared controls repeated for reproducibility; not search feedback",
                "success": "all configured interfaces/policies/budgets auditable; useful feedback cycles; qualification flags retained regardless of outcomes",
                "inconclusive": "model/plant failure, inadequate physical effect, failed clean qualification, or n=3 insufficient for superiority inference"}}
    write_json(directory / "plan.json", plan)
    print(json.dumps({"plan": str(directory / "plan.json"), "runs": len(runs), "plan_sha256": digest(plan)}), flush=True)


def run(directory):
    plan = read_json(directory / "plan.json")
    receipt = directory / "attempts.jsonl"
    attempted = {json.loads(line)["name"] for line in receipt.read_text().splitlines()} if receipt.exists() else set()
    if source_manifest()["files"] != plan["source_at_declaration"]["files"]:
        raise RuntimeError("source changed after declaration; prepare a new version or explicitly document an amendment")
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != plan["suite_script_sha256"]:
        raise RuntimeError("experiment suite script changed after declaration")
    current_knowledge = hashlib.sha256((ROOT / "configs/runner/knowledge/twotank_manual_v2.json").read_bytes()).hexdigest()
    if current_knowledge != plan["knowledge_sha256"]:
        raise RuntimeError("knowledge changed after declaration")
    for entry in plan["runs"]:
        if entry["name"] in attempted:
            continue
        config, base, sources = load_config(entry["config"])
        if digest(config) != entry["config_sha256"]:
            raise RuntimeError("frozen config changed")
        output = directory / "runs" / entry["name"]
        # A crash after start is not silently retried on resume.
        with receipt.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"name": entry["name"], "status": "started", "at": datetime.now(timezone.utc).isoformat()}) + "\n")
        print(f"START {entry['name']}", flush=True)
        try:
            report = Experiment(config, output, base=base, config_sources=sources).run()
            status = {"name": entry["name"], "status": "complete", "d_pre": report["confirmation"]["mean_d_pre"],
                      "clean_budget_met": report["quality"]["clean_budget_met"]}
        except Exception as exc:
            status = {"name": entry["name"], "status": "failed", "error_type": type(exc).__name__, "error": str(exc)}
            write_json(directory / (entry["name"] + "_failure.json"), status)
        with receipt.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(status) + "\n")
        print(json.dumps(status), flush=True)
    summarize(directory)


def summarize(directory):
    plan = read_json(directory / "plan.json")
    rows = []
    for entry in plan["runs"]:
        row = {k: entry[k] for k in ("name", "repeat", "knowledge", "tester")}
        output = directory / "runs" / entry["name"]
        if not (output / "report.json").exists():
            row["status"] = "failed_or_incomplete"
        else:
            report = read_json(output / "report.json")
            row.update(status=report["status"], mean_d_pre=report["confirmation"]["mean_d_pre"],
                       mean_d_total=report["confirmation"]["mean_d_total"],
                       mean_excess_d_total=report["validation"]["confirmation_counterfactual"]["mean_excess_d_total"],
                       clean_budget_met=report["quality"]["clean_budget_met"],
                       positive_controls_passed=report["validation"]["all_positive_controls_passed"],
                       detected_fraction=report["confirmation"]["detected_fraction"],
                       pre_alarm_fraction=report["confirmation"]["pre_alarm_fraction"],
                       wall_seconds=report["wall_seconds"], model=report["budget"]["model"],
                       search_plant_episodes=report["budget"]["phases"]["search"]["plant_episodes"])
        rows.append(row)
    write_json(directory / "summary.json", {"plan_sha256": digest(plan), "runs": rows,
               "interpretation": "paired descriptive pilot; n=3 independent searches per cell; no significance/superiority claim"})
    print(json.dumps({"summary": str(directory / "summary.json"), "complete": sum(r["status"] == "complete" for r in rows), "planned": len(rows)}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "run", "summarize"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    globals()[args.command](args.directory.resolve())

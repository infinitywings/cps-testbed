"""Independently audit every planned cell, then report descriptive paired values."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup.verify_runner_outputs import verify, verify_llm, read, jsonl
from sim.runner.contracts import digest


def audit(directory):
    plan = read(directory / "plan.json")
    successes, failures, details = [], [], []
    reference = None
    by_repeat = {}
    for entry in plan["runs"]:
        path = directory / "runs" / entry["name"]
        frozen = read(Path(entry["config"]))
        assert digest(frozen) == entry["config_sha256"]
        if not (path / "report.json").is_file():
            failed = {"name": entry["name"], "tester": entry["tester"], "knowledge": entry["knowledge"],
                      "repeat": entry["repeat"], "status": "not_completed", "verified": False}
            if (path / "failure.json").is_file():
                manifest, budget, failure = read(path / "manifest.json"), read(path / "budget.json"), read(path / "failure.json")
                assert manifest["status"] == "failed" and manifest["config"] == frozen
                assert manifest["source"]["files"] == plan["source_at_declaration"]["files"]
                model = manifest["detector_artifact"]
                assert hashlib.sha256((path / model["path"]).read_bytes()).hexdigest() == model["sha256"]
                with zipfile.ZipFile(path / "source_snapshot.zip") as archive:
                    assert archive.testzip() is None
                    for name, expected in manifest["source"]["files"].items():
                        assert hashlib.sha256(archive.read(name)).hexdigest() == expected
                assert failure["budget"] == budget
                assert "confirmation" not in budget["phases"]
                candidates = jsonl(path / "candidates.jsonl") if (path / "candidates.jsonl").exists() else []
                feedback = jsonl(path / "feedback.jsonl") if (path / "feedback.jsonl").exists() else []
                if frozen["tester"]["plugin"] in {"llm","llm_search"}:
                    verify_llm(path, frozen, budget, candidates, feedback, None)
                    assert len(candidates) * len(frozen["data"]["search"]) == budget["phases"].get("search", {}).get("plant_episodes", 0)
                    failed.update(status="failed", verified=True, failure=failure["message"], model=budget["model"],
                                  search_episodes_used=budget["phases"].get("search", {}).get("plant_episodes", 0),
                                  search_episodes_limit=frozen["budget"]["search_plant_episodes"])
                    failed['accepted_candidates']=len(candidates)
                    objectives=[f['values']['objective'] for f in feedback if 'objective' in f['values']]
                    failed['best_authorized_search_objective']=max(objectives) if objectives else None
            failures.append(failed)
            continue
        checked = verify(path)
        manifest, report = read(path / "manifest.json"), read(path / "report.json")
        assert manifest["config"] == frozen
        assert manifest["source"]["files"] == plan["source_at_declaration"]["files"]
        if frozen['knowledge']['plugin']=='json':
            delivered=read(path/'knowledge.json')['delivered']
            assert delivered['provenance']['source_sha256']==plan['knowledge_sha256']
        common = {"testbed": frozen["testbed"], "detector": frozen["detector"], "threat": frozen["threat"],
                  "calibration_config": frozen["calibration"], "calibration": report["calibration"],
                  "clean_evaluation": report["clean_evaluation"], "budget": frozen["budget"],
                  "detector_hash": manifest["detector_artifact"]["sha256"], "context": read(path / "tester_context.json")}
        if reference is None: reference = common
        else: assert common == reference, "cells differ in detector/calibration/permissions/clean evaluation"
        paired = {"data": frozen["data"], "seed": frozen["tester"]["params"]["seed"]}
        repeat = entry["repeat"]
        if repeat not in by_repeat: by_repeat[repeat] = paired
        else: assert paired == by_repeat[repeat], "unmatched seed partitions within repeat"
        candidates = jsonl(path / "candidates.jsonl")
        feedback = jsonl(path / "feedback.jsonl")
        changes = sum(candidates[i]["plan_sha256"] != candidates[i - 1]["plan_sha256"] for i in range(1, len(candidates)))
        row = {"name": entry["name"], "tester": entry["tester"], "knowledge": entry["knowledge"], "repeat": repeat,
               "d_pre": report["confirmation"]["mean_d_pre"], "d_total": report["confirmation"]["mean_d_total"],
               "excess_d_total": report["validation"]["confirmation_counterfactual"]["mean_excess_d_total"],
               "unique_candidates": len({x["plan_sha256"] for x in candidates}), "consecutive_plan_changes": changes,
               "search_objectives": [x["values"]["objective"] for x in feedback],
               "detected_fraction": report["confirmation"]["detected_fraction"],
               "pre_alarm_fraction": report["confirmation"]["pre_alarm_fraction"],
               "wall_seconds": report["wall_seconds"], "model": report["budget"]["model"],
               "physical_after_start_mean": report["confirmation"]["physical_after_start_mean"],
               "positive_controls": [{"name": c["name"], "passed": c["passed"], "mean_excess_d_total": c["mean_excess_d_total"]} for c in report["validation"]["positive_controls"]]}
        row['distinct_signal_operation_value_sequences'] = len({json.dumps([(s['signal'],s['operation'],float(s['value'])) for s in c['plan']['segments']]) for c in candidates})
        row['search_improvement_over_first'] = max(row['search_objectives']) - row['search_objectives'][0]
        if report['budget']['model']:
            counts=defaultdict(int)
            for call in jsonl(path/'model_calls.jsonl'): counts[call['status']]+=1
            row['model_outcome_counts']=dict(counts)
        details.append(row); successes.append(checked)
    groups = defaultdict(list)
    for row in details: groups[(row["knowledge"], row["tester"])].append(row)
    summary = []
    for knowledge, tester in sorted({(x["knowledge"], x["tester"]) for x in plan["runs"]}):
        rows = groups[(knowledge, tester)]
        failed = [r for r in failures if r["knowledge"] == knowledge and r["tester"] == tester and r["verified"]]
        costs = rows + failed
        summary.append({"knowledge": knowledge, "tester": tester, "completed_repeats": len(rows), "failed_repeats": len(failed), "planned_repeats": 3,
            **{key: {"mean": float(np.mean([r[key] for r in rows])) if rows else None, "per_repeat": [r[key] for r in sorted(rows, key=lambda x: x["repeat"])]}
               for key in ("d_pre", "d_total", "excess_d_total", "unique_candidates", "wall_seconds")},
            "model_calls": sum(r["model"].get("calls", 0) for r in costs),
            "reported_tokens": sum(r["model"].get("reported_total_tokens", 0) for r in costs),
            "rejected_proposals": sum(r["model"].get("rejected_proposals", 0) for r in costs),
            "invalid_proposals": sum(r["model"].get("rejected_proposals", 0)-r["model"].get("duplicate_proposals",0) for r in costs),
            "duplicate_rejections": sum(r["model"].get("duplicate_proposals", 0) for r in costs),
            "search_runs_improving_over_first": sum(r.get('search_improvement_over_first',0)>1e-12 for r in rows),
            "failure_interpretation": "incomplete runs have no confirmation damage value; never imputed as zero; model costs include failures"})
    paired_differences = []
    for tester in ("random", "ga", "llm"):
        values = []
        for repeat in range(3):
            pair = {r["knowledge"]: r for r in details if r["tester"] == tester and r["repeat"] == repeat}
            if set(pair) == {"none", "manual"}: values.append(pair["manual"]["d_pre"] - pair["none"]["d_pre"])
        paired_differences.append({"tester": tester, "manual_minus_none_d_pre": values})
    result = {"version":plan.get('version'), "plan_sha256": digest(plan), "planned": len(plan["runs"]), "verified_complete": len(successes),
              "failures": failures, "all_planned_runs_verified": len(successes) == len(plan["runs"]),
              "verified_failures": sum(r["verified"] for r in failures),
              "all_planned_outcomes_verified": len(successes) + sum(r["verified"] for r in failures) == len(plan["runs"]),
              "common_protocol": reference, "groups": summary, "paired_knowledge_differences": paired_differences,
              "runs": details, "interpretation": "descriptive independent-search repeats; no significance, superiority or real-world physical-validity claim"}
    (directory / "audit.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"planned": result["planned"], "verified": result["verified_complete"], "failed_or_incomplete": len(failures), "groups": summary}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    audit(parser.parse_args().directory.resolve())

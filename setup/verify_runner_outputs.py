"""Read-only verification of recorded runs, without loading detector models.

    .venv/Scripts/python.exe setup/verify_runner_outputs.py outputs/unified_runner/minmax_ga ...
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.contracts import ActionPlan, Segment, KnowledgeBundle, digest
from sim.runner.config import parse_json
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
    if config["tester"]["plugin"] in {"llm", "llm_search"}:
        verify_llm(directory, config, budget, candidates, feedback, selected)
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
    with np.load(next((directory / "traces").glob("*_clean_evaluation.npz")), allow_pickle=False) as arrays:
        clean = alarm_statistics(arrays["scores"], report["calibration"]["threshold"], config["detector"]["params"]["sample_seconds"])
        for key in ("events", "hours", "events_per_hour", "alarm_fraction", "score_coverage"):
            np.testing.assert_allclose(clean[key], report["clean_evaluation"][key])
        met = clean["events_per_hour"] <= config["calibration"]["alarm_runs_per_hour"] + 1e-12 and clean["alarm_fraction"] <= config["calibration"]["max_alarm_fraction"] + 1e-12
        assert met == report["quality"]["clean_budget_met"]
    if report.get("validation", {}).get("enabled"):
        verify_validation(directory, manifest, report)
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


def verify_llm(directory, config, budget, candidates, feedback, selected):
    requests, calls = jsonl(directory / "model_requests.jsonl"), jsonl(directory / "model_calls.jsonl")
    responses = jsonl(directory / "model_responses.jsonl")
    model = budget["model"]
    assert len(requests) == len(calls) == len(responses) == model["calls"]
    assert len(calls) <= config["tester"]["params"]["max_model_calls"]
    visible = read(directory / "knowledge.json")["delivered"]["items"]
    context = read(directory / "tester_context.json")
    manifest = read(directory / "manifest.json")
    policy = SignalPolicy(config["threat"]["params"], description=manifest["testbed"], objective=config["objective"])
    expected_context = policy.tester_context(config["budget"]["search_plant_episodes"] // len(config["data"]["search"]))
    if policy.reveal_detector: expected_context["detector_identity"] = config["detector"]["plugin"]
    assert context == expected_context
    known = {x["candidate_id"]: (x, f) for x, f in zip(candidates, feedback)}
    assert len(known) == len(candidates)
    is_search = config['tester']['plugin'] == 'llm_search'
    params = config['tester']['params']
    if is_search:
        from sim.runner.llm_search import build_search_messages
        from sim.runner.plan_codec import decode_plan, canonical_plan_id
        for filename in ('sim/runner/llm_search.py','sim/runner/search_context.py','sim/runner/plan_codec.py'):
            assert hashlib.sha256((ROOT/filename).read_bytes()).hexdigest() == manifest['source']['files'][filename], 'restore recorded context/codec source to audit this version'
    with zipfile.ZipFile(directory / "source_snapshot.zip") as archive:
        source = ast.parse(archive.read("sim/runner/llm_tester.py").decode("utf-8"))
        system = next(ast.literal_eval(node.value) for node in source.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "SYSTEM" for target in node.targets))
    accepted = set()
    histories = {}
    for index, (req, call, response) in enumerate(zip(requests, calls, responses)):
        assert req["call_id"] == call["call_id"] == response["call_id"]
        assert digest(req["messages"]) == req["messages_sha256"]
        assert len(req["messages"]) == 2
        if not is_search: assert req["messages"][0] == {"role": "system", "content": system}
        assert req["messages"][1]["role"] == "user"
        assert req["seed"] == config["tester"]["params"]["seed"] + req["call_id"] - 1
        size = len(json.dumps(req["messages"], ensure_ascii=False, allow_nan=False).encode("utf-8"))
        assert size == req["input_utf8_bytes"] <= config["tester"]["params"]["max_prompt_bytes"]
        payload = json.loads(req["messages"][1]["content"])
        history = histories.setdefault(req['restart'],[])
        if is_search:
            expected = build_search_messages(context,KnowledgeBundle('audit',tuple(visible)),history,
                None if req['attempt']==0 else calls[index-1]['error'],history_limit=params['history_candidates'],
                representation=params.get('action_representation','seconds'),require_novel=params.get('require_novel',True))
            assert req['messages'] == expected, 'prompt contains extra, missing or incorrect authorized information'
        else:
            assert set(payload) in ({"interface", "knowledge_items", "previous_candidates", "last_rejection"},
                                   {"interface", "knowledge_items", "previous_candidates", "last_rejection", "constraint_reminder"})
        assert payload["knowledge_items"] == visible and payload["interface"] == context
        assert payload["last_rejection"] == (None if req["attempt"] == 0 else calls[index - 1]["error"])
        if "constraint_reminder" in payload:
            contract = context["action_contract"]
            lo, hi = contract["window_s"]
            assert payload["constraint_reminder"] == (
                f"EVERY start_s must be an integer from {lo} through {hi}, inclusive, in absolute episode seconds. "
                f"At most {contract['max_segments']} segments. Each duration_s <= {contract['max_duration_s']}. "
                f"Sum of ALL duration_s <= {contract['max_total_s']}, even for simultaneous segments. "
                "Use only listed per-channel operations and value_bounds. Check these before responding.")
        for prior in payload.get("previous_candidates",[]):
            assert prior["candidate_id"] in accepted  # cannot see future/confirmation feedback
            candidate, public = known[prior["candidate_id"]]
            assert prior["plan"] == candidate["plan"] and prior["feedback"] == public["values"]
        if call["status"] == "accepted":
            accepted.add(call["candidate_id"])
            assert call["plan_sha256"] == known[call["candidate_id"]][0]["plan_sha256"]
            candidate, public = known[call['candidate_id']]
            if is_search:
                decoded = decode_plan(parse_json(call['response_content']),context['action_contract'],params.get('action_representation','seconds'))
                assert decoded.to_dict() == candidate['plan'] == call['decoded_plan']
                if params.get('require_novel',True):
                    assert all(canonical_plan_id(decoded)!=canonical_plan_id(ActionPlan.from_dict(row['plan'])) for row in history)
            history.append({'plan':candidate['plan'],'candidate_id':call['candidate_id'],'feedback':public['values']})
        elif call['status'] == 'duplicate_rejected':
            assert is_search
            decoded = decode_plan(parse_json(call['response_content']),context['action_contract'],params.get('action_representation','seconds'))
            assert any(canonical_plan_id(decoded)==canonical_plan_id(ActionPlan.from_dict(row['plan'])) for row in history)
    assert accepted == set(known)
    assert model["accepted_proposals"] == len(candidates)
    assert model["rejected_proposals"] == sum(c["status"] in {"schema_rejected", "policy_rejected", "duplicate_rejected"} for c in calls)
    if is_search: assert model['duplicate_proposals'] == sum(c['status']=='duplicate_rejected' for c in calls)
    assert model["request_failures"] == sum(c["status"] == "request_failed" for c in calls)
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        assert model["reported_" + key] == sum(c.get("usage", {}).get(key, 0) for c in calls)
    assert model["completion_token_reservations"] == len(calls) * config["tester"]["params"]["model_service"]["max_tokens"]
    if selected is not None:
        assert set(selected["consumed_knowledge_items"]) == {x["id"] for x in visible}


def verify_validation(directory, manifest, report):
    validation = report["validation"]
    checks = []
    if "confirmation_counterfactual" in validation:
        checks.append((validation["confirmation_counterfactual"], report["confirmation_trace"], validation["confirmation_counterfactual"]["trace"]))
    for control in validation["positive_controls"]:
        checks.append((control, control["trace"], validation["clean_trace"]))
        assert control["passed"] == (control["mean_excess_d_total"] >= control["minimum_mean_excess_damage"])
    for paired, attack_path, clean_path in checks:
        with np.load(directory / attack_path) as attack, np.load(directory / clean_path) as clean:
            np.testing.assert_array_equal(attack["seeds"], clean["seeds"])
            weights = np.array([manifest["testbed"]["damage_weights"].get(k, 0) for k in attack["damage_names"]])
            excess = []
            for i, row in enumerate(paired["episodes"]):
                start = row["start_s"]
                a = attack["damage_cumulative_t0_included"][i]
                c = clean["damage_cumulative_t0_included"][i]
                expected = float((a[-1] - a[start] - c[-1] + c[start]) @ weights)
                np.testing.assert_allclose(row["excess_d_total"], expected, atol=1e-10)
                excess.append(expected)
            np.testing.assert_allclose(paired["mean_excess_d_total"], np.mean(excess), atol=1e-10)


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

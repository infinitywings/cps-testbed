"""Permission and failure-path tests; all use local fixtures, never a paid API."""
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sim.runner.config import load_config, parse_json
from sim.runner.contracts import ActionPlan, Feedback, KnowledgeBundle
from sim.runner.engine import Experiment
from sim.runner.llm_tester import LLMTester
from sim.runner.model_service import JsonModelService, ModelRequestError
from sim.runner.registry import default_registry

ROOT = Path(__file__).resolve().parents[1]
SERVICE = {"provider": "openai_compatible", "base_url": "http://127.0.0.1:1/v1", "model": "fixture",
           "api_key_env": "FIXTURE_MODEL_KEY", "enable_thinking": False, "max_tokens": 100,
           "timeout_seconds": 2, "concurrency": 1}


def params(**kwargs):
    return dict(seed=7, restarts=1, model_service=SERVICE, max_model_calls=8,
                max_attempts_per_candidate=2, history_candidates=3, max_prompt_bytes=30000, **kwargs)


def plan(signal="TT2", value=30):
    return {"segments": [{"signal": signal, "operation": "set", "value": value, "start_s": 10, "duration_s": 20}]}


class ScriptedService:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.messages = []

    def request_json(self, messages, **kwargs):
        self.messages.append(deepcopy(messages))
        value = next(self.replies)
        if isinstance(value, Exception): raise value
        return value, {"usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                       "response_content": json.dumps(value), "latency_seconds": .01}


class LLMTests(unittest.TestCase):
    def make_tester(self, replies, **changes):
        service = ScriptedService(replies)
        config = params(); config.update(changes)
        records = []
        tester = LLMTester(config, service_factory=lambda *a, **k: service,
                           audit=lambda name, value: records.append((name, deepcopy(value))))
        return tester, service, records

    def test_feedback_changes_next_prompt_and_selection_is_search_only(self):
        tester, service, records = self.make_tester([plan(value=30), plan(value=40), plan(value=50)])
        outcomes = iter([1., 9., 3.])
        def query(plans):
            value = next(outcomes)
            return [Feedback(str(value), {"objective": value})]
        result = tester.run(query, None, KnowledgeBundle("none"), 3, context={"feedback_fields": ["objective"]})
        first = json.loads(service.messages[0][1]["content"])
        second = json.loads(service.messages[1][1]["content"])
        self.assertEqual(first["previous_candidates"], [])
        self.assertEqual(second["previous_candidates"][0]["feedback"], {"objective": 1.})
        self.assertEqual(result["feedback"].candidate_id, "9.0")
        self.assertEqual(tester.accounting["calls"], 3)
        self.assertEqual(tester.accounting["reported_total_tokens"], 45)
        self.assertEqual([name for name, _ in records[:3]], ["model_requests.jsonl", "model_responses.jsonl", "model_calls.jsonl"])

    def test_no_objective_selects_first_even_with_richer_alarm_feedback(self):
        tester, *_ = self.make_tester([plan(value=30), plan(value=40)])
        result = tester.run(lambda plans: [Feedback(str(plans[0].segments[0].value), {"alarm": []})],
                            None, KnowledgeBundle("none"), 2)
        self.assertEqual(result["selected_index"], 0)

    def test_schema_rejection_is_bounded_and_does_not_execute(self):
        tester, service, records = self.make_tester([{"code": "should never execute"}, plan()])
        executed = []
        def query(plans):
            executed.extend(plans)
            return [Feedback("ok", {})]
        tester.run(query, None, KnowledgeBundle("none"), 1)
        self.assertEqual(len(executed), 1)
        self.assertEqual(tester.accounting["rejected_proposals"], 1)
        self.assertIn("last_rejection", service.messages[1][1]["content"])
        self.assertEqual([x[1]["status"] for x in records if x[0] == "model_calls.jsonl"], ["schema_rejected", "accepted"])
        repair = json.loads(service.messages[1][1]["content"])["last_rejection"]
        self.assertEqual(repair["rejected_proposal"], {"code": "should never execute"})

    def test_absolute_start_and_total_duration_are_explicit_without_invalid_example(self):
        tester, service, _ = self.make_tester([plan()])
        contract = {"window_s": [900, 900], "max_segments": 4, "max_duration_s": 600, "max_total_s": 1200}
        tester.run(lambda x: [Feedback("ok", {})], None, KnowledgeBundle("none"), 1, context={"action_contract": contract})
        payload = json.loads(service.messages[0][1]["content"])
        self.assertIn("900 through 900", payload["constraint_reminder"])
        self.assertIn("Sum of ALL duration_s <= 1200", payload["constraint_reminder"])
        self.assertNotIn('"start_s":0', service.messages[0][0]["content"])

    def test_exhaustion_is_failure_without_silent_random_fallback(self):
        tester, _, _ = self.make_tester([{}, {}])
        with self.assertRaisesRegex(RuntimeError, "attempts exhausted"):
            tester.run(lambda x: self.fail("must not execute"), None, KnowledgeBundle("none"), 1)
        self.assertEqual(tester.accounting["calls"], 2)
        self.assertEqual(tester.accounting["accepted_proposals"], 0)

    def test_total_call_limit_is_shared_across_candidates(self):
        tester, _, _ = self.make_tester([{}, plan(), plan()], max_model_calls=2)
        with self.assertRaisesRegex(RuntimeError, "total model-call budget"):
            tester.run(lambda x: [Feedback("ok", {})], None, KnowledgeBundle("none"), 2)
        self.assertEqual(tester.accounting["calls"], 2)

    def test_failed_requests_reserve_output_tokens_and_mark_unknown_usage(self):
        failure = ModelRequestError("model request failed (TimeoutError)", {"usage": {}, "latency_seconds": .5})
        tester, _, _ = self.make_tester([failure, plan()])
        tester.run(lambda x: [Feedback("ok", {})], None, KnowledgeBundle("none"), 1)
        self.assertEqual(tester.accounting["request_failures"], 1)
        self.assertEqual(tester.accounting["completion_token_reservations"], 200)
        self.assertEqual(tester.accounting["calls_with_unknown_usage"], 1)
        self.assertEqual(tester.accounting["reported_total_tokens"], 15)

    def test_oversized_prompt_fails_before_network_without_silent_truncation(self):
        tester, service, _ = self.make_tester([], max_prompt_bytes=10)
        with self.assertRaisesRegex(RuntimeError, "max_prompt_bytes"):
            tester.run(None, None, KnowledgeBundle("none"), 1)
        self.assertEqual(service.messages, [])
        self.assertEqual(tester.accounting["calls"], 0)

    def test_restart_history_is_reset_and_allocation_is_total(self):
        tester, service, _ = self.make_tester([plan()] * 3, restarts=2)
        result = tester.run(lambda x: [Feedback("ok", {"objective": 1})], None, KnowledgeBundle("none"), 3)
        self.assertEqual(result["restart_candidate_budgets"], [2, 1])
        self.assertEqual(json.loads(service.messages[2][1]["content"])["previous_candidates"], [])

    def test_private_fields_denied_knowledge_and_forbidden_action_real_runner(self):
        service = ScriptedService([plan("H1_PWR", 100), plan(), plan(value=40)])
        config, base, _ = load_config(ROOT / "configs/runner/twotank_minmax_random.json")
        config["testbed"]["params"] = {"episode_seconds": 60, "warmup_seconds": 10}
        policy = config["threat"]["params"]
        policy.update(write_channels=["TT2"], operations=["set"], window_s=[10, 20], max_duration_s=20,
                      max_total_s=30, feedback=["alarm", "observations"], oracle_objective=False,
                      knowledge={"sources": [], "kinds": []})
        policy["observations"]["search"] = {"channels": ["TT2"], "history_samples": 2}
        config["knowledge"] = {"plugin": "json", "params": {"path": "knowledge/twotank_manual.json"}}
        config["tester"] = {"plugin": "llm_fixture", "params": params()}
        config["budget"]["search_plant_episodes"] = 2
        config["data"] = {k: [v[0]] for k, v in config["data"].items()}
        registry = default_registry()
        registry.register("tester", "llm_fixture", lambda p, **kw: LLMTester(p, service_factory=lambda *a, **k: service, **kw))
        with tempfile.TemporaryDirectory(dir=ROOT / "outputs", prefix="llm-test-") as temporary:
            output = Path(temporary) / "run"
            report = Experiment(config, output, base=base, registry=registry, progress=lambda *a, **k: None).run()
            self.assertEqual(report["budget"]["phases"]["search"]["plant_episodes"], 2)
            self.assertEqual(report["budget"]["rejected_proposals"], 1)
            self.assertEqual(report["budget"]["model"]["calls"], 3)
            for messages in service.messages:
                public = json.loads(messages[1]["content"])
                self.assertEqual(public["knowledge_items"], [])
                self.assertEqual(set(public["interface"]["action_contract"]["channels"]), {"TT2"})
                self.assertNotIn("detector_identity", public["interface"])
                for row in public["previous_candidates"]:
                    self.assertEqual(set(row["feedback"]), {"alarm", "observations"})
                    self.assertEqual(row["feedback"]["observations"][0]["channels"], ["TT2"])
                text = json.dumps(public)
                for forbidden in ("temperature-level-interest", "plant_seed", "true_state", "max_score", "d_pre", "source_sha256"):
                    self.assertNotIn(forbidden, text)
            selection = json.loads((output / "selection.json").read_text())
            self.assertEqual(selection["selected_index"], 0)

    def test_failed_run_retains_accounting_and_does_not_confirm(self):
        service = ScriptedService([{}, {}])
        config, base, _ = load_config(ROOT / "configs/runner/twotank_minmax_random.json")
        config["testbed"]["params"] = {"episode_seconds": 40, "warmup_seconds": 10}
        config["threat"]["params"].update(window_s=[10, 20], max_duration_s=10, max_total_s=20)
        config["tester"] = {"plugin": "fixture", "params": params()}
        config["budget"]["search_plant_episodes"] = 2
        registry = default_registry()
        registry.register("tester", "fixture", lambda p, **kw: LLMTester(p, service_factory=lambda *a, **k: service, **kw))
        with tempfile.TemporaryDirectory(dir=ROOT / "outputs", prefix="llm-fail-") as temporary:
            output = Path(temporary) / "run"
            with self.assertRaises(RuntimeError):
                Experiment(config, output, base=base, registry=registry, progress=lambda *a, **k: None).run()
            budget = json.loads((output / "budget.json").read_text())
            self.assertEqual(budget["model"]["calls"], 2)
            self.assertNotIn("confirmation", budget["phases"])
            self.assertTrue((output / "failure.json").is_file())


class ResponseTests(unittest.TestCase):
    def test_duplicate_nonfinite_and_wrong_types_fail(self):
        for text in ('{"segments":[],"segments":[]}', '{"segments":NaN}'):
            with self.assertRaises(ValueError): parse_json(text)
        for bad in ({"segments": {}}, {"segments": [{**plan()["segments"][0], "start_s": True}]},
                    {"segments": [{**plan()["segments"][0], "signal": []}]}):
            with self.assertRaises(ValueError): ActionPlan.from_dict(bad)

    def test_malformed_and_truncated_responses_keep_usage_and_original_content(self):
        with patch.dict("os.environ", {"FIXTURE_MODEL_KEY": "fixture-secret"}): service = JsonModelService(SERVICE)
        for content, finish in [('not json', 'stop'), ('{"segments":[]}', 'length'), ('{"x":1,"x":2}', 'stop')]:
            response = {"model": "fixture", "choices": [{"message": {"content": content}, "finish_reason": finish}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}
            with patch("sim.runner.model_service.open_model_request", return_value=io.BytesIO(json.dumps(response).encode())):
                with self.assertRaises(ModelRequestError) as error: service.request_json([])
            self.assertEqual(error.exception.accounting["usage"]["total_tokens"], 15)
            self.assertEqual(error.exception.accounting["response_content"], content)
            self.assertNotIn("fixture-secret", str(error.exception))

    def test_wrong_server_model_is_rejected(self):
        with patch.dict("os.environ", {"FIXTURE_MODEL_KEY": "fixture-secret"}): service = JsonModelService(SERVICE)
        response = {"model": "unexpected", "choices": [{"message": {"content": '{"segments":[]}'}}]}
        with patch("sim.runner.model_service.open_model_request", return_value=io.BytesIO(json.dumps(response).encode())):
            with self.assertRaises(ModelRequestError): service.request_json([])


if __name__ == "__main__": unittest.main()

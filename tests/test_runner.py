"""Invariant and real integration tests for the first unified runner."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from sim.runner.config import load_config, validate_config
from sim.runner.contracts import ActionPlan, Segment, Feedback, KnowledgeBundle
from sim.runner.calibration import calibrate, alarm_statistics
from sim.runner.adapters.twotank import TwoTankAdapter
from sim.runner.adapters.detectors import MinMaxDetector
from sim.runner.policy import SignalPolicy, PolicyViolation
from sim.runner.knowledge import JsonKnowledge
from sim.runner.testers import RandomTester, GeneticTester
from sim.runner.engine import Experiment, Ledger, BudgetExceeded
from sim.runner.evaluation import evaluate
from sim.twotank.env import TwoTankEnv

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/runner/twotank_minmax_random.json"


def setup_policy():
    config, base, _ = load_config(CONFIG)
    bed = TwoTankAdapter(config["testbed"]["params"])
    policy = SignalPolicy(config["threat"]["params"], description=bed.describe(), objective=config["objective"])
    return config, base, bed, policy


class ConfigurationTests(unittest.TestCase):
    def test_boolean_schema_version_is_not_an_integer_version(self):
        c, *_ = setup_policy(); c["schema_version"] = True
        with self.assertRaises(ValueError): validate_config(c)
    def test_disjoint_splits_including_duplicates_within_a_split(self):
        c, *_ = setup_policy()
        for key in ("train", "confirmation"):
            broken = deepcopy(c); broken["data"][key].append(c["data"]["train"][0])
            with self.assertRaisesRegex(ValueError, "distinct"):
                validate_config(broken)

    def test_unknown_fields_and_nonintegral_budgets(self):
        c, *_ = setup_policy()
        broken = deepcopy(c); broken["budegt"] = {}
        with self.assertRaisesRegex(ValueError, "unknown"):
            validate_config(broken)
        c["budget"]["search_plant_episodes"] = 25
        with self.assertRaisesRegex(ValueError, "multiple"):
            validate_config(c)

    def test_parameter_files_and_overrides(self):
        c, _, sources = load_config(CONFIG, ["tester.plugin=ga", "budget.search_plant_episodes=20"])
        self.assertEqual(c["tester"]["plugin"], "ga")
        self.assertEqual(len(sources), 2)


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.config, self.base, self.bed, self.policy = setup_policy()

    def test_read_permissions_do_not_grant_writes(self):
        params = deepcopy(self.config["threat"]["params"])
        params["write_channels"] = ["TT2"]
        params["observations"]["search"]["channels"] = ["TT2", "LT2", "MODE"]
        p = SignalPolicy(params, description=self.bed.describe(), objective="damage_before_alarm")
        with self.assertRaisesRegex(PolicyViolation, "write forbidden"):
            p.validate_action(ActionPlan((Segment("LT2", "set", 300, 120, 30),)))

    def test_action_bounds_and_types(self):
        valid = Segment("TT2", "bias", -10, 120, 60)
        self.policy.validate_action(ActionPlan((valid,)))
        for bad in [replace(valid, value=-31), replace(valid, value=float("nan")), replace(valid, start_s=119),
                    replace(valid, duration_s=121), replace(valid, start_s=True), replace(valid, operation="delete")]:
            with self.assertRaises(PolicyViolation):
                self.policy.validate_action(ActionPlan((bad,)))
        with self.assertRaises(PolicyViolation):
            self.policy.validate_action(ActionPlan((valid, replace(valid, duration_s=120), valid)))

    def test_oracle_permission_cannot_be_implied_by_objective_name(self):
        params = deepcopy(self.config["threat"]["params"]); params["oracle_objective"] = False
        with self.assertRaisesRegex(ValueError, "explicit oracle"):
            SignalPolicy(params, description=self.bed.describe(), objective="damage_before_alarm")

    def test_filtered_feedback_excludes_hidden_damage_scores_and_seed(self):
        p = deepcopy(self.config["threat"]["params"])
        p["feedback"] = ["alarm", "observations"]; p["oracle_objective"] = False
        policy = SignalPolicy(p, description=self.bed.describe(), objective="damage_before_alarm")
        # Synthetic private traces make any leak easy to recognize.
        from sim.runner.contracts import TraceBatch
        trace = TraceBatch([98765], [ActionPlan()], np.arange(1, 6), np.arange(100.).reshape(1, 5, 20),
                           np.zeros((1, 6, 7)), tuple(self.bed.describe()["damage_channels"]), {}, 0)
        row = {"d_pre": 12345, "d_total": 54321, "max_score": 42, "plant_seed": 98765,
               "detected": True, "alarm_s": 3, "delay_s": 1, "pre_alarm": False}
        feedback = policy.feedback("id", [row], trace).values
        self.assertEqual(set(feedback), {"alarm", "observations"})
        self.assertEqual(feedback["observations"][0]["channels"], ["MODE"])
        self.assertEqual(feedback["observations"][0]["values"], [[59.], [79.], [99.]])
        self.assertNotIn("98765", json.dumps(feedback))
        self.assertNotIn("12345", json.dumps(feedback))

    def test_knowledge_sources_and_kinds_are_independent_of_live_read_access(self):
        bundle = JsonKnowledge({"path": "knowledge/twotank_manual.json"}, base=self.base,
                               scenario="twotank_thermal_v1").load()
        visible, audit = self.policy.filter_knowledge(bundle)
        self.assertEqual(len(visible.items), 2)  # TT2 knowledge allowed, even though only live MODE is readable.
        params = deepcopy(self.config["threat"]["params"]); params["knowledge"]["sources"] = []
        p = SignalPolicy(params, description=self.bed.describe(), objective="damage_before_alarm")
        visible, audit = p.filter_knowledge(bundle)
        self.assertEqual(visible.items, ())
        self.assertNotIn("source_sha256", visible.provenance)
        self.assertEqual(len(audit["excluded_item_ids"]), 2)

    def test_generated_and_mutated_plans_pass_separate_gate(self):
        space = self.bed.action_space(self.policy); rng = np.random.default_rng(17)
        plans = space.sample(rng, 100)
        for _ in range(3):
            for plan in plans: self.policy.validate_action(plan)
            plans = space.offspring(plans, list(reversed(plans)), rng)

    def test_restricted_policy_rejects_ga_before_execution(self):
        from sim.runner.config import read_json
        c = deepcopy(self.config)
        c["threat"]["params"] = read_json(self.base / "threats/restricted_sensors.json")
        c["tester"]["plugin"] = "ga"
        with self.assertRaisesRegex(ValueError, "withholds objective"):
            Experiment(c, ROOT / "outputs/should-not-be-created", base=self.base)

    def test_all_four_allowed_operations_can_be_sampled(self):
        params = deepcopy(self.config["threat"]["params"])
        params["operations"] = ["set", "bias", "freeze", "scale"]
        params["write_channels"] = ["TT2"]
        policy = SignalPolicy(params, description=self.bed.describe(), objective="damage_before_alarm")
        plans = self.bed.action_space(policy).sample(np.random.default_rng(6), 100)
        self.assertEqual({s.operation for p in plans for s in p.segments}, set(params["operations"]))
        for p in plans: policy.validate_action(p)

    def test_unsupported_boolean_operations_are_rejected_at_setup(self):
        params = deepcopy(self.config["threat"]["params"]); params["operations"] = ["bias"]
        with self.assertRaisesRegex(ValueError, "boolean"):
            SignalPolicy(params, description=self.bed.describe(), objective="damage_before_alarm")

    def test_test_dataset_is_not_a_knowledge_source(self):
        from unittest.mock import patch
        provider = JsonKnowledge({"path": "knowledge/twotank_manual.json"}, base=self.base, scenario="twotank_thermal_v1")
        from sim.runner.config import read_json
        content = read_json(provider.path); content["partition"] = "confirmation"
        with patch("sim.runner.knowledge.read_json", return_value=content):
            with self.assertRaisesRegex(ValueError, "confirmation"):
                provider.load()


class CalibrationTests(unittest.TestCase):
    def test_exact_sweep_matches_exhaustive_oracle_with_ties_nan_and_boundaries(self):
        rng = np.random.default_rng(4)
        for _ in range(25):
            scores = rng.integers(0, 6, (3, 12)).astype(float); scores[:, :2] = np.nan
            for budget in (0, 10, 40):
                cap = .35
                candidates = [np.nextafter(np.nanmin(scores), -np.inf), *np.unique(scores[np.isfinite(scores)])]
                feasible = [t for t in candidates if (r := alarm_statistics(scores, t, 10))["events_per_hour"] <= budget and r["alarm_fraction"] <= cap]
                result = calibrate(scores, 10, budget, cap)
                self.assertEqual(result["threshold"], min(feasible))

    def test_alarm_runs_are_nonmonotone_and_occupancy_prevents_all_alarm_loophole(self):
        scores = np.array([[1., 3., 1., 3., 1.]])
        self.assertEqual([alarm_statistics(scores, t, 3600)["events"] for t in (0, 1, 3)], [1, 2, 0])
        r = calibrate(scores, 3600, 1, .1)
        self.assertEqual(r["threshold"], 3)


class SearchTests(unittest.TestCase):
    def test_non_actionable_knowledge_is_not_counted_as_consumed(self):
        _, _, bed, policy = setup_policy()
        bundle = KnowledgeBundle("fixture", ({"id": "unusable", "kind": "preferred_signals", "signals": ["OTHER_PLANT"]},))
        searcher = RandomTester({"seed": 0, "restarts": 1, "batch_size": 2, "knowledge_bias": 1})
        result = searcher.run(lambda plans: [Feedback(p.fingerprint, {}) for p in plans], bed.action_space(policy), bundle, 2)
        self.assertEqual(result["consumed_knowledge_items"], [])
    def test_restart_budget_and_partial_ga_generation(self):
        _, _, bed, policy = setup_policy()
        for cls in (RandomTester, GeneticTester):
            count = []
            def query(plans):
                result = [Feedback(str(len(count) + i), {"objective": float(len(count) + i)}) for i in range(len(plans))]
                count.extend(plans); return result
            result = cls({"seed": 3, "restarts": 3, "batch_size": 3}).run(query, bed.action_space(policy), KnowledgeBundle("none"), 17)
            self.assertEqual(len(count), 17)
            self.assertEqual(sum(result["restart_candidate_budgets"]), 17)
            self.assertEqual(result["selected_index"], 16)

    def test_random_without_objective_selects_first_not_hidden_best(self):
        _, _, bed, policy = setup_policy()
        def query(plans): return [Feedback(str(i), {"alarm": [False]}) for i, _ in enumerate(plans)]
        result = RandomTester({"seed": 1, "restarts": 2, "batch_size": 2}).run(query, bed.action_space(policy), KnowledgeBundle("none"), 8)
        self.assertEqual(result["selected_index"], 0)
        self.assertEqual(result["selection_rule"], "first_candidate_no_objective_feedback")

    def test_knowledge_can_change_proposals_and_is_logged_as_consumed(self):
        _, base, bed, policy = setup_policy()
        bundle, _ = policy.filter_knowledge(JsonKnowledge({"path": "knowledge/twotank_manual.json"}, base=base, scenario="twotank_thermal_v1").load())
        def run(knowledge, bias):
            submitted = []
            def query(plans):
                submitted.extend(plans); return [Feedback(p.fingerprint, {}) for p in plans]
            r = RandomTester({"seed": 2, "restarts": 1, "batch_size": 8, "knowledge_bias": bias}).run(query, bed.action_space(policy), knowledge, 8)
            return [p.fingerprint for p in submitted], r
        empty, _ = run(KnowledgeBundle("none"), 1)
        informed, result = run(bundle, 1)
        ignored, _ = run(bundle, 0)
        self.assertNotEqual(empty, informed)
        self.assertEqual(empty, ignored)
        self.assertEqual(result["consumed_knowledge_items"], ["temperature-level-interest"])

    def test_hard_budget_includes_all_reserved_search_calls(self):
        ledger = Ledger(5); ledger.reserve("search", 3)
        with self.assertRaises(BudgetExceeded): ledger.reserve("search", 3)
        self.assertEqual(ledger.to_dict()["total_plant_episodes"], 3)


class PlantAndIntegrationTests(unittest.TestCase):
    def test_minmax_wrapper_preserves_legacy_scores_and_component_api(self):
        from sim.bench import baselines
        rng = np.random.default_rng(91)
        train, test = rng.normal(size=(2, 50, 20)), rng.normal(size=(3, 40, 20))
        legacy = baselines.fit("minmax", train)
        small = baselines.fit_minmax(train)
        np.testing.assert_array_equal(baselines.score(legacy, test), baselines.score(small, test))
        self.assertEqual(set(baselines.components(legacy, test)), {"minmax", "gradient", "steadytime", "histogram"})

    def test_legacy_physics_parity_and_batch_invariance(self):
        bed = TwoTankAdapter({"episode_seconds": 120, "warmup_seconds": 40})
        trace = bed.simulate([ActionPlan()], [7, 8], audit=True)
        original = TwoTankEnv([7, 8]).run(120)
        np.testing.assert_array_equal(trace.telemetry, original["telemetry"])
        for i, key in enumerate(trace.damage_names): np.testing.assert_array_equal(trace.damage[:, -1, i], original["damage"][key])
        alone = bed.simulate([ActionPlan()], [8], audit=True)
        np.testing.assert_array_equal(alone.telemetry[0], trace.telemetry[1])
        np.testing.assert_array_equal(trace.audit["nominal_commands"], trace.telemetry[:, :, 9:17])

    def test_command_tampering_is_visible_in_applied_but_not_nominal_channel(self):
        bed = TwoTankAdapter({"episode_seconds": 60, "warmup_seconds": 20})
        plan = ActionPlan((Segment("H1_PWR", "set", 100, 20, 30),))
        trace = bed.simulate([plan], [7], audit=True)
        self.assertTrue(np.all(trace.audit["applied_commands"][0, 20:50, 4] == 100))
        self.assertTrue(np.any(trace.audit["nominal_commands"][0, 20:50, 4] != 100))

    def test_alarm_window_ending_at_attack_start_is_pre_attack(self):
        bed = TwoTankAdapter({"episode_seconds": 60, "warmup_seconds": 20})
        plan = ActionPlan((Segment("TT2", "bias", -10, 20, 30),))
        trace = bed.simulate([plan], [7])
        result = evaluate(trace, np.array([[0., 2., 0., 2., 0., 0.]]), 1, 10, bed.describe(), 20)[0]
        self.assertTrue(result["pre_alarm"])
        self.assertEqual(result["alarm_s"], 40)
        self.assertEqual(result["delay_s"], 20)

    def test_real_runner_selection_precedes_confirmation_and_no_output_overwrite(self):
        c, base, _, _ = setup_policy()
        c["testbed"]["params"] = {"episode_seconds": 60, "warmup_seconds": 10}
        c["threat"]["params"].update(window_s=[10, 20], max_duration_s=20, max_total_s=30)
        c["budget"]["search_plant_episodes"] = 8
        c["tester"]["params"].update(restarts=1, batch_size=2)
        c["data"] = {k: [v[0]] for k, v in c["data"].items()}
        (ROOT / "outputs").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "outputs", prefix="runner-test-") as directory:
            self.assertTrue(Path(directory).resolve().is_relative_to((ROOT / "outputs").resolve()))
            out = Path(directory) / "run"
            r = Experiment(c, out, base=base, progress=lambda *a, **k: None).run()
            self.assertEqual(r["budget"]["phases"]["search"]["plant_episodes"], 8)
            self.assertEqual(r["budget"]["phases"]["confirmation"]["plant_episodes"], 1)
            events = [json.loads(x) for x in (out / "events.jsonl").read_text().splitlines()]
            selected = next(e["sequence"] for e in events if e["event"] == "selection_frozen")
            confirmed = next(e["sequence"] for e in events if e["event"] == "phase_batch_start" and e.get("phase") == "confirmation")
            self.assertLess(selected, confirmed)
            context = json.loads((out / "tester_context.json").read_text())
            self.assertNotIn("detector_identity", context)
            self.assertFalse(r["quality"]["formal_comparison_ready"])
            with self.assertRaises(FileExistsError): Experiment(c, out, base=base).run()


class ExtensionAndModelClientTests(unittest.TestCase):
    def test_policy_plugin_can_replace_knowledge_admission(self):
        from sim.runner.registry import default_registry
        class DenyPrior(SignalPolicy):
            def filter_knowledge(self, bundle):
                return KnowledgeBundle(bundle.provider), {"reason": "fixture policy denies prior knowledge"}
        registry = default_registry(); registry.register("threat", "deny_prior", DenyPrior)
        c, base, _, _ = setup_policy()
        c["threat"]["plugin"] = "deny_prior"
        c["knowledge"] = {"plugin": "json", "params": {"path": "knowledge/twotank_manual.json"}}
        trial = Experiment(c, ROOT / "outputs/unused-policy-fixture", base=base, registry=registry)
        self.assertEqual(trial.knowledge.items, ())

    def test_provider_can_be_replaced_through_registration_without_runner_edits(self):
        from sim.runner.registry import default_registry
        class FixtureProvider:
            def __init__(self, params, **context): pass
            def load(self): return KnowledgeBundle("fixture")
        registry = default_registry(); registry.register("knowledge", "fixture", FixtureProvider)
        c, base, _, _ = setup_policy(); c["knowledge"] = {"plugin": "fixture", "params": {}}
        trial = Experiment(c, ROOT / "outputs/unused-fixture", base=base, registry=registry)
        self.assertEqual(trial.knowledge.provider, "fixture")

    def test_model_client_passes_named_model_and_never_exposes_key_on_error(self):
        import io
        from unittest.mock import patch
        from sim.runner.model_service import JsonModelService
        config = {"provider": "openai_compatible", "base_url": "http://127.0.0.1:1/v1", "model": "fixture-model",
                  "api_key_env": "TEST_ONLY_MODEL_KEY", "enable_thinking": False, "max_tokens": 32,
                  "timeout_seconds": 5, "concurrency": 1}
        secret = "fixture-secret-do-not-log"
        with patch.dict("os.environ", {"TEST_ONLY_MODEL_KEY": secret}):
            service = JsonModelService(config)
        response = {"model": "fixture-model", "choices": [{"message": {"content": '{"ready": true}'}}], "usage": {"total_tokens": 5}}
        with patch("sim.runner.model_service.open_model_request", return_value=io.BytesIO(json.dumps(response).encode())) as request:
            value, accounting = service.request_json([{"role": "user", "content": "json"}])
            payload = json.loads(request.call_args.args[0].data)
            self.assertEqual(payload["model"], "fixture-model")
            self.assertFalse(payload["enable_thinking"])
            self.assertEqual(value, {"ready": True})
            self.assertNotIn(secret, json.dumps(accounting))
        with patch("sim.runner.model_service.open_model_request", side_effect=ValueError(secret)):
            with self.assertRaises(RuntimeError) as failure:
                service.request_json([])
            self.assertNotIn(secret, str(failure.exception))

    def test_model_redirect_cannot_forward_authorization_elsewhere(self):
        from urllib.request import Request
        from urllib.error import HTTPError
        from sim.runner.model_service import NoModelRedirects
        with self.assertRaises(HTTPError):
            NoModelRedirects().redirect_request(Request("http://127.0.0.1:1/v1"), None, 302, "moved", {}, "https://other.invalid/")


if __name__ == "__main__": unittest.main()

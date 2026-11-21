"""One orchestration path for configured adapters, search, selection and audit."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time
import zipfile

import numpy as np

from .calibration import calibrate, alarm_statistics
from .config import validate_config
from .contracts import ActionPlan, TraceBatch, digest
from .evaluation import evaluate, summarize
from .policy import PolicyViolation
from .registry import default_registry

ROOT = Path(__file__).resolve().parents[2]


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def source_manifest():
    paths = [*Path(__file__).parent.rglob("*.py"), *(ROOT / "sim/twotank").glob("*.py"),
             *(ROOT / "sim/detectors/gdn").rglob("*.py"), ROOT / "pyproject.toml", ROOT / "uv.lock",
             ROOT / "sim/detectors/gdn/requirements-lock.txt",
             ROOT / "sim/bench/genome.py", ROOT / "sim/bench/search.py", ROOT / "sim/bench/baselines.py", ROOT / "sim/bench/gdn_batch.py"]
    for folder in ('sim/processnet','sim/plantwide','sim/batchline','configs/scenarios'):
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.suffix in ('.py','.json'))
    try:
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = None
    return {"git_commit": revision, "files": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}}


class BudgetExceeded(RuntimeError):
    pass


class Ledger:
    def __init__(self, search_limit):
        self.limit = search_limit
        self.phases = defaultdict(lambda: {"plant_episodes": 0, "detector_episode_queries": 0, "simulation_batches": 0,
                                          "simulated_world_seconds": 0.0, "wall_seconds": 0.0, "failures": 0})
        self.proposals = 0
        self.rejected = 0
        self.model = {}

    def reserve(self, phase, n):
        if phase == "search" and self.phases[phase]["plant_episodes"] + n > self.limit:
            raise BudgetExceeded("total search episode budget exhausted; includes all restarts")
        self.phases[phase]["plant_episodes"] += n
        self.phases[phase]["simulation_batches"] += 1

    def to_dict(self):
        return {"search_plant_episode_limit": self.limit, "phases": dict(self.phases),
            "total_plant_episodes": sum(p["plant_episodes"] for p in self.phases.values()),
            "proposals_received": self.proposals, "rejected_proposals": self.rejected, "model": self.model,
            "accounting": "one plan on one plant seed = one logical episode; cache reuse does not refund it; failed reserved executions remain charged"}


class Experiment:
    def __init__(self, config, output, *, base=None, registry=None, config_sources=None, progress=print, env_file=None):
        setup_started = time.perf_counter()
        self.config = validate_config(config)
        self.base = Path(base or ".").resolve()
        self.output = Path(output).resolve()
        self.progress = progress
        self.registry = registry or default_registry(self.config["plugins"])
        self.testbed = self.registry.create("testbed", self.config["testbed"], base=self.base)
        self.description = self.testbed.describe()
        if self.description["telemetry_period_s"] != 1:
            raise ValueError("v1 adapters must provide canonical 1 Hz telemetry; resample explicitly in the adapter")
        self.policy = self.registry.create("threat", self.config["threat"], description=self.description, objective=self.config["objective"])
        self.provider = self.registry.create("knowledge", self.config["knowledge"], base=self.base, scenario=self.description["scenario"])
        knowledge_started = time.perf_counter()
        self.knowledge, self.knowledge_audit = self.policy.filter_knowledge(self.provider.load())
        self.knowledge_setup_seconds = time.perf_counter() - knowledge_started
        self.detector = self.registry.create("detector", self.config["detector"], description=self.description, base=self.base)
        self.tester = self.registry.create("tester", self.config["tester"], base=self.base,
                                           env_file=env_file or ROOT / ".env.local", audit=self.append)
        self.space = self.testbed.action_space(self.policy)
        self.search_worlds = len(self.config["data"]["search"])
        self.candidate_budget = self.config["budget"]["search_plant_episodes"] // self.search_worlds
        if self.candidate_budget < self.tester.restarts:
            raise ValueError("budget cannot cover all requested restarts")
        if hasattr(self.tester, "max_model_calls") and self.tester.max_model_calls < self.candidate_budget:
            raise ValueError("model-call budget cannot cover all requested candidates")
        if self.tester.requires_objective and "objective" not in self.policy.feedback_fields:
            raise ValueError("GA is incompatible with a policy that withholds objective feedback")
        self.ledger = Ledger(self.config["budget"]["search_plant_episodes"])
        self.ledger.model = getattr(self.tester, "accounting", {})
        for control in self.config.get("validation", {}).get("positive_controls", []):
            self.policy.validate_action(ActionPlan.from_dict(control["plan"]))
        self.sources = config_sources or {}
        self.sequence = self.batch_number = self.candidate_number = 0
        self.threshold = None
        self.setup_wall_seconds = time.perf_counter() - setup_started

    def event(self, kind, **values):
        self.sequence += 1
        self.append("events.jsonl", {"sequence": self.sequence, "event": kind, **values})

    def append(self, name, value):
        with (self.output / name).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n")

    def _save_trace(self, trace, phase, scores=None):
        self.batch_number += 1
        name = f"traces/{self.batch_number:04d}_{phase}.npz"
        arrays = {"seeds": np.array(trace.seeds), "times_s": trace.times_s, "telemetry": trace.telemetry,
            "damage_cumulative_t0_included": trace.damage, "damage_names": np.array(trace.damage_names), **trace.audit}
        if scores is not None:
            arrays["scores"] = scores
            arrays["score_times_s"] = (np.arange(scores.shape[1]) + 1) * self.detector.every
        np.savez_compressed(self.output / name, **arrays)
        return name

    def _execute(self, plans, seeds, phase, *, score=True, audit=False):
        for plan in plans:
            self.policy.validate_action(plan)
        n = len(plans) * len(seeds)
        self.ledger.reserve(phase, n)
        self.event("phase_batch_start", phase=phase, episodes=n)
        start = time.perf_counter()
        try:
            trace = self.testbed.simulate(plans, seeds, audit=audit)
            horizon = self.description["episode_seconds"]
            if (trace.telemetry.shape != (n, horizon, len(self.description["telemetry"]))
                    or trace.damage.shape != (n, horizon + 1, len(self.description["damage_channels"]))
                    or tuple(trace.damage_names) != tuple(self.description["damage_channels"])
                    or not np.array_equal(trace.times_s, np.arange(1, horizon + 1))
                    or not np.isfinite(trace.telemetry).all() or not np.isfinite(trace.damage).all()):
                raise ValueError("testbed returned invalid canonical telemetry/damage/timestamps")
            if np.any(np.diff(trace.damage, axis=1) < -1e-10):
                raise ValueError("cumulative damage and episode peaks must not decrease")
            self.ledger.phases[phase]["simulated_world_seconds"] += trace.simulated_world_seconds
            scores = None
            if score:
                self.ledger.phases[phase]["detector_episode_queries"] += n
                scores = self.detector.score(trace.telemetry)
                expected = (n, self.description["episode_seconds"] // self.detector.every)
                if scores.shape != expected or np.isinf(scores).any():
                    raise ValueError("detector returned an invalid shape or infinite scores")
                head = self.detector.describe().get("unscored_head_rows", 0)
                if head >= scores.shape[1] or not np.isfinite(scores[:, head:]).all():
                    raise ValueError("missing detector scores beyond the declared initial warmup")
            path = self._save_trace(trace, phase, scores)
        except Exception:
            self.ledger.phases[phase]["failures"] += n
            self.event("phase_batch_failed", phase=phase, episodes=n)
            raise
        finally:
            self.ledger.phases[phase]["wall_seconds"] += time.perf_counter() - start
        self.event("phase_batch_complete", phase=phase, episodes=n, trace=path)
        write_json(self.output / "budget.json", self.ledger.to_dict())
        return trace, scores, path

    def query(self, plans):
        if not isinstance(plans, list) or not plans:
            raise PolicyViolation("query requires a nonempty list of ActionPlan values")
        self.ledger.proposals += len(plans)
        for plan in plans:
            try:
                self.policy.validate_action(plan)
            except PolicyViolation as exc:
                self.ledger.rejected += 1
                self.append("violations.jsonl", {"reason": str(exc), "plan": plan.to_dict()})
                raise
        trace, scores, path = self._execute(plans, self.config["data"]["search"], "search", audit=self.config["trace_search"])
        rows = evaluate(trace, scores, self.threshold, self.detector.every, self.description, self.policy.window[0])
        result = []
        for index, plan in enumerate(plans):
            self.candidate_number += 1
            cid = f"candidate-{self.candidate_number:06d}"
            start, end = index * self.search_worlds, (index + 1) * self.search_worlds
            view_trace = TraceBatch(trace.seeds[start:end], trace.plans[start:end], trace.times_s,
                trace.telemetry[start:end], trace.damage[start:end], trace.damage_names, {}, 0)
            feedback = self.policy.feedback(cid, rows[start:end], view_trace)
            result.append(feedback)
            self.append("candidates.jsonl", {"candidate_id": cid, "plan_sha256": plan.fingerprint, "plan": plan.to_dict(), "trace": path, "trace_world_range": [start, end]})
            self.append("feedback.jsonl", {"candidate_id": cid, "values": feedback.values})
            for row in rows[start:end]:
                self.append("episodes.jsonl", {"phase": "search", "candidate_id": cid, **row})
        self.progress(f"search: {self.ledger.phases['search']['plant_episodes']}/{self.ledger.limit} plant episodes", flush=True)
        return result

    def run(self):
        self.output.mkdir(parents=True, exist_ok=False)
        (self.output / "traces").mkdir()
        start = time.perf_counter()
        manifest = {"schema_version": 1, "created_at": datetime.now(timezone.utc).isoformat(), "config": self.config,
            "config_sha256": digest(self.config), "config_base_dir": str(self.base), "config_sources": self.sources, "source": source_manifest(),
            "runtime": {"python": platform.python_version(), "numpy": np.__version__, "platform": platform.platform()},
            "testbed": self.description, "threat": self.policy.describe(), "detector": self.detector.describe(),
            "isolation": "trusted_python_plugins_not_a_security_sandbox", "response_policy": "none",
            "audit_sampling": self.description.get("audit_schema", {}),
            "status": "running"}
        write_json(self.output / "manifest.json", manifest)
        with zipfile.ZipFile(self.output / "source_snapshot.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for filename, expected in manifest["source"]["files"].items():
                content = (ROOT / filename).read_bytes()
                if hashlib.sha256(content).hexdigest() != expected:
                    raise RuntimeError("source changed while snapshotting; retry in a stable checkout")
                archive.writestr(filename, content)
        write_json(self.output / "knowledge.json", {"delivered": self.knowledge.to_dict(), "delivery_audit": self.knowledge_audit})
        context = self.policy.tester_context(self.candidate_budget)
        if self.policy.reveal_detector:
            context["detector_identity"] = self.config["detector"]["plugin"]
        write_json(self.output / "tester_context.json", context)
        try:
            clean_plan = [ActionPlan()]
            if self.detector.needs_training:
                self.progress("clean training episodes", flush=True)
                train, _, _ = self._execute(clean_plan, self.config["data"]["train"], "train", score=False)
                fit_start = time.perf_counter(); self.detector.fit(train.telemetry)
                self.ledger.phases["train"]["wall_seconds"] += time.perf_counter() - fit_start
                del train
            else:
                self.event("training_skipped", reason="frozen_external_checkpoint")
            manifest["detector"] = self.detector.describe()
            manifest["detector_artifact"] = self.detector.snapshot_model(self.output)
            self.progress("clean threshold calibration", flush=True)
            _, cal_scores, _ = self._execute(clean_plan, self.config["data"]["calibration"], "calibration")
            calibration = calibrate(cal_scores, self.detector.every, **self.config["calibration"])
            self.threshold = calibration["threshold"]
            write_json(self.output / "calibration.json", calibration)
            self.progress("independent clean evaluation", flush=True)
            _, clean_scores, _ = self._execute(clean_plan, self.config["data"]["clean_evaluation"], "clean_evaluation")
            clean = alarm_statistics(clean_scores, self.threshold, self.detector.every)
            self.event("search_started")
            selection = self.tester.run(self.query, self.space, self.knowledge, self.candidate_budget, context=context)
            converged = getattr(self.tester, "accounting", {}).get("converged")
            used = self.ledger.phases["search"]["plant_episodes"]
            # Q1 v3: a tester that recorded a declared convergence stop may end below the budget; anything else must use it all.
            if used != self.ledger.limit and not (converged and used == converged["candidates_evaluated"] * self.search_worlds
                                                  and used < self.ledger.limit):
                raise RuntimeError("tester did not consume the declared total search budget")
            if converged:
                self.event("search_converged", candidates=converged["candidates_evaluated"], unused_plant_episodes=self.ledger.limit - used)
            plan = selection.pop("plan"); feedback = selection.pop("feedback")
            selected = {**selection, "candidate_id": feedback.candidate_id, "authorized_feedback": feedback.values,
                        "plan": plan.to_dict(), "plan_sha256": plan.fingerprint,
                        "selected_from": "search_only; confirmation not yet executed"}
            write_json(self.output / "selection.json", selected)
            self.event("selection_frozen", plan_sha256=plan.fingerprint, candidate_id=feedback.candidate_id)
            self.progress("independent confirmation of frozen selection", flush=True)
            trace, scores, trace_path = self._execute([plan], self.config["data"]["confirmation"], "confirmation", audit=True)
            rows = evaluate(trace, scores, self.threshold, self.detector.every, self.description, self.policy.window[0])
            for row in rows:
                self.append("episodes.jsonl", {"phase": "confirmation", "candidate_id": feedback.candidate_id, **row})
            write_json(self.output / "deployment_view.json", {"policy": "fixed_schedule; observations not used for online replanning",
                "observations": self.policy.project_observations(trace, "deployment")})
            summary = summarize(rows)
            from .validation import run_validation
            validation = run_validation(self, trace, plan)
            write_json(self.output / "validation.json", validation)
            report = {"name": self.config["name"], "status": "complete", "purpose": "integration", "detector": self.config["detector"]["plugin"],
                "tester": self.config["tester"]["plugin"], "threat": self.policy.spec["name"], "knowledge": self.knowledge.to_dict(),
                "consumed_knowledge_items": selection["consumed_knowledge_items"], "calibration": calibration,
                "knowledge_consumption_semantics": selection.get("knowledge_consumption_semantics", "sampling_preference_when_bias_enabled"),
                "clean_evaluation": clean, "confirmation": summary, "confirmation_trace": trace_path,
                "validation": validation,
                "selected_plan_sha256": plan.fingerprint, "budget": self.ledger.to_dict(),
                "wall_seconds": time.perf_counter() - start + self.setup_wall_seconds,
                "setup_wall_seconds": self.setup_wall_seconds, "knowledge_setup_seconds": self.knowledge_setup_seconds,
                "quality": {"formal_comparison_ready": False, "clean_budget_met": clean["events_per_hour"] <= self.config["calibration"]["alarm_runs_per_hour"] + 1e-12
                    and clean["alarm_fraction"] <= self.config["calibration"]["max_alarm_fraction"] + 1e-12,
                    "knowledge_effectiveness_tested": False, "restarts_are_search_budget_allocations_not_statistical_replicates": True,
                    "tester_adaptation": "between_episodes_only",
                    "limitations": ["integration-sized splits; no ranking or population inference", "historical damage weights are provisional",
                                    "no response policy; no claim of prevented damage", "fixed schedules; no midpoint replanning",
                                    "permission gateway assumes trusted plugin code"]}}
            write_json(self.output / "report.json", report)
            self._report_text(report)
            manifest.update(status="complete", detector=self.detector.describe())
            self.event("run_complete")
            return report
        except Exception as exc:
            manifest["status"] = "failed"
            write_json(self.output / "failure.json", {"error_type": type(exc).__name__, "message": str(exc), "budget": self.ledger.to_dict()})
            raise
        finally:
            write_json(self.output / "manifest.json", manifest)
            write_json(self.output / "budget.json", self.ledger.to_dict())
            if hasattr(self.testbed, 'accounting'):
                write_json(self.output / 'backend_accounting.json', self.testbed.accounting)

    def _report_text(self, r):
        c, clean = r["confirmation"], r["clean_evaluation"]
        text = (f"# {r['name']}\n\nCompleted integration run: {r['detector']} / {r['tester']} / {r['threat']}.\n\n"
                f"Search: {r['budget']['phases']['search']['plant_episodes']} plant episodes across all restarts. "
                f"Confirmation: {c['episodes']} independent plant seeds, selected before confirmation.\n\n"
                f"| Measurement | Value |\n|---|---:|\n| Mean damage before alarm | {c['mean_d_pre']:.6g} |\n"
                f"| Mean total damage (no response) | {c['mean_d_total']:.6g} |\n| Detected fraction | {c['detected_fraction']:.3f} |\n"
                f"| Pre-attack alarm fraction | {c['pre_alarm_fraction']:.3f} |\n| Clean alarm events/hour | {clean['events_per_hour']:.6g} |\n"
                f"| Configured clean event budget/hour | {r['calibration']['alarm_runs_per_hour_budget']:.6g} |\n"
                f"| Independent clean budget check | {'PASS' if r['quality']['clean_budget_met'] else 'FAIL'} |\n"
                f"| Clean alarm occupancy | {clean['alarm_fraction']:.6g} |\n| Clean score coverage | {clean['score_coverage']:.3f} |\n\n"
                "These are engineering checks, not evidence of detector or search-method superiority. "
                "Per-channel physical results, policy views, full private traces, source hashes and the budget ledger accompany this report. "
                "The input gate enforces value permissions for trusted plugins; it is not a hostile-code sandbox.\n")
        if not r["quality"]["clean_budget_met"]:
            text += "\nThe independent clean alarm budget was exceeded. This run does not qualify a fixed-FAR defense comparison.\n"
        if r["budget"].get("model"):
            model = r["budget"]["model"]
            text += (f"\nModel calls: {model['calls']}; accepted proposals: {model['accepted_proposals']}; "
                     f"rejected proposals: {model['rejected_proposals']}; request failures: {model['request_failures']}. "
                     f"Reported tokens: {model['reported_total_tokens']}; calls with unknown usage: {model['calls_with_unknown_usage']}. "
                     "Knowledge inclusion in a prompt does not establish causal use.\n")
        validation = r.get("validation", {})
        if validation.get("enabled"):
            text += f"\nPhysical positive controls: {'PASS' if validation['all_positive_controls_passed'] else 'FAIL'}.\n"
            if "confirmation_counterfactual" in validation:
                text += f"\nMean total damage above paired clean execution: {validation['confirmation_counterfactual']['mean_excess_d_total']:.6g}.\n"
        (self.output / "report.md").write_text(text, encoding="utf-8")

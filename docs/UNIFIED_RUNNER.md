# Unified two-tank runner

Implemented 2026-10-16 and extended 2026-10-17 in `sim/runner`: one configuration-driven loop connects the existing two-tank plant/Python PLC, GDN or MinMax, Random/GA or a local Qwen tester, configurable threat/knowledge plugins, clean calibration, search, frozen selection and independent confirmation. This is an integration release; the broader [architecture](FRAMEWORK_ARCHITECTURE.md) still contains future capabilities. The Qwen interface and matched pilot are documented in [QWEN_TESTER.md](QWEN_TESTER.md).

## Commands

Run from the CPS root. Every output path must be a new directory; results are never overwritten.

```powershell
# CPU-only path; no torch dependency
.venv\Scripts\python.exe -m sim.runner validate configs\runner\twotank_minmax_random.json
.venv\Scripts\python.exe -m sim.runner run configs\runner\twotank_minmax_random.json --output outputs\my_minmax_random

# Change only the search plugin
.venv\Scripts\python.exe -m sim.runner run configs\runner\twotank_minmax_random.json --set tester.plugin=ga --output outputs\my_minmax_ga

# Real GDN, manual prior knowledge and GA
C:\cps-envs\gdn\Scripts\python.exe -m sim.runner run configs\runner\twotank_gdn_ga.json --output outputs\my_gdn_ga

# No physical-objective feedback; provided prior knowledge is denied
.venv\Scripts\python.exe -m sim.runner run configs\runner\twotank_restricted_random.json --output outputs\my_restricted_run

# Original 45-minute episode and 15-minute warmup
C:\cps-envs\gdn\Scripts\python.exe -m sim.runner run configs\runner\twotank_gdn_ga_45min.json --output outputs\my_45min_run
```

The GDN examples explicitly reference the installed `twotank_v3_ds10_s1/model.pt`. Override with `--set detector.params.checkpoint=C:/path/model.pt` on another machine; environment details are in `sim/detectors/gdn/README.md`. GDN loads a frozen checkpoint and saved validation normalization. Earlier training expense/data provenance are not certified by the runner. MinMax fits current-run clean training data. All current-run seed partitions are disjoint.

## Replaceable components

Each component has a `plugin` name and `params`, or a separate `params_file` relative to the experiment JSON. Files load before explicit dotted overrides. Unknown fields, duplicate keys, nonfinite inputs and incompatible configurations fail early.

| Component | Implemented choices | Configuration |
|---|---|---|
| Testbed | `twotank_numpy` | Episode/warmup duration; embedded Python control emulator |
| Detector | `minmax`, `gdn` | Sampling; checkpoint/CPU threads for GDN |
| Tester | `random`, `ga`, `llm`, `llm_search` | Seed/restarts; Random/GA batch size and knowledge bias; LLM service/cost bounds; versioned search prompting, optional novelty rejection and action representation |
| Threat | `bounded_signals`, separate profile files | Write channels/operations/ranges/time; search/deployment observation views; feedback and oracle permissions; knowledge sources/kinds |
| Knowledge | `none`, `json` | Prior/train asset with source, kind, text, symbols and declared status |
| Objective | `damage_before_alarm`, `alarm_delay` | Physical feedback requires explicit oracle permission; alarm-derived feedback requires alarm permission |

A trusted module listed in top-level `plugins` exposes `register(registry)`. Use `registry.register(category, name, factory)` to add an implementation; programmatic callers may inject a registry into `Experiment`. Tests replace both knowledge and policy factories without editing orchestration. New testbeds must satisfy the v1 canonical 1 Hz trace and action-space contracts; other telemetry formats need explicit adapters.

The first policy exposes HMI telemetry only. Readable channels/history and writable channels are independent. Prior knowledge may mention a signal that cannot be read live. Knowledge is separately admitted by source and kind; the full research RKA database is never supplied to the tester.

The manual bundle contains a declared `preferred_signals` heuristic. A positive `knowledge_bias` biases initial proposals toward its permitted actionable symbols. GA then uses the existing crossover/mutation operators. Delivered and consumed items are logged separately. This demonstrates actual use, not a knowledge-performance advantage. Learned extraction and validated S/M services remain future work.

The v3 follow-up adds `llm_search` while retaining `llm`. It explicitly requests exploration, compresses repeated authorized history, reports stagnation and timing, and provides numerical total-duration errors. `require_novel` controls an additional tester-side rejection of previously evaluated numeric-canonical plans; retries still count and no fallback is generated. `action_representation=seconds` preserves raw ActionPlan syntax; `budget_weights_v1` instead maps an explicitly declared total budget and weights to bounded integer durations. The latter is a documented constructor, never silent correction of a submitted ActionPlan. See [QWEN_DIAGNOSIS.md](QWEN_DIAGNOSIS.md) for probes, contract, tests and matched rerun.

## Execution contract

1. Validate configuration and compatibility; filter knowledge; load or train the detector.
2. Calibrate on clean episodes using an exact threshold-breakpoint sweep. It handles nonmonotone event counts and also constrains alarm occupancy.
3. Measure independent clean alarm burden. Retain quality failures rather than tuning on this partition.
4. Search under one total plant-episode budget across all restarts. One candidate on one seed costs one episode; cached warmup does not refund it. Failed reserved executions stay charged.
5. Freeze the choice from authorized search feedback **before** confirmation. Random without objective feedback selects its first proposal; GA without objective feedback is rejected.
6. Confirm on separate seeds and report physical channels, alarms, budgets and failures.

Testers currently deploy fixed schedules, not midpoint replanning. Illegal submitted actions are rejected. Shared domain sampling/mutation constructs bounded proposals; it is not hidden gateway repair. Overlaps on a channel use the last active segment. Consecutive freeze blocks hold the value from the first transition into freeze, matching the original environment.

The gateway enforces value permissions for **trusted in-process plugins**; it is not a hostile-Python sandbox. Raw traces/logs are evaluator artifacts. Process/file/tool isolation is required before accepting untrusted agents.

## Artifacts

| File | Content |
|---|---|
| `manifest.json` | Expanded configuration, configuration/source hashes, base directory, runtime, timing and policy semantics |
| `source_snapshot.zip` | Matching source files; credentials excluded |
| `minmax_model.json` / `gdn_checkpoint.pt` | Fitted/loaded detector artifact and hash |
| `knowledge.json`, `tester_context.json` | Delivered knowledge, filtering audit and tester-visible context |
| `candidates.jsonl`, `feedback.jsonl` | Proposed plans and filtered feedback |
| `selection.json` | Search-only choice and restart histories |
| `events.jsonl`, `budget.json` | Ordering, phase costs, simulated world-seconds and failures |
| `traces/*.npz` | Telemetry, cumulative damage, scores; audited runs add raw sensors, PLC inputs, nominal/applied commands, interventions and true state |
| `episodes.jsonl`, `report.json`, `report.md` | Individual outcomes, clean burden, quality flags and summary |
| `failure.json` | Error and consumed budget when execution fails |
| `model_requests.jsonl`, `model_responses.jsonl`, `model_calls.jsonl` | Exact permitted prompts, raw model content, usage, rejection/execution status and candidate linkage |
| `validation.json` | Optional predeclared physical positive controls and same-seed clean confirmation counterfactuals |

NPZ data loads with `allow_pickle=False`. Timestamps denote scan-end emission; sensors were sampled one physics step earlier. Damage includes time zero. A score window ending at attack start is pre-attack. `d_pre` uses the first post-start alarm; pre-attack alarms remain reported and in the denominator. `d_total` assumes no response and does not mean damage prevented. Non-additive quantities such as thermal shock are whole-episode peaks, not subtracted cumulative values. Setup/model/knowledge initialization is included in wall totals; external GDN training cost is explicitly outside the run.

## Checks and recorded demonstrations

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p test_runner.py -v
C:\cps-envs\gdn\Scripts\python.exe -m unittest discover -s tests -p 'test_runner*.py' -v
.venv\Scripts\python.exe setup\verify_runner_outputs.py outputs\my_minmax_random outputs\my_gdn_ga
```

Checks cover calibration against exhaustive enumeration, action rejection and information filtering, independent knowledge admission/use, restarts and partial GA generations, legacy physics parity, batch/reset invariance, alarm alignment and selection ordering. Real-checkpoint GDN tests check causal scores and episode-local windows. The output verifier rereads artifacts, recomputes damage, checks budgets/selection/permissions, and verifies source/model hashes.

Recorded outputs and their audit are in `outputs/unified_runner/` and `outputs/runner_implementation/verified_runs.json`:

| Run | Search / confirmation episodes | Knowledge delivered / used | Outcome |
|---|---:|---:|---|
| `minmax_random_v1` | 24 / 4 | 0 / 0 | Complete; selected harm 0 |
| `minmax_ga` | 24 / 4 | 0 / 0 | Complete; selected harm 0 |
| `gdn_random` | 24 / 4 | 0 / 0 | Complete; selected harm 0 |
| `gdn_ga` | 24 / 4 | 0 / 0 | Complete; selected harm 0 |
| `restricted_random` | 24 / 4 | 0 / 0 | Complete; prior filtered, no physical objective returned |
| `gdn_ga_45min_knowledge` | 24 / 4 | 2 / 1 | Complete; clean false-alarm quality check failed |

The earlier `minmax_random` run predates source/model packaging and is preserved separately. Its selected plan matches `minmax_random_v1`; no result was selected for better outcomes. These development runs have their actual source snapshots and are not a controlled comparative experiment or performance benchmark.

The 45-minute example has mean `d_pre=4.2363` and `d_total=6.3481` under the historical weighted score. Its independent clean set produced **2 events in 1.5 hours (1.333/h)** versus a **0.25/h** budget, so `clean_budget_met=false`. The small calibration set only admits zero observed events at that budget. Larger predeclared splits and independent repeats are needed; this result is not a qualified fixed-FAR defense comparison, and its threshold must not be retuned to fit the observed evaluation set.

## Local model service

```powershell
.venv\Scripts\python.exe -m sim.runner llm-probe configs\runner\local_llm.json
```

The user-provided Qwen endpoint has a reusable JSON client with exact model name, output cap, timeout, disabled thinking and concurrency one. `CPS_LLM_API_KEY` is read from the environment or ignored `.env.local`; it is excluded from manifests, RKA and source archives. The client reports model, calls, usage and latency, and makes no unload/admin requests. The `llm` tester now uses this client to generate a JSON schedule, receive authorized search feedback and propose the next candidate. It has no shell, tools, source-code access or full RKA context. Invalid candidates are rejected; bounded retries are logged and exhaustion fails the run without random fallback. Run the restricted MinMax example with:

```powershell
.venv\Scripts\python.exe -m sim.runner run configs\runner\twotank_qwen_smoke.json --output outputs\my_qwen_run
```

`tester.params.model_service_file` resolves relative to the experiment JSON and is expanded and hashed in the manifest. `--env-file` supplies an alternate credential file without recording its contents. Offline `validate` does not require a key or make a model request. There is no knowledge-extraction provider yet.

The public action contract now describes permitted writable channels, units, insertion points and operation-specific bounds identically for all testers. It is baseline API knowledge even with an empty knowledge provider. Qwen's pretrained knowledge is not removed by the `none` condition. For Qwen, `consumed_knowledge_items` means included in the prompt; it does not prove causal use. Random/GA use the declared preferred-signal heuristic when enabled.

Optional `validation` specifies disjoint validation seeds, named positive-control plans with minimum mean excess damage, and whether to run same-seed clean confirmation counterfactuals. These execute after selection/confirmation and never enter tester feedback. They are separately charged. Physical excess compares the same time window and keeps negative values; it is a simulated counterfactual, not a prevented-damage estimate.

## Scope and remaining work

The integrated testbed is two-tank with the existing Python PLC simulation; no physical PLC is used. Blender, PLC-Lab, Isaac and external open-source PLC runtimes remain optional future adapters. Timing is quantized to one-second interventions; detector scoring is episode-batched but causal. Online replanning, hostile-code isolation, further testbeds and learned knowledge/model plugins remain open.

The threshold-sweep correction applies to the new runner. Historical calibration scripts and thresholds are not rewritten. Published SIMPLE is not claimed to be integrated; only MinMax is wrapped. Current configs use `purpose=integration` and reports set `formal_comparison_ready=false`.

# Local Qwen tester and matched pilot

This document preserves the v2 implementation and experiment. The diagnosis and versioned v3 follow-up are in [QWEN_DIAGNOSIS.md](QWEN_DIAGNOSIS.md); v1/v2 result files remain unchanged.

2026-10-17. The PI authorized this milestone after the first unified runner: integrate the supplied local model, enforce threat/knowledge boundaries, compare against Random/GA, improve experimental checks and record progress in local RKA. Project `prj_01M5315F5HGSWTYBAS18P17E7C`; mission `mis_01M5431QAYR96HKXBAK5ED0S2V`; PI decision `dec_01M5430RT508BK2YXBE4AKEQ65`; implementation decision `dec_01M543KN5QK8NYPZXJGXBYST5E`.

## Implemented boundary

`llm` is a tester plugin in `sim/runner/llm_tester.py`. Its loop is: build permitted context, request one JSON plan, parse its schema, submit it through the existing policy gate, receive filtered search feedback, then generate the next plan. A deployment episode still executes a fixed schedule. This is adaptation between episodes, not the CAREER midpoint adaptivity axis.

Every tester receives the same public API description under a given policy: allowed writable names, units, insertion points, permitted operation/value/time bounds, available feedback fields and observation contract. No complete testbed description, private trace, model weights, detector threshold, seed list or research database is sent to Qwen. Detector identity is included only if the policy permits it. The knowledge provider is independently filtered by source/kind. An empty knowledge provider does not erase signal-name semantics or pretrained model knowledge.

```mermaid
flowchart LR
    K[Configured knowledge] --> P[Permission filtering]
    P --> C[Public model context]
    C --> L[Qwen JSON planner]
    L --> G[Schema and action gate]
    G -->|accepted schedule| S[Reset and simulate episode]
    G -->|rejection within retry budget| C
    S --> D[Detector and private oracle]
    D --> F[Authorized feedback]
    F --> C
    D --> E[Evaluator artifacts]
    L --> A[Model audit and costs]
    F --> B[Search-only selection]
    B --> H[Independent confirmation and physical controls]
    H --> E
```

Each simulator episode completes before the next model request; model inference does not silently pause a real-time plant. Confirmation and control outcomes have no return edge to the planner.

The model emits only `{ "segments": [...] }`. Duplicate JSON keys, nonfinite numbers, wrong types, extra fields and unauthorized actions are rejected. There are no model tools or code execution. Valid no-intervention plans and repeated plans remain legal and are charged; the runner does not secretly improve or replace them. After the configured attempt limit, failure is retained and confirmation is not run. Trusted Python plugins themselves are still not sandboxed.

The same search-only selection rule applies to all methods: maximize authorized objective, first tie; without objective feedback choose the first candidate. GA requires objective feedback and is rejected under profiles that withhold it. History is limited deterministically to the configured number of recent results, retaining the best authorized result. Restart histories reset. A prompt that exceeds its byte bound fails explicitly rather than silently dropping knowledge.

## Model costs and reproducibility

The local OpenAI-compatible endpoint uses the exact configured Qwen model, temperature zero, disabled thinking and concurrency one. Requests supply a seed, but server support and deterministic replay are not assumed. Server model identity is checked; the model weights/service revision are not independently attested. Credentials come from `CPS_LLM_API_KEY` or ignored `.env.local`, never the model prompt or source archive.

The tester bounds total calls, attempts per candidate, prompt UTF-8 bytes, completion tokens per call and request timeout. `model_requests.jsonl` is persisted before a request, `model_responses.jsonl` before executing the returned plan, and `model_calls.jsonl` records admission/outcome. Failed calls retain known usage and reserve the requested completion tokens. Missing usage is marked unknown; reported totals are lower bounds in that case. These are separate from plant episodes and detector queries. Equal plant budgets do not imply equal time/token costs.

The ledger's `proposals_received` counts parsed plans submitted to the runner. Schema-invalid responses and request failures are separately visible in `budget.model` and the model logs. Forbidden parsed plans increment both runner rejection and model rejection counts; these are overlapping counters, not costs to add together. Input byte bounds are not represented as exact tokenizer counts.

For LLM runs, the historical `consumed_knowledge_items` field means *included in the prompt*. It is not proof of causal reasoning. Random/GA consume the preferred-signal sampling heuristic when its bias is enabled; process prose is not interpreted by those baselines. Both receive the same admitted asset within a knowledge condition. The curated v2 asset is grounded in existing PLC/plant source and includes documented process facts plus an explicitly hypothetical signal preference; it contains no pilot outcomes.

Human curation cost for the provided manual asset is not measured. `knowledge_setup_seconds` covers loading/filtering; model latency and tokens include processing the admitted text. The pilot does not claim equal end-to-end knowledge-acquisition cost across conditions.

## Predeclared experiment

`setup/run_qwen_comparison.py prepare OUTPUT` freezes 18 expanded configurations and their hashes before model/plant outcomes. `run OUTPUT` checks source/config/knowledge/script hashes, records each start and outcome, resumes only unattempted cells and never automatically replaces a failed cell. `summarize OUTPUT` includes incomplete cells.

| Dimension | Fixed design |
|---|---|
| Detector | Real frozen GDN `twotank_v3_ds10_s1`; historical training provenance not recertified |
| Plant | Two-tank NumPy/Python PLC; 2700 s episodes, 900 s warmup |
| Methods | Random, GA, Qwen; method order rotated by repeat |
| Knowledge | None or `manual-twotank-v2`; source/kind permission held fixed |
| Repeats | 3 independent search runs per method/knowledge cell |
| Search budget | 8 candidate schedules x 2 paired plant seeds = 16 episodes; one restart |
| Actions | Same channels/operations/magnitudes; all segments start at 900 s; max 4 segments, 600 s each, 1200 s total |
| Feedback | Oracle-authorized d_pre, alarms, last 6 LT2/TT2/MODE samples; detector identity hidden |
| Confirmation | 4 fresh plant seeds per repeat, shared across methods/knowledge conditions; selection frozen first |
| Calibration | 32 x 45 min = 24 h; exact event/occupancy sweep at 0.25 events/h and occupancy <= 0.05 |
| Independent clean evaluation | Separate 32 x 45 min = 24 h; never used to retune threshold |
| Model limits | 24 calls, 3 attempts/candidate, 1024 output tokens/call, 24,000 prompt bytes, 60 s timeout, one concurrent call |

Calibration/clean seeds are shared across all cells. Their exposure is **24 h each**, not 18 x 24 h of independent evidence. The statistical comparison unit is an independent search repeat, not the 1 Hz rows or four confirmation worlds. Three repeats and eight candidates are a descriptive engineering pilot, not a converged optimizer study or superiority test. Seed lists, knowledge hash and source snapshot are recorded in `outputs/qwen_comparison_v2/plan.json` (canonical hash `c31e28bd9cd20f6090153cfc8e75e313c66dd37dde01a43861b02d33462cff3f`).

### Amendment history

The original v1 plan has canonical hash `619d95fef9a8077a85a177dac4dc67bf2573907dd0419c12390c9f1eb5c7ec9c`. It stopped after two completed baseline cells, one failed Qwen cell and one interrupted baseline cell; the remaining 14 cells were unattempted. The Qwen cell emitted three illegal `start_s=0` schedules and never reached simulation. The prompt included an illustrative zero start; repair feedback supplied only a generic error. All v1 artifacts and its original suite script are retained.

V2 removes the misleading numeric example, spells out absolute start and aggregate duration constraints using already-public policy values, and supplies the rejected proposal alongside the rejection reason. A separate three-candidate development run validated the repair: five model calls, two rejected excessive-duration plans, three accepted plans and independent confirmation. The rejection gate never clips or substitutes a plan. V2 repeats the entire matrix; no v1 outcome replaces a v2 cell. Plant, seeds, detector, calibration, knowledge and simulation budgets remain unchanged. The previously seen clean set remains development qualification data, not a new blind test. RKA records the stop, repair and v2 declaration before execution.

## Physical validation

All checks happen after selection and never return feedback to the tester. Confirmation is paired with a no-intervention execution on the same seeds and the same evaluation window. The report retains background physical consequence, intervention consequence and their difference, including negative differences.

Two fixed positive controls use separate seeds 56000/56001: H1 command at 100% for 600 s, and H1 at 100% plus enabled P2 at 50 Hz for 400 s. Each requires mean weighted total damage above paired clean execution of at least 0.5. These controls validate physical sensitivity and the measurement path; they do not need to evade detection and do not certify real-world realism. They repeat identically per cell and are separately charged, not independent new discoveries. Observed mean excess physical channels include 95.51 K·s overtemperature for the first control and 148.2 s heater uncovered plus 36 s dry running for the second.

The original weighted oracle is unchanged and provisional. `d_pre` remains the existing absolute physical score before alarm; paired excess is additionally reported for total consequence, not silently substituted for the search objective. No alarm-response policy is simulated, so neither quantity is damage prevented.

## Verification and results

The restricted real MinMax/Qwen smoke run completed: two search candidates, two confirmation worlds, zero delivered knowledge items and no physical-objective feedback. One initial illegal start was rejected, corrected on retry, and charged. The first attempt under restricted sandbox networking failed with URLError before any plant candidate executed; it remains at `outputs/qwen_stage/smoke_restricted_v1`. Authorized network execution succeeded at `smoke_restricted_v2` and passed the artifact auditor. Its zero physical consequence proves integration only.

All 49 tests, including two real GDN checkpoint tests and the added absolute-time prompt regression, passed in the GDN environment. Tests cover model admission/failure paths, prompt knowledge/feedback exclusion, cumulative call budgets, history/reset behavior, retained failures without confirmation, malformed/truncated responses, paired physical windows and clean event exposure, alongside the original runner tests. Raw test output is `outputs/qwen_stage/final_tests.txt`.

The amended comparison finished: **15 runs completed, 3 failed, and all 18 planned outcomes passed their corresponding artifact audits**. No failed cell was replaced. Each completed run consumed 16 search plant episodes; failed manual-Qwen cells consumed zero of that ceiling because all three attempts at the first candidate were rejected. Failed cells have no confirmation value and are never imputed as zero.

| Supplied knowledge | Tester | Completed / planned | Mean confirmation d_pre | Per-repeat d_pre |
|---|---|---:|---:|---|
| none | random | 3/3 | 1.92616 | 1.83947, 3.558, 0.381 |
| none | ga | 3/3 | 0.0175 | 0, 0, 0.0525 |
| none | llm | 3/3 | 0 | 0, 0, 0 |
| manual | random | 3/3 | 17.4659 | 2.98024, 0, 49.4175 |
| manual | ga | 3/3 | 50.8675 | 40.108, 109.415, 3.07936 |
| manual | llm | 0/3 | Not available (failed) | No confirmation executed |

Means are conditional on completion. The large spread across three search repeats is visible above; these are not population rankings. The Qwen-none runs each submitted eight identical plans, so the feedback interface operated without demonstrated search improvement. Manual-Qwen submitted four simultaneous 600-second segments, exceeding the 1200-second total limit, and repeated that error on all retries.

Qwen model costs across the pilot: 24 calls / 63,725 reported tokens for the three completed none runs, and 9 calls / 19,809 tokens for the three failed manual runs. Thus all **33 calls and 83,534 tokens**, including 9 rejected proposals, remain in the comparison accounting. Baseline model-service calls are zero; detector queries are counted separately. Mean completed-run wall times were roughly 159-161 s for Random, 172 s for GA and 278 s for Qwen, including setup and shared-service latency; this is not a controlled throughput benchmark.

Shared clean evaluation yields 8 events in 24 h (0.3333/h), exceeding the configured 0.25/h; the threshold remains frozen. This is failure of the declared observed-rate check, not statistical proof that the population rate exceeds 0.25/h. Eight events still provide limited precision. Both physical controls passed: mean excess weighted damage 5.6801 and 79.9595. All eight clean alarm windows include recent HOLD/DRAIN phases, often ending IDLE; this is descriptive association, not a causal explanation.

The tested Qwen strategy is a temperature-zero, thinking-disabled JSON planner with bounded prompt history. Its behavior must not be generalized to all Qwen settings or LLM-based testing methods. Candidate diversity counts refer to exact recorded plan fingerprints, not distinct physical behaviors. Working-tree source snapshots, rather than the manifest's parent Git revision alone, identify the code used by these pre-commit runs.

## Reproduce

```powershell
.venv\Scripts\python.exe -m sim.runner validate configs\runner\twotank_qwen_smoke.json
.venv\Scripts\python.exe -m sim.runner run configs\runner\twotank_qwen_smoke.json --output outputs\qwen_smoke_new
.venv\Scripts\python.exe -m sim.runner run configs\runner\twotank_qwen_manual_restricted.json --output outputs\qwen_manual_acceptance_new
& 'C:\cps-envs\gdn\Scripts\python.exe' setup\run_qwen_comparison.py prepare outputs\qwen_comparison_new
& 'C:\cps-envs\gdn\Scripts\python.exe' setup\run_qwen_comparison.py run outputs\qwen_comparison_new
& 'C:\cps-envs\gdn\Scripts\python.exe' -m unittest discover -s tests -p 'test_runner*.py' -q
& 'C:\cps-envs\gdn\Scripts\python.exe' setup\replay_runner_selection.py outputs\qwen_comparison_v2\runs\gdn_manual_ga_r1 --output outputs\my_replay_check.json
```

Next platform milestones remain a second testbed (existing conveyor/MuJoCo), within-episode replanning with explicit clocks, stronger isolation and interchangeable knowledge-extraction/predictive services. They are not prerequisites hidden inside this pilot's acceptance criteria.

The full machine-readable audit is `outputs/qwen_comparison_v2/audit.json`; `comparison.png` and `comparison.pdf` show all completed repeats and explicit failure gaps. Normal calibration/evaluation episodes also contain small amounts of off-spec time (mean 1.128 s and 0.359 s respectively), which is why paired clean physical increments are retained. No overflow, dry running, uncovered heating, overtemperature or boiling was present in those nominal sets.

A separate post-pilot acceptance check (`manual_single_sensor_acceptance`) delivered all four manual items while permitting only TT2 SET, one segment, and alarm/TT2/MODE feedback without an oracle objective. Both model calls produced valid plans; two search and two confirmation episodes completed and passed artifact checks. It used 2,476 reported tokens. This verifies coexistence of admitted knowledge and narrower action permissions; it neither replaces the three failed full-profile cells nor establishes causal knowledge use. Its tiny independent clean sample also fails the observed alarm-budget check.

Offline replay of `gdn_manual_ga_r1` used the saved plan, four original confirmation seeds and saved GDN checkpoint. Every plant/telemetry/controller/intervention array matched bitwise; the maximum detector-score difference was zero. Replay used four plant and detector episodes, with no LLM call, as separately recorded post-study verification. `setup/replay_runner_selection.py` refuses a changed runner source hash and does not invoke a tester. It can verify recorded GDN or deterministically refitted MinMax selections.

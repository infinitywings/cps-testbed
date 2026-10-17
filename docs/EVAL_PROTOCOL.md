# Evaluation protocol: test scenarios and how results are validated

2026-10-15. This doc says how the benchmark builds attacker-vs-detector test scenarios and how a result is
shown to be real rather than an artefact. The literature behind each rule is in
[LIT_AI_ATTACKER_TESTING.md](LIT_AI_ATTACKER_TESTING.md), cited as [B n] (AI attackers) and [C n]
(evaluation methodology). First instance: two-tank station + GDN
([GDN_TWOTANK_BASELINE.md](GDN_TWOTANK_BASELINE.md)); code in `sim/bench`.

Status marks: **done**, **partial**, **todo**.

**Unified runner implementation:** `sim/runner` now enforces a single total search-episode budget across
restarts, independent selection/confirmation, configurable value permissions and an exact alarm-event plus
occupancy calibration sweep. See [UNIFIED_RUNNER.md](UNIFIED_RUNNER.md). Its present runs are explicitly
integration checks, not qualified detector rankings; the long example flags a failed independent clean-FAR
check. The tables below retain the original pipeline's audit status. Historical scripts/thresholds and
published-SIMPLE fidelity were not silently repaired by this new implementation.

**2026-10-17 Qwen extension:** the runner additionally records model calls, invalid proposals, output-token reservations, reported usage and permitted prompt histories. The paired pilot fixes start time, action/feedback permissions, search/confirmation seeds and total plant-episode budgets across Random/GA/Qwen; model costs remain separate. Clean calibration and evaluation each use 32 x 45-minute worlds (24 hours), shared across cells rather than counted as independent repeated exposure. Post-selection physical controls and same-seed clean confirmation measure excess total consequence. See [QWEN_TESTER.md](QWEN_TESTER.md). A clean-budget failure remains a failed qualification; it does not authorize retuning on that set.

**2026-10-16 design revision:** [RESEARCH_DESIGN.md](RESEARCH_DESIGN.md) is the proposed next-study design.
The corrections below clarify claim scope and configurable permissions; they do not change historical data
or certify that the current implementation meets the revised protocol. Backend semantic qualification,
fixed-policy diagnosis and search/measurement crossover precede any new scalability headline.

## 1. The claims the benchmark must support

1. At declared false-alarm budget b, attack method A with stage-specific capabilities C and total budget B
   selects an attack whose fresh-episode damage before alarm is X (with uncertainty). This is an empirical
   finite-budget result, not an upper bound over all possible attacks.
2. Varying capability axis k changes that measured consequence by Y, with other factors held fixed and
   meaningful effect thresholds specified in advance. Positive, negative and unresolved effects are reported;
   greater theoretical capability does not guarantee better finite-budget search.
3. Measure which conclusions persist across fresh plants, detector/search repeats and qualified execution
   backends. Reference execution is a declared comparison anchor, not automatically physical ground truth.

Everything below is there to make these three sentences defensible.

## 2. Threat model and capability axes

The axes follow Teixeira et al.'s (knowledge, disclosure, disruption) decomposition [B19], plus adaptivity and
budget, and the CAREER draft's A/S/M. Each attacker configuration declares a level on every axis. A sweep
varies one axis from a fixed base ("full").

| Axis | Levels | In code | Status |
|---|---|---|---|
| Disruption: which signals it may write | sensors only / commands only / both | `Capability.signals` | done |
| Disruption: magnitude | bias up to 5 % or 30 % of range, SET within 20 % or 100 % of range | `bias_frac`, `set_frac` | done |
| Disruption: timing and extent | 1 vs 4 segments; short (120 s) vs long (600 s) | `max_segments`, `max_duration` | done |
| Disclosure: what it may read | blind (time-triggered) / reads HMI MODE (event-triggered); broader per-signal policies planned | `observe` | partial (two existing modes; general observation gateway todo) |
| Adaptivity (CAREER A) | open loop / revises the rest after the midpoint observation | - | todo |
| Process knowledge (CAREER S) | none / validated process relations (e.g. invariants, INVARLLM) used to keep spoofs consistent | - | todo |
| Model knowledge (CAREER M) | none / validated predictive model that ranks candidate attacks (surrogate) | - | todo |
| Detector knowledge and feedback | existence/type, labels, scores, weights and physical-loss feedback separately configured by stage | current search evaluates true d_pre through the deployed alarm pipeline | partial; current code is a privileged evaluator, not alarm-only search |
| Budget | target queries, total plant executions, restarts, selection/confirmation and compute costs | `--pop --gens --restarts` covers part of the accounting | partial; deployed GA vs random aggregate budget needs repair |

Rules [C18, C16]:

- Detector existence and type are explicit threat-model fields. A canonical evaluation profile may expose
  both, but this is not a universal rule for all work supported by the benchmark.
- Existing `genome.decode` restricts its implemented action parameters. General information restrictions,
  stage-specific oracle access, backend support and actual execution require additional enforcement and audit.
- Keep controlled evaluator experiments with declared offline loss feedback separate from operational
  attacker experiments whose search itself cannot access that feedback.

## 3. Test scenarios

A scenario = plant x detector at a false-alarm budget x attacker family x capability configuration x search
budget, evaluated on fresh episodes.

- **Plants**:
  - two-tank thermal station (`sim/twotank`, numpy ODE): done;
  - conveyor line (MuJoCo C / Isaac, `sim/mujoco`, `sim/isaac`): todo for the detector-in-the-loop part.
- **Episode** (two-tank): 45 min from the canonical reset, warm-up 15 min, attack segments start in
  [15, 25] min, then up to the episode end. One attack per episode [C1].
- **Seed partition** (disjoint by construction):

  | Use | Seeds |
  |---|---|
  | GDN training | 10000+ |
  | scripted test episodes | 15000+ |
  | clean evaluation set | 18000+ |
  | threshold calibration | 19000+ |
  | attack search plants | 21000+ |
  | fresh confirmation plants | 22000+ |

  These describe the original sweep's allocation. Once confirmation outcomes inform method development,
  those seeds are development evidence; allocate a new sealed audit set for the next formal study.

- **Detectors**:
  - GDN, seeds 0-4: done;
  - local simple baselines: implemented; faithful published SIMPLE components and protocol alignment: todo.
- **False-alarm budgets**: 0.125, 0.25 and 0.5 alarm runs per clean hour. Thresholds are calibrated per
  detector model on the calibration set (`sim/bench/calibrate.py`): implementation exists, but the binary
  search assumption for alarm-run counts needs repair and independent realized alarm burden must be checked.
- **Attacker families**:
  - scripted library: done;
  - random search: done;
  - GA: done;
  - GA with observation: done;
  - Bayesian optimisation [B12], RL (PPO, reward = Δdamage - λ score, λ swept for the Pareto front [B1, B25])
    and an LLM planner: todo, in that order.

## 4. Metrics

Primary, per episode and computed on the deployed alarm pipeline: 10 s median downsampling, GDN score,
calibrated threshold [C19-T1, C11].

- **d_pre**: damage from the attack start to the first alarm (the attacker's objective and the headline
  number).
- **d_total**: damage over the whole episode, i.e. with no operator response.
- **detected**, **delay**, and post-alarm damage share = 1 - d_pre / d_total (N/A for zero d_total).
  No operator response is modeled, so this ratio is not demonstrated avoided physical damage.
- **False alarms** per clean hour, measured on the clean set only. Pre-attack alarms in attack episodes are
  reported separately [C10, C7, C12].

Headline presentation:

- Urbina-style curve: best found (and IQM) d_pre at declared search budget against expected time between false alarms, one curve per
  capability configuration [C U16, B17].
- Capability tables: d_pre per axis level with CIs.

Not used as headlines: row-level F1 and point-adjusted F1 [C2, C11]. Secondary, threshold-free detector
quality: VUS-PR [C6] (todo).

## 5. Validating the results

### V1. The damage oracle represents the declared physical consequences

| Check | Status |
|---|---|
| every channel triggered by a designed scripted scenario and zero in clean operation (`sim/twotank/run.py attacks`, `sanity`) | done |
| known physics: interlocks catch single-sensor spoofs; spills are made up | done |
| sensitivity: rank top attacks under ±10 % plant parameters; a finding must not hinge on one parameter value | todo |
| cross-tier agreement where a second implementation exists (conveyor: MuJoCo C vs Isaac vs PLC-Lab, [STACKING_CALIBRATION.md](STACKING_CALIBRATION.md); two-tank: PLC-Lab mirror or Factory I/O) | partial |
| damage weights fixed before the experiments, and results also shown per channel | partial (weights provisional) |

### V2. The data are what we think they are [C12, C7, C1]

| Check | Status |
|---|---|
| clean train vs clean test distributions match. Turrin-style checks found two real bugs: missing make-up water and the continuous protocol | partial (to automate) |
| attack onset randomised; no positional cue; no artefact only in attack episodes (e.g. reset transients) | done (episodes start from the same warm-up) |
| training coverage of normal disturbances (maintenance top-ups, setpoint changes) | todo |

### V3. Detector calibration is fair [C4-C6, C11, C22]

| Check | Status |
|---|---|
| thresholds only from clean calibration episodes, per detector seed, at declared budgets | done |
| realised false-alarm rate on the separate clean evaluation set reported against the budget | partial |
| spread of the calibrated threshold across seeds reported (GDN: 9.4-27.0 at 0.25/h) | done |
| equal tuning budget for every detector | todo (no tuning yet) |

### V4. The attacker is strong enough [C18, C19, B lessons]

| Check | Status |
|---|---|
| beats random search at equal budget, and the scripted / simple attacks (replay, constant bias, ramp, generic concealment [C17]) per episode | partial (random and scripted done) |
| convergence: best-so-far curve plateaus; restarts agree | partial (2 restarts, curves logged) |
| nested capabilities: compare fixed-budget curves/restarts and retain known feasible weaker attacks with acquisition cost counted; do not rerun until the preferred ordering appears | todo |
| no-detector optimization and weak-detector controls under the same capability/budget; d_total of the selected attack is not the optimized no-detector maximum | partial (same-attack d_total available) |
| rediscovery of known weaknesses (the stealthy TT2 class found by the GA) | done |
| reward = evaluation criterion (d_pre on the deployed alarm pipeline) | done |
| several attacker families (search, BO, RL) | todo |

### V5. The numbers are statistically sound [C20-C22]

| Check | Status |
|---|---|
| search plants and fresh plants disjoint; report the drop from search to fresh (winner's curse; the first test went 59.8 -> 2.8) | done |
| paired design: every detector / capability evaluated on the same fresh seeds | done (16 fresh seeds) |
| paired effects and IQM with intervals over appropriate independent runs; predeclared engineering margin for superiority/equivalence, with unresolved outcomes allowed | partial (current analysis resamples plant seeds of selected attacks; full uncertainty accounting pending) |
| number of fresh seeds by power analysis for the effect sizes claimed | todo |
| variance sources represented: detector seed, calibration data, attacker seed, plant seed | partial (several seeds used; calibration dataset fixed, full nested design pending) |

### V6. The result transfers [C28, C29, C36, B lessons]

| Check | Status |
|---|---|
| detector transfer: attacks found against GDN seed 0, scored against seeds 1-4 at their own thresholds | done (in the sweep) |
| plant randomisation during search, so attacks do not exploit one plant (8 search plants with different pump wear and ambient) | done; parameter randomisation to extend |
| real-time / timing robustness: replay top attacks through the soft-PLC over MQTT with real jitter (two-tank "virtual plant" mode) | todo |
| higher-fidelity confirmation on a pre-registered sample covering all capability levels, not just the best: PLC-Lab mirror (before the trial ends 2026-10-30) or Factory I/O + S7-1200; report the transfer rate and the failures | todo |

## 6. Baselines (all at the same false-alarm budgets)

- **Detectors**:
  - random score [C2];
  - raw input / distance from the training mean [C2, C7];
  - SIMPLE: MinMax, Gradient, Steadytime, Histogram [C10];
  - GDN.
  - GDN is credible only if it beats these on d_pre under attack.
- **Attackers**:
  - none;
  - scripted library;
  - replay;
  - constant bias;
  - ramp;
  - generic concealment [C17];
  - random search at equal budget.

## 7. Proposed order of work after the first sweep

1. Repair budget accounting, calibration assumptions and baseline attribution; run data/permission checks.
2. Qualify backend semantics, then compare a fixed policy corpus across executions.
3. Separate search-backend effects from measurement-backend effects with the crossover in RESEARCH_DESIGN.md.
4. Compare all-reference, top-k, stratified-random, standard multi-fidelity and comparison-directed confirmation
   under matched resource accounting and a separate final audit.
5. Add observation-consuming policies, midpoint revision A and then knowledge/model services S/M under the
   same contract. LLM model choice is needed only when that implementation is scheduled.
6. Freeze the core method and test new task onboarding plus selected network/physical validation. Third-party
   model/tool integration and further attacker families should serve these experiments rather than block them.

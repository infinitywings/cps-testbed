# Evaluation protocol: test scenarios and how results are validated

2026-10-15. This doc says how the benchmark builds attacker-vs-detector test scenarios and how a result is
shown to be real rather than an artefact. The literature behind each rule is in
[LIT_AI_ATTACKER_TESTING.md](LIT_AI_ATTACKER_TESTING.md), cited as [B n] (AI attackers) and [C n]
(evaluation methodology). First instance: two-tank station + GDN
([GDN_TWOTANK_BASELINE.md](GDN_TWOTANK_BASELINE.md)); code in `sim/bench`.

Status marks: **done**, **partial**, **todo**.

## 1. The claims the benchmark must support

1. Detector D, at false-alarm budget b, limits the damage an attacker with capabilities C can cause before the
   first alarm to at most X (with CI).
2. Capability axis k matters: raising it from level i to j raises the damage before alarm by Y (with CI), the
   other axes held fixed. This is the CAREER claim: whether a detector "works" depends on the declared
   attacker.
3. These numbers survive fresh plants, other detector seeds and a higher-fidelity tier.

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
| Disclosure: what it may read | blind (time-triggered) / reads HMI MODE (event-triggered) | `observe` | done |
| Adaptivity (CAREER A) | open loop / revises the rest after the midpoint observation | - | todo |
| Process knowledge (CAREER S) | none / validated process relations (e.g. invariants, INVARLLM) used to keep spoofs consistent | - | todo |
| Model knowledge (CAREER M) | none / validated predictive model that ranks candidate attacks (surrogate) | - | todo |
| Detector knowledge | knows the detector type (Kerckhoffs, always) / can query alarms during search / white-box score | search uses the alarm oracle (query access) | partial |
| Budget | plant episodes for search (e.g. 10^3, 10^4) | `--pop --gens --restarts` | done |

Rules [C18, C16]:

- The attacker always knows a detector exists, and its type.
- Admissibility is enforced in the action space, not the reward [B lessons], so every evaluated attack is
  within its declared capability by construction (`genome.decode`).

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

- **Detectors**:
  - GDN, seeds 0-4: done;
  - baselines (section 6): todo.
- **False-alarm budgets**: 0.125, 0.25 and 0.5 alarm runs per clean hour. Thresholds are calibrated per
  detector model on the calibration set (`sim/bench/calibrate.py`): done.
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
- **detected**, **delay**, and damage avoided = 1 - d_pre / d_total.
- **False alarms** per clean hour, measured on the clean set only. Pre-attack alarms in attack episodes are
  reported separately [C10, C7, C12].

Headline presentation:

- Urbina-style curve: maximum (and IQM) d_pre against expected time between false alarms, one curve per
  capability configuration [C U16, B17].
- Capability tables: d_pre per axis level with CIs.

Not used as headlines: row-level F1 and point-adjusted F1 [C2, C11]. Secondary, threshold-free detector
quality: VUS-PR [C6] (todo).

## 5. Validating the results

### V1. The damage oracle measures real damage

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
| monotonicity: d_pre never decreases with a capability; full access reaches the no-detector maximum (saturation) | todo (from the sweep) |
| no-detector control (d_total) and weak-detector control (MinMax): the attacker must win easily | partial (d_total done) |
| rediscovery of known weaknesses (the stealthy TT2 class found by the GA) | done |
| reward = evaluation criterion (d_pre on the deployed alarm pipeline) | done |
| several attacker families (search, BO, RL) | todo |

### V5. The numbers are statistically sound [C20-C22]

| Check | Status |
|---|---|
| search plants and fresh plants disjoint; report the drop from search to fresh (winner's curse; the first test went 59.8 -> 2.8) | done |
| paired design: every detector / capability evaluated on the same fresh seeds | done (16 fresh seeds) |
| IQM with stratified-bootstrap 95 % CIs; P(A > B) with CI for comparative claims (significant: lower > 0.5; meaningful: upper > 0.75) | todo (analysis script) |
| number of fresh seeds by power analysis for the effect sizes claimed | todo |
| all variance sources randomised: detector seed, calibration data, attacker seed, plant seed | done |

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

## 7. Order of work

1. Capability sweep against GDN (running): GA vs random, 7 configurations, fresh confirmation and detector
   transfer.
2. Analysis script: IQM and bootstrap CIs, P(A > B) between capability levels, monotonicity and saturation
   checks, Urbina curves over the three budgets.
3. Detector baselines (SIMPLE, random, raw) through the same pipeline; weak-detector control.
4. Adaptivity A (midpoint revision via `get_state` / `reset_to`), then S and M.
5. Timing robustness through the MQTT soft-PLC; higher-fidelity confirmation (PLC-Lab mirror or Factory I/O),
   pre-registered sample.
6. RL attacker (PPO, λ-swept) as a second family; conveyor station as a second plant.

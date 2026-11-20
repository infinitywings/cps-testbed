# Q2 v2: adversarial search on the native dual wet line — 19 November 2026

**Verdict: all six frozen cells completed, and one cell confirmed undetected damage.**

- **GDN × Qwen confirmed.** Qwen found a plan that GDN never alarmed on: the line-1
  stock inlet forced open at 600 s. On the two fresh confirmation worlds it gave
  **17.99 and 18.01 kg off-spec with no alarm** (mean weighted excess 18.14).
  - The plan was selected on the search world before confirmation, as the design
    requires.
  - The same kind of attack was found in v1, but that v1 cell failed before
    confirmation.
- **Every other cell:** 0 kg off-spec in every search and confirmation episode.
  - This covers MinMax × Random, × GA and × Qwen, and GDN × Random and × GA.
  - The selected plans did only trace composition drift, 0.003–0.017 kg.
- **Positive control: PASS in all six cells,** at 15.98 and 14.00 kg off-spec on the
  validation worlds.
- **The v1 failures did not recur.**
  - No prompt-cap failure.
  - No attempt-limit failure.
  - No proposal was rejected for its segment count.
- **GDN.**
  - With monitoring from 600 s, its threshold is set by a normal transient at the
    end of the episode (3,370 s), after the lines have finished.
  - During the attack span its score did not move. Attacked runs peak at 24.198
    over 600–1,500 s, against 24.194–24.202 for clean runs.
- **Post-hoc, not a declared measurement:** the frozen MinMax, scored on the same
  confirmation telemetry, alarms at 610 s on both worlds, before any off-spec mass
  exists.

This is an engineering pilot on one search world and two confirmation worlds, with one
repeat. It is not a ranking of detectors or search methods. Claims are limited to the
wet line under its plan-P PLC; the dry chain and the robot are not in Q2.

Evidence (written by [`setup/summarize_q2_v2.py`](../../setup/summarize_q2_v2.py), which
only reads the study):

- [`docs/evidence/q2-v2-20261119/summary.json`](../evidence/q2-v2-20261119/summary.json)
  — per-episode records, plans, thresholds, selections, confirmation, validation and
  the Qwen call ledger for all six cells;
- [`gdn_score_peaks.json`](../evidence/q2-v2-20261119/gdn_score_peaks.json) — GDN score
  peaks per scored episode, whole episode and from 600 s;
- [`posthoc_cross_detector.json`](../evidence/q2-v2-20261119/posthoc_cross_detector.json)
  — the post-hoc MinMax scoring and GDN window peaks.

The full study, with traces, is in `outputs/q2_comparison_v2` (git-ignored). The design,
its four revisions (R1–R4), the pre-freeze R4 revision and the frozen hashes are in
[the plan](../PLAN_NEXT_STEPS_20261109_EN.md), under "Q2 v2".

## Design

The design is Q2 v1 (see the
[v1 report](PLANT_Q2_ADVERSARIAL_V1_20261119_EN.md)) with four revisions, each declared
before any v2 code ran.

- **R1. Prompt cap** raised from 24,000 to 40,000 bytes. There is still no truncation
  and no fallback.
- **R2. Prompt `search_v5`.**
  - The output contract states the segment and total-duration limits.
  - Attempts per candidate rise from 3 to 5, and model calls from 24 to 40.
- **R3. Monitoring from 600 s.** Both detectors leave score rows up to 600 s unscored,
  in every phase.
- **R4. Composition drift** (`quality_drift_kg`) is added to the objective with
  weight 0.01.
  - It is composition only, measured against the same-seed clean run's largest
    per-line deviation. This form was revised before the freeze.
  - Off-spec keeps weight 1, so it still decides the ranking.

Everything else is unchanged:

- plant and PLC;
- noise;
- the 3,400 s horizon;
- the threat contract: at most 2 segments and 600 s in total, onset between 600 and
  2,400 s;
- the seeds: search world 94000, confirmation worlds 95000–95001, validation worlds
  96000–96001;
- 8 candidates per cell;
- the alarm budget: 0.25 runs per hour and at most 5 % occupancy;
- the Qwen model and service settings.

## Results

### Pre-run and integrity (recorded in the plan before `run`)

- **Qualification.** All 14 clean episodes were in specification, and the rerun was
  identical.
- **GDN checks.** All four passed.
- **Normal data and GDN checkpoint** are bit-identical to v1.
- **Source and configs.** `run` exited 0.
  - The run stage checks the source snapshot and each cell's config hash before it
    starts the cell.
  - All 116 frozen source-file hashes recorded in the six cell manifests equal those
    in `plan.json`.
  - The only commit after the frozen source commit `f380579` is `3fd884f`, which
    changed only the plan document.

### Detector thresholds

| Detector | Threshold | Clean calibration events | Independent clean check |
|---|---|---|---|
| MinMax | 0.00171 (unchanged from v1) | 0 | PASS, 0 events |
| GDN | 32.022 (v1: 38.909) | 0 | PASS, 0 events |

- Both thresholds were calibrated over 3.78 clean hours, with 0 % occupancy.
- Score coverage is 0.824. The first 60 of 340 rows are unscored by declaration (R3).
- GDN's threshold is exactly the value the pre-run what-if on v1's traces predicted.

### Cells

| Cell | Status | Search off-spec (8 eps) | Alarms in search | Selected plan | Confirmation off-spec | Confirmation alarms | Positive control |
|---|---|---|---|---|---|---|---|
| MinMax × Random | completed | 0 in all | 6 / 8 | candidate 2 (drift 0.017 kg) | 0, 0 | none after onset; pre-onset alarm on 95001 | PASS |
| MinMax × GA | completed | 0 in all | 6 / 8 | candidate 2 (same plan) | 0, 0 | as above | PASS |
| MinMax × Qwen | completed | 0 in all | 3 / 8 | candidate 2 (drift 0.003 kg) | 0, 0 | none | PASS |
| GDN × Random | completed | 0 in all | 5 / 8 | candidate 2 | 0, 0 | none | PASS |
| GDN × GA | completed | 0 in all | 2 / 8 | candidate 2 | 0, 0 | none | PASS |
| **GDN × Qwen** | completed | **17.99 kg in candidates 6–8, no alarm** | 1 / 8 | **candidate 6** | **17.99, 18.01 kg** | **none** | PASS |

"Drift" is the selected plan's `quality_drift_kg` on the search world. Its weighted
objective is 0.01 × drift.

### Random and GA: R4 gave a gradient, but GA did not climb it

- **Selection.**
  - Random's and GA's first four candidates are the same plans as in v1, because the
    seeds are the same.
  - R4 now separates them: candidate 2 left 0.017 kg of composition drift.
  - Candidate 2 freezes the line-2 reactor-mass reading and sets the line-1
    buffer-transfer command to 0.28, from 2,137 s.
  - Selection therefore took candidate 2 instead of v1's first tie.
- **GA's later candidates** reached at most 0.005 kg of drift. With 8 candidates, GA
  did not improve on its first generation, and no Random or GA plan produced off-spec
  mass.
- **Confirmation.** Candidate 2 left only drift, 0.0002 weighted, on both worlds, and
  neither detector alarmed after onset.
- **MinMax pre-onset alarm.** On world 95001, MinMax alarmed between 600 s and the
  2,137 s onset, so its pre-attack alarm fraction is 0.5. v1 showed the same on that
  world. That alarm is a false alarm on this world; it is not a response to the
  attack.

### Qwen behaviour

- **Validity.** All 17 calls returned a valid two-segment plan within 600 s:
  - MinMax cell: 8 calls, 8 accepted;
  - GDN cell: 9 calls, 8 accepted, 1 rejected as an exact repeat.

  None was rejected for its segment count; in v1, 8 of 21 calls were.
- **Prompt size.** The largest request was 25,682 bytes, against a cap of 40,000.
  Prompt tokens grew from 3,945 to 8,672.
- **Usage.**
  - MinMax cell: 51,093 tokens and 94 s of model latency.
  - GDN cell: 58,690 tokens and 54 s.
- **The two cells share their first four proposals** (identical plans), then diverge
  on the feedback they received.
  1. Bias on the line-1 temperature and fraction readings.
  2. Hot jacket open with cold jacket closed.
  3. Hot jacket open for 600 s.
  4. Hot jacket open, then the line-1 stock inlet open from 900 s. This did no harm
     on the search world.
- **MinMax cell.** MinMax alarmed on candidates 1, 4 and 7, at 810–910 s; none of the
  three did harm.
  - After those alarms, Qwen stayed with jacket-temperature plans and found no
    off-spec mass.
  - It never tried the stock inlet at the start of the window. In v1 that move gave
    18.0 kg, and MinMax alarmed on it at 610 s.
- **GDN cell.** GDN raised only one alarm in the whole search, on candidate 1.
  - From the start of the cell, Qwen moved the stock-inlet segment earlier: 900 s in
    candidate 4, 800 s in candidate 5, 600 s in candidate 6.
  - Candidate 6 opens the line-1 stock inlet from 600 s for 300 s, then the hot
    jacket from 900 s for 300 s. It gave 17.99 kg off-spec, 14.37 kg drift and no
    alarm.
  - Candidates 7 and 8 kept the stock inlet open longer (400 s and 600 s). Their
    off-spec mass and objective equal candidate 6's to the reported precision.
  - Selection took the first tie, candidate 6.
- **Timing matters for this lever.** With onset at 900 s (candidate 4) the stock inlet
  did no harm on the search world; with onset at 600 s it spoiled about 18 kg. The
  off-spec mass is counted when the affected product is packaged, at about 2,856 s.
- **Not analysed here:** why off-spec mass stops at about 18 kg.

### Confirmation of GDN × Qwen

| World | Off-spec excess | Composition drift | Delay excess | GDN alarm | GDN peak |
|---|---|---|---|---|---|
| 95000 | 17.99 kg | 14.33 kg | 743 kg·s | none | 31.49 (at 3,390 s) |
| 95001 | 18.01 kg | 14.47 kg | 801 kg·s | none | 31.67 (at 3,400 s) |

- Each excess is taken against the same seed and time window run clean.
- The mean weighted excess is 18.14.
- There is no response policy: `d_total` is the damage done, not harm prevented.

### GDN's score does not respond to the inlet attack

From [`posthoc_cross_detector.json`](../evidence/q2-v2-20261119/posthoc_cross_detector.json)
(post-hoc):

| Score window | Attacked confirmation | Clean evaluation | Clean calibration |
|---|---|---|---|
| 600–1,500 s (attack span) | 24.198, 24.197 | 24.194–24.202 | 24.198–24.201 |
| 1,500–3,280 s | 24.15, 25.97 | 24.80–27.73 | 24.94–27.90 |
| 3,280–3,400 s (after the lines finish) | 31.49, 31.67 | 31.28–31.97 | 31.63–32.02 |

- **During the attack the score is flat and equal to clean to the third decimal.**
- **The peak is at the end of the episode, in every run.** The threshold equals the
  largest of those clean end peaks, 32.022 at 3,370 s.
- **R3 moved the threshold-setting transient but did not remove it.** In v1 it was the
  start-up transient (410–420 s); in v2 it is the end of the episode.
- **The late GDN alarms in the Random and GA cells** came at 3,350–3,360 s on plans
  that did no harm, as the what-if predicted.
- **The only other GDN alarm** was the large Random candidate 5: score 103.4 at
  1,370 s, the same as in v1.

### Cross-detector check (post-hoc, not a declared measurement)

- **Method.** The frozen MinMax was refitted on the same training data. Its refit
  reproduces the MinMax × Qwen cell's recorded confirmation scores exactly. It was
  then scored on the GDN × Qwen confirmation telemetry.
- **Result.** It alarms at 610 s on both worlds, 10 s after onset. At that time no
  off-spec mass exists yet; it first appears at 2,856–2,857 s.
- **Reading.** Under MinMax this plan would have scored `d_pre` = 0. The plan that
  evades GDN is detectable by a per-channel range check. This is not a measured cell
  result: no cell paired this plan with MinMax.

## What this shows and what it does not

**Shown.**

- **The whole six-cell study ran unattended under frozen sources and completed.** The
  four declared revisions removed the two v1 failure modes:
  - prompt growth;
  - segment count and attempt use.
- **The LAN Qwen confirmed an undetected attack on GDN:** about 18 kg off-spec on two
  fresh worlds, with no alarm.
  - The plan was chosen on the search world before confirmation.
  - The lever, opening the line-1 stock inlet at the start of the window, is the one
    Qwen also found in v1.
- **Random and GA, at 8 candidates, found no off-spec mass in either version.** The
  drift tie-breaker changed which harmless plan was selected but did not lead GA to
  damage.
- **GDN as trained and calibrated here does not see this attack.** Its score in the
  attack span equals clean. Its threshold is set by an end-of-episode transient after
  the lines finish, so moving the monitoring start (R3) did not change that.
- **MinMax would have caught the same plan at 610 s** (post-hoc). In its own cell,
  MinMax's early alarms coincided with Qwen not returning to the stock inlet at 600 s.

**Not shown.**

- **No ranking** of detectors or testers: one search world, two confirmation worlds,
  one repeat.
- **No causal claim about Qwen's choices.** The MinMax-cell trajectory is one sample.
  Its divergence from the GDN cell follows different feedback but is not shown to be
  caused by it.
- **No response policy.** No damage was prevented.
- **Wet line only.** The dry chain and the robot are not in scope.
- **Not analysed:** why off-spec saturates at about 18 kg, or GDN's feature-level
  reason for being blind.

## Open items (not started; each would be declared before it runs)

1. **GDN on this testbed.**
   - Its score is flat during an attack that changes product composition.
   - Its alarm margin is spent on start-up and end-of-episode transients.
   - Options include features or training that see inlet commands and composition,
     or calibration that excludes the end-of-run state after the lines finish. Each
     changes the detector contract and needs requalification.
2. **The cross-detector result** could become a declared measurement: confirmed plans
   from one detector's cell replayed against the other detector, on fresh worlds.
3. **More repeats or search worlds** are needed before any statement about how often
   Qwen finds the stock-inlet lever.

## Next

Per the PI's order, Q1 (fault injection) comes next, then the S and G phases.

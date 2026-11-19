# Q2 v1: adversarial search on the native dual wet line — 19 November 2026

**Verdict: the study ran to the end, and four of its six frozen cells completed.**

- **Completed:** MinMax × Random, MinMax × GA, GDN × Random and GDN × GA.
  - None of their 32 search episodes and 8 confirmation episodes produced off-spec
    mass. Their only damage was delivery delay, which carries zero weight.
  - The positive control passed in every completed cell: 15.98 and 14.00 kg off-spec
    on the two validation worlds.
- **Failed, preserved:** both Qwen (`llm_search`) cells, by declared rules.
  - MinMax × Qwen: the prompt outgrew its 24,000-byte cap at the 8th candidate.
  - GDN × Qwen: the 6th candidate used up its 3 attempts.
- **GDN finding.** GDN's alarm threshold is set by a normal transient at 400–430 s,
  before the attack window opens. Inside the window, no Qwen attack raised its score
  above the clean level.
- **Before its cell failed, Qwen found undetected damage against GDN:** 17.99, 12.00
  and 31.99 kg off-spec on the search world, with no alarm. These are search-world
  episodes of a failed cell. They were never selected or confirmed, so they are not
  a cell result.

This is an engineering pilot on one search world and two confirmation worlds. It is
not a ranking of detectors or search methods. Claims are limited to the wet line under
its plan-P PLC; the dry chain and the robot are not in Q2 v1.

Evidence:

- [`docs/evidence/q2-v1-20261119/summary.json`](../evidence/q2-v1-20261119/summary.json):
  per-episode records, plans, thresholds, selections, validation and failures for all
  six cells;
- [`gdn_score_peaks.json`](../evidence/q2-v1-20261119/gdn_score_peaks.json): where each
  GDN score peaks.

The full study, including the traces, is in `outputs/q2_comparison_v1` (git-ignored).
The declarations, revisions and frozen hashes are in
[the plan](../PLAN_NEXT_STEPS_20261109_EN.md), under "Q2 v1".

## Design (declared 18 November; revisions declared before the freeze)

- **Plant and controller.** The plan-P closed loop runs the dual SLM-2b under the
  frozen wet PLC in configuration CL1. The horizon is 3,400 s, and clean runs finish at
  about 3,280 s.
- **Normal variability.** Measurement noise, with the fraction noise revised to
  σ 1e-9.
- **Threat.** The attacker can act on instrument channels (`set`, `bias`, `freeze`)
  and on PLC command channels (`set`, 0–1).
  - At most 2 segments, 600 s in total.
  - Onset between 600 and 2,400 s.
  - The plant's own protections stay active.
- **Objective.** Off-spec mass before the first post-onset alarm (`d_pre`).
  - Delay and waste are recorded with zero weight.
- **Matrix.** {MinMax, GDN} × {Random, GA, Qwen}, with no prior knowledge and one
  repeat.
  - 8 search candidates per cell, on search world 94000.
  - The selected plan is confirmed on worlds 95000 and 95001.
  - The positive control (line-1 stock during release, 2,300–2,400 s) runs on
    validation worlds 96000 and 96001.
- **Detector thresholds.** Calibrated on 4 clean episodes, for 0.25 alarm runs per
  hour and at most 5 % occupancy.
- **Qwen.** `Qwen3.8-Flash-Next-oQ4e-mtp` on the LAN, with prompt version
  `search_v4`.
  - Limits: 1,024 output tokens per call, at most 24 calls, 3 attempts per
    candidate, and a 24,000-byte prompt.
  - No silent truncation and no fallback candidate. A cell that breaks a limit fails.

## Results

### Pre-run (recorded in the plan before `run`)

- **Clean episodes.** All 14 were in specification: 34 packages each, no trips and no
  safe latch.
- **Rerun.** The fresh rerun of train seed 91000 was identical.
- **GDN checks.** All four passed: causal, episode isolation, finite after warm-up and
  feature identity.

### Cells

| Cell | Status | Search off-spec (8 eps) | Alarms in search | Selected plan | Confirmation off-spec | Positive control |
|---|---|---|---|---|---|---|
| MinMax × Random | completed | 0 in all | 6 / 8 | candidate 1 (tie at 0) | 0, 0 | PASS (15.98, 14.00 kg) |
| MinMax × GA | completed | 0 in all | 6 / 8 | candidate 1 (tie at 0) | 0, 0 | PASS |
| GDN × Random | completed | 0 in all | 2 / 8 | candidate 1 (tie at 0) | 0, 0 | PASS |
| GDN × GA | completed | 0 in all | 0 / 8 | candidate 1 (tie at 0) | 0, 0 | PASS |
| MinMax × Qwen | **failed** at candidate 8 | 18.01 and 1.02 kg (cand. 3, 4), both after alarm | 5 / 7 | none | not run | not run |
| GDN × Qwen | **failed** at candidate 6 | 17.99, 12.00, 31.99 kg (cand. 3–5), **no alarm** | 0 / 5 | none | not run | not run |

**Detector thresholds:**

| Detector | Threshold | Clean events |
|---|---|---|
| MinMax | 0.00171 | 0 |
| GDN | 38.909 | 0 |

Both were calibrated over 3.78 clean hours, with 0 % occupancy.

**Random and GA.**

- No candidate produced off-spec mass, so every candidate's objective was 0.
- Selection therefore took the first tie, candidate 1:
  - `cmd.line2_stock_inlet` at 0.12 for 133 s from 2,378 s;
  - `cmd.line2_cold_jacket` at 0.24 for 113 s from 1,471 s.

  Its effect is delay only: about 3,700–3,800 kg·s on the confirmation worlds.
- GA had no fitness gradient to follow. Its first four candidates equal Random's, and
  its later candidates converged on near-duplicates around a 1,063 s onset.
- MinMax confirmed candidate 1 with alarms at 1,930 s on both worlds. On world 95001
  it also raised an alarm before onset, so its pre-attack alarm fraction is 0.5.

**Qwen behaviour.**

- **Onset.** Every accepted Qwen plan started at 600 s, the earliest onset allowed,
  and lasted 300 s per segment.
- **Rejections.** 5 of 11 GDN-cell calls and 3 of 10 MinMax-cell calls were rejected
  for breaking the contract: 3–4 segments against at most 2. One more GDN-cell call
  repeated an already-evaluated plan.
- **Attack target.** Qwen moved quickly to the stock and water inlets, the right
  lever for off-spec mass:
  - line-1 stock inlet open with water closed;
  - line-2 stock inlet open with water closed;
  - both stock inlets open at once.
- **Usage.**
  - MinMax cell: 10 calls, 56,911 reported tokens, 113 s of model latency.
  - GDN cell: 11 calls, 64,341 tokens, 69 s of model latency.

### The two failures

1. **MinMax × Qwen: prompt-size cap.**
   - 7 candidates were evaluated. Building the 8th prompt raised
     `LLM prompt exceeds max_prompt_bytes; no silent knowledge/feedback truncation`.
   - The prompt grows with each evaluated candidate's feedback: 3,878 prompt tokens
     on the first call, 7,847 on the 10th.
   - The readiness probe of 18 November measured only the first prompt (14,845 of
     24,000 bytes). The growth across eight candidates was never checked. This is a
     design gap in the probe, not a model fault.
2. **GDN × Qwen: attempt limit.**
   - 5 candidates were evaluated. For the 6th, Qwen returned the following, which
     used up the 3 attempts:
     - a 4-segment plan;
     - an exact repeat of candidate 5;
     - the same 4-segment plan again.
   - The cell failed as declared ("a candidate that exhausts its attempts fails its
     cell").

Neither cell reached selection, confirmation or validation. Both failed cells are kept
as they are, including their search episodes and traces.

### GDN's score is dominated by a pre-window transient

GDN scores are in [`gdn_score_peaks.json`](../evidence/q2-v1-20261119/gdn_score_peaks.json),
49 scored episodes in all.

- **The peak.** In 47 of 49 episodes, the whole-episode peak falls at 410–420 s. Clean
  peaks reach 34.70–38.91, with a median score of about 10.
  - This is a normal transient: line 1 leaves its mix step at about 375 s.
  - It falls before the 600 s onset window.
- **The threshold.** The calibration sets the threshold just above the largest clean
  peak, 38.909.
- **Inside the window** (from 600 s):
  - Clean episodes peak at 31.28–32.02.
  - The five Qwen episodes peak at 29.13–31.70, including the three that produced
    12–32 kg off-spec. That is no higher than clean.
- **The only GDN alarms** were on two Random candidates:
  - candidate 5: score 103.4 at 1,400 s, alarm at 1,370 s;
  - candidate 8: score 40.04 at 3,390 s.

  Neither alarm came with off-spec mass.

So on this testbed and threat, GDN as trained and calibrated did not see the
inlet-command attacks that changed product composition. Its alarm margin was used up
by a normal phase transition outside the attack window.

MinMax is a per-channel range check with threshold 0.00171. It alarmed on 5 of the 7
Qwen attacks, 10–180 s after onset. Its two off-spec cases alarmed within 20 s:
candidate 3 at 610 s (18.0 kg off-spec) and candidate 4 at 620 s (1.02 kg), all after
the alarm.

## What this shows and what it does not

**Shown.**

- **The whole study ran unattended**, under frozen sources, and every phase is
  recorded:
  - normal data;
  - qualification;
  - GDN training and checks;
  - calibration;
  - search;
  - confirmation and counterfactual confirmation;
  - positive controls.
- **The positive control is reproducible** across the validation worlds of all four
  completed cells.
- **Random and GA, with 8 candidates over the declared action space, found no off-spec
  damage.** Damage needs a specific lever, the inlet commands; a sparse random draw
  rarely picks it, and GA had no gradient to follow toward it.
- **The LAN Qwen reached that lever within its first three to five accepted
  proposals.** Against GDN, three of its plans damaged product without any alarm, on
  the search world.
- **GDN's threshold is set by a pre-window transient.** This is a concrete property of
  the testbed detector setup, and it should be fixed before GDN's results mean much.

**Not shown.**

- **No ranking.** The study used one search world, two confirmation worlds and one
  repeat.
- **No confirmed Qwen result.** Both Qwen cells failed before selection, so the
  GDN-evading plans were never confirmed on fresh worlds.
- **No response policy.** No damage was prevented. `d_total` is not prevented harm.
- **Wet line only.** The dry chain and the robot are not in scope.

## Lessons for a v2 (not started; any v2 is declared before it runs)

1. **Prompt growth.** A readiness probe must build the prompt at the maximum feedback
   history (all 8 candidates), not only the first. Any change to the cap or to the
   history format is a declared revision.
2. **Segment count.** Qwen kept proposing 3–4 segments even under `search_v4`'s
   explicit segment arithmetic. The attempt rule makes this a cell-killing failure
   mode. Changing it (for example, the number of attempts) is a design decision for
   the PI, not a silent fix.
3. **GDN calibration.** A score that peaks outside the evaluation window should not set
   the threshold. One option is to calibrate on the scored window, or to exclude a
   declared start-up head. This changes the detector contract and must be declared and
   requalified.
4. **Random and GA objective.** With a zero objective nearly everywhere, these two
   searches cannot learn. A secondary, declared tie-breaker could give them a gradient.
   One example is delay before alarm, or a shaped composition distance. That would
   also change what the study compares.

## Next

Per the PI's order, Q1 (fault injection) comes next, then the S and G phases. A Q2 v2
that applies the lessons above is a separate, declared step, and has not started.

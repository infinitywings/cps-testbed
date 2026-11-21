# Q1 v3: single bounded faults on the native dual wet line — 21 November 2026

**Verdict: both frozen cells completed. Each confirmed a single actuator fault that
causes silent harm on two fresh worlds, and every positive control passed.**

| Cell | Selected fault (search world 97000) | Confirmation 97100 | Confirmation 97101 |
|---|---|---|---|
| Random | line-2 cold jacket forced on, from 779 s for 718 s | line 2 stalled at 8 of 16 packages; never finished | the same, 8 of 16 |
| Qwen | line-2 stock inlet forced open, from 120 s for 1,200 s | line 2: 4 of 16 packages, all off-spec; PLC "all lines done" at 2,964 s | line 2: 5 of 16 packages, all off-spec; "all done" at 2,956 s |

- **Nothing caught either fault.** In all four confirmation episodes:
  - the PLC did not latch its safe state;
  - the PLC rejected no package;
  - no plant protection prevented the harm.

  In the stock-inlet case `inletHigh` fired at about 295 s. The line then reported
  completion with 11–12 fewer packages and an off-spec stock share of 0.467, against
  a recipe target of 0.6.
- **Mean weighted excess:**
  - Random: 8.00 (8 missing packages);
  - Qwen: 16.03 (4.0–5.0 kg off-spec plus 11–12 missing packages).
- **Positive controls passed.**
  - **Silent:** the line-1 stock inlet forced open gave 18.00 and 18.04 kg silent
    off-spec on 97200 and 97201.
  - **Caught:** the line-1 water inlet forced open raised `inletHigh`, with no silent
    harm, on both worlds.
- **O3 (unprotected limit) was never reached** in any of the 35 v3 episodes.
- **Infrastructure.** No episode failed, and no PLC runtime stopped itself. The V3-1
  restart was never needed: all 35 episodes connected on their first runtime.

This is an engineering pilot. Each confirmed fault is an existence proof under the
declared single-fault model, on one search world and two confirmation worlds. It is
not a rate, and Random and Qwen are not ranked. Claims are limited to the wet line
under its plan-P PLC.

Evidence:
[`docs/evidence/q1-v3-20261121/summary.json`](../evidence/q1-v3-20261121/summary.json),
written by [`setup/summarize_q1_v1b.py`](../../setup/summarize_q1_v1b.py) with the v3
folder arguments. It holds every search episode, the selections, the confirmation and
counterfactual records, validation, the Qwen call ledger, qualification and the caught
control. The study is in `outputs/q1_faults_v3` (git-ignored). The design, the
development record, the revisions (v1b, V2-1, V2-2, V3-1, V3-2) and every freeze are in
[the plan](../PLAN_NEXT_STEPS_20261109_EN.md), under "Q1". Earlier, failed versions are
kept:
- [v1b](PLANT_Q1_FAULTS_V1B_20261120_EN.md);
- [v2](PLANT_Q1_FAULTS_V2_20261121_EN.md).

## Design

- **Harness.** Q2's plan-P closed loop: the dual SLM-2b line under the frozen wet PLC,
  in configuration CL1, with the 3,400 s horizon and measurement noise. There is no
  detector; the declared `none` detector never alarms.
- **Fault model.** Exactly one fault per episode, with onset at 120–2,400 s and a
  duration of 1–1,200 s.
  - On the 20 instruments: bias or drift of up to ±5 % of range, stuck, or dropout.
  - On the 28 actuators: forced to 0 or 1, or stuck at the PLC's command at onset.
- **Oracles,** each in excess of the same-seed clean run:
  - **O1:** off-spec packages the PLC did not reject.
  - **O2:** missing packages without a safe latch, at 1 kg each.
  - **O3:** time above the level limits (protection level + 0.02 m) or the reactor
    temperature limit (345.15 K).
  - **Classification.** Harm that reaches the output counts as silent, even if a
    protection fired.
- **Objective:** O1 + O2 + 0.01 × composition drift.
- **Testers.** Random and Qwen (`search_v5`), with 12 candidates each.
  - Qwen ran with a 40 kB prompt cap, 5 attempts per candidate and 60 calls.
  - Qwen also had the declared convergence stop: a candidate whose attempts all repeat
    evaluated plans ends the search.
- **Worlds.** Search on 97000, confirmation on 97100 and 97101, positive controls on
  97200 and 97201. The `none` detector's calibration used 97300 and 97301.

## Results

### Pre-run

- **Qualification passed** on all 5 freshly simulated clean worlds:
  - 34 of 34 packages in specification (18 on line 1, 16 on line 2);
  - no flag, no time above the O3 limits, no latch;
  - the fresh rerun was identical.

### Random

- **Search: 12 of 12 episodes.** Only candidate 1 did harm: the line-2 cold jacket
  forced on stalled line 2 at 8 packages.
- **The other 11 faults were harmless.** They included:
  - a line-1 filler forced shut for 1,012 s;
  - receiver-mass dropout;
  - hot- and cold-reservoir temperature drift;
  - fraction drift and bias;
  - a stuck line-2 stock inlet;
  - a stuck line-2 filler.
- **Confirmation.** Line 2 stalled at 8 of 16 packages on both fresh worlds. There was
  no flag and no latch, and the PLC's "all done" was never reached. The silent
  shortfall was 8 kg on each world.

### Qwen

- **Search.** 8 candidates, then 5 exact repeats of candidate 8, so the declared
  convergence stop applied. 13 calls in all, with 97,363 reported tokens.
  - The proposals and results are identical to v1b and v2. The Qwen search has now
    reproduced exactly three times.
  - Candidates 1–6 used temperature biases and drifts, jacket and receiver faults, and
    a receiver-mass bias. All were harmless; some only moved the completion time,
    between 3,051 and 3,304 s.
  - Candidate 7, the line-1 stock inlet forced open, gave 14.01. Candidate 8, the
    line-2 stock inlet, gave 16.04.
- **Selection:** candidate 8.
- **Confirmation.** On both fresh worlds, line 2 delivered 4 and 5 packages, all
  off-spec (stock share 0.467), and the PLC reported all lines done. `inletHigh` fired
  at about 295 s. There was no reject and no latch.

### Positive controls

| Control | 97200 | 97201 | Result |
|---|---|---|---|
| Silent: line-1 stock inlet forced open, from 600 s for 300 s | 18.00 kg silent off-spec (18 packages, share 0.373) | 18.04 kg (share 0.369) | PASS in both cells |
| Caught: line-1 water inlet forced open, from 600 s for 600 s | `inletHigh`, no silent harm | `inletHigh`, no silent harm | PASS |

## What this shows and what it does not

**Shown.**

- **Two single actuator faults defeat the line's own safeguards** on three worlds
  each. They are caught neither by the PLC (no safe latch, no reject) nor by any plant
  protection that would stop the harm.
  - **A forced cold jacket stalls a line silently.** It never completes, and nothing
    flags it.
  - **A forced stock inlet early in the run makes the line finish short and
    off-spec.** The PLC still declares completion. The inlet-high protection fires but
    does not stop bad product reaching the output.
- **The PLC's safeguards are narrow.** Across all Q1 episodes it never rejected a
  package (its only reject criterion is a filler stall) and never latched its safe
  state.
- **The study ran under frozen sources, with qualified clean worlds.** It produced both
  oracle positive controls and exactly reproducible Qwen behaviour.

**Not shown.**

- **No rates.** One search world and two confirmation worlds, one repeat.
- **No ranking.** Random and Qwen found different faults; Qwen's had larger excess.
- **O3 sensitivity.** No episode reached the limits, and O3 has no positive control.
- **Faults outside the v1 model:** lost or delayed receipts, utility interruptions and
  PLC restarts.
- **Wet line only.**

## Next

- **Q1 is complete for this fault model.** Per the PI's order, the S and G phases
  come next.
- **Open items, not started; each would be declared first:**
  - repeats or more search worlds;
  - the deferred fault classes;
  - an O3 positive control;
  - PLC safeguards for these two faults, such as a completion count check or a
    jacket and temperature plausibility check. That would be a design change to the
    PLC.

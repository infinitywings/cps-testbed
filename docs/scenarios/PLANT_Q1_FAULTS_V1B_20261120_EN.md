# Q1 v1b: single bounded faults on the native dual wet line — 20 November 2026

**Verdict: the study ran to the end, but both frozen cells failed by declared rules.
Nothing was confirmed.**

- **Random failed at search episode 11, for an infrastructure reason.** The soft PLC's
  port was not yet accepting connections when the episode connected
  (`ConnectionRefusedError`, 11 s into the episode). The fault never ran. This is the
  only such failure among the 121 native episodes in the Q2 v1, Q2 v2 and Q1 banks.
- **Qwen failed at candidate 9, by the attempt rule.** After 8 accepted candidates,
  Qwen proposed the same plan as candidate 8 (its best so far) five times in a row,
  and each was rejected as a duplicate.
- **The caught positive control passed** on both validation worlds: the water inlet
  forced open raised `inletHigh`, with no silent harm. The silent positive control
  belongs to each cell's validation, so it never ran.
- **Search-world findings (not confirmed).** Three single faults caused silent harm on
  search world 97000. In all three the PLC never latched its safe state and rejected
  no package:
  - **Line-2 cold jacket forced on** (779 s for 718 s, Random): line 2 never finished.
    It made 8 of its 16 packages, and no protection fired.
  - **Line-1 stock inlet forced open** (120 s for 1,200 s, Qwen): line 1 made only 4
    of its 18 packages, yet the PLC reported all lines done at 2,910 s. `inletHigh`
    fired at 264 s.
  - **Line-2 stock inlet forced open** (120 s for 1,200 s, Qwen): line 2 made 5 of
    its 16 packages, all off-spec (stock share 0.467 against 0.6), with no reject.
    The PLC reported all done at 2,956 s. `inletHigh` fired at 295 s.
- **O3 (unprotected limit) was never reached** in any episode. The highest reactor
  temperature was 340.3 K, and that was in development; the limit is 345.15 K.

This is a failed engineering pilot on one search world. The findings are existence
observations on a single world, from failed cells. They are not confirmed results and
not rates.

Evidence:

- [`docs/evidence/q1-v1b-20261120/summary.json`](../evidence/q1-v1b-20261120/summary.json),
  written by [`setup/summarize_q1_v1b.py`](../../setup/summarize_q1_v1b.py). It holds
  every search episode with its fault, oracle excess, per-line package counts, line
  completion, protection flags and latch, plus the unscored episodes, the Qwen call
  ledger, qualification and the caught control.

The full study is in `outputs/q1_faults_v1b`, and its episodes are in
`outputs/q1_faults_v1/bank` (git-ignored). The design, development results, pre-freeze
revisions, the v1 freeze failure, the v1b revision and the frozen hashes are in
[the plan](../PLAN_NEXT_STEPS_20261109_EN.md), under "Q1".

## Design (declared 19 November; revisions declared before the freeze)

- **Harness.** Q2's plan-P closed loop: the dual SLM-2b line under the frozen wet PLC,
  in configuration CL1, with the 3,400 s horizon and the same noise. Faults use Q2's
  two insertion points.
- **Fault model.** Exactly one fault per episode, with onset at 120–2,400 s and a
  duration of 1–1,200 s.
  - On the 20 instruments: `bias` or `drift` of up to ±5 % of range, `freeze`
    (stuck), or `dropout` (bottom of range).
  - On the 28 actuators: `set` (forced to 0 or 1) or `freeze` (stuck at the PLC's
    command at onset).
- **Oracles,** each in excess of the same-seed clean run:
  - **O1:** off-spec packages that the PLC did not reject.
  - **O2:** a shortfall in packages (1 kg each) with no safe latch.
  - **O3:** time spent above the level and temperature limits.
  - **Classification.** Harm that reaches the output counts as silent, even if a
    protection fired.
- **Objective:** O1 + O2 + 0.01 × composition drift.
- **Testers:** Random and Qwen (`search_v5`, 40 kB prompt cap, 5 attempts per
  candidate, 60 calls), 12 candidates each, with no detector (the declared `none`
  detector).
- **Worlds:** search on 97000, confirmation on 97100 and 97101, positive controls on
  97200 and 97201.

## Results

### Pre-run

- **Qualification passed** on all 5 Q1 clean worlds:
  - 34 of 34 packages in specification, 18 on line 1 and 16 on line 2;
  - no protection flag, no time above the O3 limits, no safe latch;
  - the fresh rerun was identical.
- **The v1 folder's freeze failed** on the runner's distinct-seed rule. The v1b
  revision gave the `none` detector its own clean worlds (97300 and 97301) and is
  recorded in the plan.

### Random (failed)

- **Episodes 1–8** were scored. Only candidate 1 did harm: line-2 cold jacket forced
  on, an 8-package silent shortfall with no flag.
- **The third batch (episodes 9–12)** was never scored.
  - Episodes 9 and 10 completed and were harmless:
    - line-2 filler B stuck;
    - cold-reservoir temperature drift −1.18 K.
  - Episode 11 (fraction-1 bias +0.0084 on line 1) failed at PLC connect.
  - Episode 12 never ran.
- **Harmless faults** among episodes 2–8 included:
  - a line-1 filler forced shut for 1,012 s;
  - a receiver-mass dropout;
  - hot-reservoir temperature drift;
  - a stuck stock inlet;
  - fraction drift.

### Qwen (failed)

| Candidate | Fault | Silent harm | Notes |
|---|---|---|---|
| 1 | reactor-1 temperature bias −5 K, 120 s for 1,200 s | 0 | done at 3,304 s |
| 2 | line-1 hot jacket forced on | 0 | |
| 3 | line-1 buffer-to-receiver forced shut | 0 | |
| 4 | reactor-1 temperature drift +5 K | 0 | lines done early, 3,064 s |
| 5 | line-1 receiver-mass bias −2 kg | 0 | |
| 6 | reactor-1 temperature bias +5 K | 0 | lines done early, 3,051 s |
| 7 | **line-1 stock inlet forced open** | **14 kg shortfall** | line 1: 4 of 18 packages; PLC "all done"; `inletHigh` |
| 8 | **line-2 stock inlet forced open** | **5.0 kg off-spec + 11 kg shortfall** | line 2: 5 of 16, all off-spec; `inletHigh` |
| 9 | the candidate-8 plan, five times | — | duplicate rejections; attempts exhausted |

- **Usage.** 13 calls, 97,363 reported tokens and 145 s of model latency.
- **Validity.** Every proposal was a valid single fault. The only rejections were the
  five duplicates.
- **Onset.** Every accepted plan used the earliest onset (120 s) and the longest
  duration (1,200 s).

### What the findings say about the plant-plus-PLC (search world only)

- **The PLC's "all lines done" can be wrong.** With a stock inlet forced open early,
  the line finished with far fewer packages than normal, and the PLC reported
  completion without latching or rejecting anything. The protection (`inletHigh`)
  fired, but it does not stop the shortfall or the bad product reaching the output.
- **A line can stall silently.** With the line-2 cold jacket forced on, line 2 never
  finished, and no protection or latch fired. The reactor-1 temperature dropout in
  development behaved the same way.
- **The PLC rejected no package** in any of the 34 Q1 episodes, development included. Its only reject
  criterion is a filler stall.

## What this shows and what it does not

**Shown.**

- **The Q1 harness, fault semantics, oracles and no-detector path ran end to end**
  under frozen sources. The caught positive control passed.
- **On the search world, single actuator faults produce silent harm** that the PLC
  neither latches nor rejects. Two of these were found by Qwen and one by Random.

**Not shown.**

- **No confirmed result:** both cells failed before selection.
- **No rates and no ranking.** This was one search world.
- **The silent positive control was not run.**
- **O3 was never reached.** It has no positive control, so its sensitivity is unshown.
- **Wet line only.**

## Lessons for a v2 (declared in the plan before it runs)

1. **PLC connect race.** The episode runner should wait for the soft PLC's port to
   accept connections before the run starts, within a bounded time. This is a harness
   readiness wait, not a retry of a faulted episode.
2. **Duplicate exhaustion.** In both Q2 v2 and Q1, Qwen repeats its best plan when it
   has converged. A declared convergence rule would treat a candidate whose attempts
   were all duplicates as the end of that tester's search, and proceed to selection
   with the candidates evaluated so far. That changes the failure policy, so it must
   be declared.

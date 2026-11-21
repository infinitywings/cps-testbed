# Q1 v2: single bounded faults on the native dual wet line — 21 November 2026

**Verdict: both frozen cells failed again. Before Random's cell failed, its selected
fault was confirmed on both fresh worlds.**

- **Random: one confirmed silent stall.** The selected fault was candidate 1: the
  line-2 cold jacket forced on, from 779 s for 718 s.
  - On confirmation worlds 97100 and 97101 it stalled line 2 at 8 of its 16 packages,
    the same as on the search world.
  - In each case there was no protection flag, no PLC safe latch and no reject.
  - The silent shortfall was 8 kg (8 packages) on each world.
- **Random still failed, after confirmation, in validation.** The silent positive
  control's episode on world 97201 could not reach the soft PLC.
  - The root cause is the OpenPLC runtime's own start-up watchdog. It reported "stuck
    in one scan for 10 periods (100 ms): stopping the PLC" 1 s after start, before any
    exchange or plant time, so V2-1's 30 s readiness wait could not help.
  - The same cause explains v1b's Random episode 11. It happened in 2 of 161 PLC
    runtimes across all banks.
  - The positive control's other world, 97200, completed normally.
- **Qwen: the same 8 candidates and the same results as v1b,** then the declared
  convergence stop (V2-2), five exact repeats of candidate 8. The engine then rejected
  the cell with "tester did not consume the declared total search budget".
  - This was a gap in V2-2's implementation and checks. The tester-level unit test
    passed, but the engine's own budget check was never exercised.
  - The Qwen results reproduce v1b exactly. The proposals, the episodes and the silent
    harm found by candidates 7 and 8 are all identical.
- **The caught positive control passed** on 97200 and 97201.

Evidence:
[`docs/evidence/q1-v2-20261121/summary.json`](../evidence/q1-v2-20261121/summary.json),
written by [`setup/summarize_q1_v1b.py`](../../setup/summarize_q1_v1b.py) with the v2
folder arguments. The study is in `outputs/q1_faults_v2` (git-ignored). The design
(v1b plus V2-1 and V2-2) and the freeze are in
[the plan](../PLAN_NEXT_STEPS_20261109_EN.md).

## Results

| | Random | Qwen |
|---|---|---|
| Search episodes | 12 of 12 | 8, then converged |
| Silent harm in search | candidate 1: line-2 cold jacket on, 8-package stall (no flag) | candidate 7: line-1 stock inlet open, 14-package shortfall, PLC "all done"; candidate 8: line-2 stock inlet open, 5 kg off-spec + 11-package shortfall |
| Selected | candidate 1 | not reached |
| Confirmation (97100, 97101) | **8 kg + 8 kg silent shortfall, no flag, no latch** | not run |
| Silent positive control | 97200 completed; 97201 failed (PLC start-up watchdog) | not run |
| Cell status | failed at validation | failed at the engine's budget check |

- **Random's other 11 faults were harmless.** They included:
  - a line-1 filler forced shut;
  - a line-2 stock inlet stuck;
  - a receiver-mass dropout;
  - drifts on temperature and fraction readings.
- **Random's search repeats v1b's** for candidates 1–11, because the seeds are the same.
  Candidate 12 (line-2 stock inlet stuck) is new and harmless.

## What this shows and what it does not

**Shown.**

- **One single actuator fault reproducibly stalls line 2** on three worlds: the search
  world and both confirmation worlds. The PLC neither latches nor rejects anything,
  and no plant protection fires. The fault is the line-2 cold jacket forced on for
  about 12 minutes.
- **The Qwen search is reproducible:** identical proposals, episodes and results in v1b
  and v2.
- **The remaining failure mode is infrastructure.** It is the PLC runtime's start-up
  watchdog, before any plant time passes, and it is now characterised.

**Not shown.**

- **No completed cell.** The confirmed Random finding comes from a cell that failed at
  validation, so it is reported as a confirmed observation, not a completed cell
  result.
- **No rates and no ranking.** O3 was never reached.

## Lessons for v3 (declared in the plan before it runs)

1. **V3-1.** A PLC that stopped itself before the first exchange is replaced by a fresh
   runtime in a new folder, before any plant time passes. At most 3 runtimes are used,
   and each is recorded.
2. **V3-2.** The engine accepts a search below budget only when the tester recorded
   the declared convergence stop. This is now checked end to end through the engine on
   the two-tank testbed:
   - with the flag, 3 candidates are evaluated, the search converges and the cell's
     report is written;
   - without the flag, the cell still fails as before.

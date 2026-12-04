# Goal 2 M1 W5: planned stop (4 December 2026)

Workstream W5 of the [S1 prerequisites declaration](S1_PREREQUISITES_DECLARATION_20261203_EN.md)
(decision D5) adds an orderly planned stop at PLC level for the S1 campaign:

- the cell stops releasing new orders;
- the transfers already in flight complete under their own reservations;
- both wet lines hold at a phase boundary;
- after a declared hold, operation resumes.

The C3 journal restart is exercised at the STOPPED state.

The design below was committed before any implementation. Results follow it. Every behaviour is
opt-in through one plan key. Programs generated from a manifest without the key compile the new
code but never run it, so their behaviour and identities are unchanged.

## Design

### Plan key (opt-in)

The plan's top-level key `planned_stop`:

```
{"declaration": "docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md#design",
 "stop_at_s": <positive number>, "hold_s": <positive number>, "stop_timeout_s": <positive number>}
```

- `sim/materialflow/planned_stop.py` (new) checks the key:
  - exactly these four keys;
  - the declaration literal;
  - finite positive numbers;
  - `stop_at_s` and `hold_s` on the 0.1 s tick grid;
  - `stop_timeout_s` at least 60 s.
- An absent key means the old behaviour. A malformed key is refused by every generator and by the S1 check.

**S1 plan v3.** The new file is `configs/design/robot_packaging_native_line_hfix_s1_v3.json`. It
is v2 plus `planned_stop` and new `id`/`lineage` values:

| Field | Value | Reason |
|---|---|---|
| `stop_at_s` | 5400 | mid-campaign; both lines are joined and orders remain |
| `hold_s` | 300 | |
| `stop_timeout_s` | 3600 | covers a batch charged just before the stop running to its release point |

v2 stays unchanged as W3b's record. `s1_campaign.check_s1_plan` checks the key when it is present.
The campaign length (10,800 s) is not changed. The throughput cost of the stop is measured in the
S1 run, not assumed.

### States (dry part, block C)

`PStopState`: 0 RUN, 1 STOPPING, 2 STOPPED, 3 RESUMING.

**Commands.** A command is a sequence number and a command word (`PStopSeq`, `PStopCmd`), written
by the driver into every transaction once issued. It is applied once: at the top of block C, when
`PStopSeq <> 0` and differs from `PStopAck`, the PLC sets `PStopAck := PStopSeq` and then applies:

| Command | Accepted in state | Effect |
|---|---|---|
| 1 stop | RUN | RUN -> STOPPING |
| 2 resume | STOPPED | STOPPED -> RESUMING |
| anything else, or a valid command in another state | | `PStopRefused := PStopRefused + 1`, no state change |

**Order withholding.** In STOPPING and STOPPED, after block C has built the robot cell's ready list
from the weigher claims and before the cell body runs, the PLC:

- sets `PStopHeldOrders := NReady`;
- sets `NReady := 0`, with `Ready[1..4] := 0` and `Gross[1..4] := 0.0`.

The cell therefore starts no new pick. In every other state `PStopHeldOrders := 0`.

- The cell reads the ready list only in `LOAD` with `L.State = IDLE` (its `_select`). A robot
  cycle in progress, and its unload, therefore run to completion under their own reservations.
- The twin passes an empty candidate set (`cell_control._select` is likewise called only in
  `IDLE`).

**Departure gating (block S).** This is applied after the station permits and before `TI.Step`:

- STOPPING: `SPermit[EXT_A] := FALSE; SPermit[EXT_B] := FALSE`. No new body (order) leaves the
  external boundary zone into a lane. Every body already past `EXT` continues through filling,
  capping and weighing to the next resting point. Staging moves upstream of `EXT` complete; bodies
  queue behind it.
- STOPPED: `SPermit[Z] := FALSE` for all 32 inbound zones, so the inbound line is frozen.
- RUN and RESUMING: no change.

**Not gated:** outbound receiving (`O.Step`), boundary collection (an external actor, with its
own W1 pause), the robot's in-flight messages, the boundary supply of external stock into a
staging zone vacated during STOPPING, and the dose grants (see below). Gating these would
interrupt transfers that already hold reservations.

**In flight.** At the end of block C, after the cell body and its messages, the PLC computes
`PStopInFlight` as a bitmask:

| Bit | Meaning |
|---|---|
| 0 | inbound transfer active (`TI.NActive > 0`) |
| 1 | outbound transfer active (`O.T.NActive > 0`) |
| 2, 3 | capper A, B in a state other than IDLE or DONE (FAULT counts) |
| 4, 5 | filler A, B in CLAMP, LOWER, TAIL, RAISE, UNCLAMP or FAULT |
| 6, 7 | weigher A, B: body present (`Item <> 0`) and not yet claimed (`NOT Permit`) |
| 8 | robot busy: `CellFault <> 0 OR NOT ((Mode = 1 AND L.State = IDLE AND NOT ResetNeeded) OR Mode = 3)` |

A filler in **FILL** (valve commanded, waiting for or receiving its dose) is not a dry in-flight
term. Its dose is a wet-side transfer, and a dose in progress is covered by the wet held
condition (gate C, below). A filler that waits for a dose its receiver cannot give is a resting
state. Counting it would deadlock the stop, because the next batch's release is held by the stop
itself. On resume, the held release proceeds and the fill completes. A station fault (capper or
filler FAULT) blocks STOPPED, so the stop timeout reports it.

**Transitions at the end of block C:**

- STOPPING -> STOPPED when `PStopInFlight = 0 AND PStopWetHeld`;
- RESUMING -> RUN when `PStopWetFree`.

A command and a transition can fall in the same block C.

- The state machine runs only when the program was generated with the key and is not latched.
- A latched program keeps its state.
- Blocks K and S read `PStopState` but never change it.

`PStopWetHeld` and `PStopWetFree` are program BOOLs.

- In the dry-only program, nothing writes them. They are TRUE constants: STOPPED depends on the
  dry mask alone, and RESUMING -> RUN happens in the block C that accepts the resume.
- In plant programs generated with the key, the wet statements write them on every wet transaction.
  Their initial values are FALSE (held) and TRUE (free).

`PStopWet` (output) = bit 0 `PStopWetHeld`, bit 1 `PStopWetFree`.

### Wet hold points (plant programs)

`plc/wet_line/WetLineControl.st` (plan P, frozen) is not edited. The plant generators patch the
lifted `LineRecipe` after the W3b patches:

- `Scan` gains the input `PStopHold`, the internal `PHold`, and the output `PHeldNow` (reset on
  every scan).
- **Charge:** `IF Phase = 0 AND Tn >= StartS AND NOT Hold AND NOT PHold THEN`. No new batch is
  charged.
- **CIP start:** `IF Phase = 0 AND NOT PHold THEN` (`StepCip`). No new CIP starts.
- **Release point:** the W3b phase-7 block becomes
  `IF RHold OR PHold THEN (PHold: PHeldNow := TRUE; RHold: RHeldNow, RHeldSeen as W3b) ELSE (W3b release) END_IF`.
  - A cooled batch stays in the reactor under the cool phase's control, as with the W3b release
    hold.
  - The W3b words count only `RHold` episodes, so they are unchanged by a stop.
- Everything in progress continues to the next of these points:
  - water, stock, mix, transfer, heat, hold, cool, up to the release point;
  - an open release runs to `Reactor <= 1.0`, then `NextStep` takes the line to phase 0, held,
    or 9, done;
  - an open CIP runs to its end (phase 0 or 9);
  - an open buffer discharge (`StepDischarge`) is never gated.

**Wet held condition, per line k** (program body, after both `Scan` calls):

```
W_PHeldK := 0, or Phase + 1 when PHold AND (Phase = 0 OR Phase = 9 OR PHeldNow) AND NOT DOpen [AND head quiet]
```

That is: 1 for wait, 8 for the release point, 10 for done.

**Head quiet (gate C only).** Line 1 uses `W_GA1`, line 2 uses `W_GB2`:

```
State <> 2 AND State <> 4 AND (State <> 3 OR receiver < 0.74775 + 1.0 + 0.25)
```

- States 2 and 4 are a dose in progress and settling. Those complete before the line counts as
  held.
- A request that is waiting (state 3) counts as quiet only while its receiver cannot grant it.
- Once both lines are held, no discharge is open, no release can start and no grant can be
  issued, so the receivers do not change while STOPPED.

The C1 plant program has no grant blocks (external dosing), so its condition has no head term.

The hold flag is `W_PHold := <mode> AND (PStopState = 1 OR PStopState = 2)`. It is written after
the W3b `RELEASE_HOLD_OFF` lines, so gate C still finds that anchor, and passed as `PStopHold`
into both `Scan` calls. After the scans, the wet statements write:

- `PStopWetHeld := W_PHeld1 <> 0 AND W_PHeld2 <> 0`;
- `PStopWetFree := W_PHeld1 = 0 AND W_PHeld2 = 0`.

In RESUMING, `W_PHold` is FALSE, the held words return to 0 on the next wet scan and the
lines restart on that scan.

**Interaction with the W3b release hold.** The two holds are independent inputs to the same
point.

- A batch held by W3b alone behaves exactly as before.
- During a stop, a release that W3b would allow (receiver drained) still waits for the resume.
- A line held by W3b at the release point is also a wet "held" line for the stop.

### Registers

**Dry part.** The plant addresses are identical (the dry part sits at offset 0).

| Word | Name | Meaning |
|---|---|---|
| IW574 | `PStopSeq` | command sequence (0 = none) |
| IW575 | `PStopCmd` | 1 stop, 2 resume |
| QW366 | `PStopState` | 0 RUN, 1 STOPPING, 2 STOPPED, 3 RESUMING |
| QW367 | `PStopAck` | last applied sequence |
| QW368 | `PStopRefused` | refused commands |
| QW369 | `PStopInFlight` | in-flight bitmask (above), as of the last block C |
| QW370 | `PStopHeldOrders` | ready orders withheld in the last block C |
| QW371 | `PStopWet` | bit 0 wet held, bit 1 wet free, as read by the dry part |

- `sim/materialflow/dry_io`: N_IW changes from 574 to 576 and N_QW from 366 to 372. The dry
  words stay below the wet offsets (IW600, QW400).
- The W4 layout is added to `WRITTEN_WORD_LAYOUTS` (`W4_N_IW = 574`, `W4_N_QW = 366`).
- Without the key, every W5 output is written as 0: the status lines are inside `IF <mode>`.

**Wet channel.** Standalone numbering; the plant adds 400.

| Wet word | Plant word | Name | Meaning |
|---|---|---|---|
| QW118 | QW518 | `PQOn` | 1 when the program was generated with the key |
| QW119-120 | QW519-520 | `PQHeld1/2` | `W_PHeld1/2` (held code: 0, 1 wait, 8 release point, 10 done) |
| QW121 | QW521 | `PQHold` | `W_PHold` this wet scan |

- The wet plugin's N_QW in `setup/build_plant_plc.py` changes from 118 to 122.
- `WetPLCClient(..., planned_stop=True)` reads 122 words. Every earlier client keeps its sizes.
- The words are written inside `IF <mode>`.

### Generators

| Generator | Planned-stop mode |
|---|---|
| `setup/gen_dry_plc.py` | from `m['plan'].get('planned_stop')`: `pstop_mode`, plus the constants `zone_ext_a/b` and `cell_idle` (the R2 code of `IDLE`) |
| `setup/gen_plant_plc.py` (C1) and `setup/gen_plant_gc_plc.py` (gate C) | from the same key; the LineRecipe patches and `W_PHold` / `W_PHeldK` / `PStopWet*` statements are always generated, the mode literal decides |
| `setup/gen_plant_c2_plc.py` | refuses the key (C2 is the recorded single-line evidence program) |

- `plan_constants.json` records the mode and the patches.
- A missing or repeated anchor refuses the write.
- The committed programs, regenerated from their recorded manifests (none declares the key),
  change only by the inactive code.

### Twin

- `sim/materialflow/planned_stop.py` (new) holds:
  - the plan-key check;
  - the command, withholding, gating, in-flight and transition logic in the PLC's statement order;
  - the wet held condition and the wet word image, decode and compare;
  - the driver schedule (below).
- `DryTwin` takes the command words in `block_c(..., planned_stop=(seq, cmd))`. Its attribute
  `pstop_wet` (default 3) stands in for the wet flags.
  - `scan_c` applies the command, withholds the candidates and evaluates the transition.
  - `scan_s` overrides the departure permits.
  - `encode` writes the W5 words (zero without the key).
- `RecipePLC.pstop_hold`: per-line flags, class default None, set before `scan`. They gate the
  charge, the CIP start and the release point exactly as above. Without them every statement is
  unchanged.

### Driver schedule

`planned_stop.Schedule(key)`:

- Stop: `(seq 1, cmd 1)` from the first block C with `tick >= round(stop_at_s * 600)`.
- Resume: `(seq 2, cmd 2)` from the first block C with
  `tick >= T_stopped + round(hold_s * 600)`, where `T_stopped` is the first block C tick at which
  the PLC reports `PStopState = 2`.
- The driver fails the run if the PLC does not report STOPPED within `stop_timeout_s` of the stop
  command, or RUN within `stop_timeout_s` of the resume.
- The schedule reads only the PLC's reported state. It never decides a transition.

`DryPLCLoop` (the dry/plant driver) applies the schedule when the manifest's plan declares the
key, and logs `planned_stop` events: issued, stopped, resumed, timeout. In plant mode the twin's
`pstop_wet` is taken from the PLC's `PStopWet` word of the same dry transaction. That word is
the value the block-C transition read: the status lines run in the dry part, and the wet
statements run after the dry part in a program cycle. (Clarified during implementation, before
any run: the earlier text said "of the previous block-C read", which would lag by one transaction
whenever a wet scan falls between two dry transactions.) The wet condition itself is checked
against the wet twin in the wet channel. The parity check below takes `pstop_wet` from the wet
twin instead, not from the PLC.

### Acceptance (launcher `docs/evidence/s1-w5-20261204/launch_w5_v1.ps1`)

Every step logs its exit code; the launcher continues after a failure. All WSL and runtime steps
run inside `Enter-RuntimeLock 'w5'` / `Exit-RuntimeLock` (`setup/runtime_lock.ps1`):

- before taking the lock, the launcher waits on the Windows side until no process command line
  matches `launch_merge_v1`, `m1ea_wait_launch` or `launch_m1ea_`;
- the W3b `Wait-Runtime` check stays as a second guard before each runtime step.
  (Clarified while writing the launcher, before any run: inside the lock the guard waits for any
  `plc_main` and for `launch_merge_v1`, which predates the lock, but not for other `launch_*.ps1`.
  Those take the same lock, so a launcher queued on it would otherwise deadlock with the holder.
  The parity variant also gets a twin-only run on the Windows side before the lock.)

1. **Regeneration and unit tests:**
   - every committed program regenerated from its recorded manifest (robot cell, dry, plant,
     plant C2, plant gate C) equals the committed one (`git diff --exit-code -- plc`);
   - `tests/test_s1_w5_planned_stop.py` (new);
   - `test_s1_w3b_join`, `test_s1_w3a_runner`, `test_s1_w1_parity`, `test_s06p_registers`,
     `test_s01n_v4`, `test_s1_w4_slots` and every `tests/test_materialflow_*`.
2. **Planned-stop variant.** A declared variant manifest (the recorded R4 manifest plus a
   `planned_stop` key) is generated with `gen_plant_plc.py` (C1 plant: R4 dry plus plan P wet),
   compiled and built. The gate-C variant (the gate-C manifest plus the S1 v3 wet keys and
   `planned_stop`) is generated, compiled and built. Its W5 text is checked by the unit test.
3. **Open-loop PLC/twin parity of stop -> STOPPED -> resume** (`setup/check_s1_w5_planned_stop.py`,
   C1 variant):
   - The recorded R4-P1 dry transactions and the recorded DC1 v1 wet rows drive the PLC and the
     twins. The wet rows are offset so that both wet lines are inside a batch when the stop
     arrives. Wet ticks are interleaved before each dry transaction by time.
   - A refused probe command, the stop, the hold and the resume are issued by the schedule.
   - Required:
     - 0 differences over every dry output, every wet output and every appended word;
     - STOPPING, STOPPED and RUN reached;
     - no EXT departure in STOPPING and no inbound departure in STOPPED;
     - each wet line held at a declared point with no charge, CIP start or release during the hold;
     - exactly one refusal.
   - **Restart at STOPPED (C3-style, if feasible).** The runtime is restarted while STOPPED and
     recovered from the journal (`plc_restart`). The recovered outputs must equal the journal and
     the run continues to RUN with 0 differences. If it is not feasible on the C1 plant channels,
     this is reported as not covered.
4. **Identity replays**, with the appended words at zero:
   - R4-P1 replay, gap and repeat;
   - S0-6P end to end (received, diverted, refused);
   - plant C2 build, C2-P1 and both denials;
   - C3-P1 with its six restarts;
   - plant gate-C build.

   Each identity must equal the W1/W3b value. The legacy projections and the C2/C3 chains are
   layout independent. The full-row hashes (`plc_trace_sha256_of_rows`, e2e `rows_sha256`)
   depend on the layout. The checkers therefore also report a **W1 projection**: each row cut back
   to the W1 layout (`written[:W1_N_IW] + written[N_IW:]`, `qw[:W1_N_QW]`), serialized exactly as
   the original. It must equal the W1 full-row hashes, and every dropped word must be 0.

### Not covered (declared)

- No Isaac or native S1 run.
- The native coupled worker (`native_line_worker`, whose wet twin would take `PQHold` from the
  plant PLC) and the native robot-cycle driver are not wired to the schedule in W5. The S1 native
  run needs that wiring. W5 wires the schedule into `DryPLCLoop` only.
- No whole-testbed gate.
- No unplanned (emergency) stop.
- Outbound collection and boundary supply are not frozen in STOPPED.
- A planned stop issued while a station is faulted ends in the stop timeout, by design.

## Results

Implementation commit `4bc67f0`. Launcher `launch_w5_v1.ps1` (log
`docs/evidence/s1-w5-20261204/launch_w5_v1.log`).

### Run v1 (4 December, from 07:38): failed at the g++ build

- Windows-side steps passed: the unit tests (`unit_tests.log`, 145 tests), the materialflow
  suite (206 tests), and the twin-only parity run of the declared variant (`parity_twin`, passed:
  STOPPING at dry tick 146040 with mask 269, STOPPED at 196830 with mask 0 and wet codes [8, 8],
  resume issued 202830, RUN at 202890, one refusal (the probe), 1,893 withheld C scans, no gated
  wet transition).
- The launcher waited 3,787 s Windows-side for M1e-a and the merge check, then took the lock.
- Generation and the STruC++ translation (`node`) passed for every program, and the regenerated
  programs equal the committed ones. **Every g++ build failed** (`build_plant_variant`,
  `build_plant_gc_variant`, `build_dry`) with one error: `no matching function for call to
  'NOT(int)'` at the block-C in-flight term
  `IF CellFault <> 0 OR NOT ((Mode = 1 AND L.State = IDLE AND NOT ResetNeeded) OR Mode = 3) THEN`.
  STruC++ emits `NOT(...)` over the parenthesized expression, whose C++ type is `int` (`bool | bool`),
  and the runtime library's `NOT` overloads accept only bit types. The statement is compiled in
  every program (the mode switch is a run-time constant), so the default programs were affected too.
- The PLC parity (`parity_plc`) then failed at start (no build receipt). I stopped the launcher
  (my process) after `build_dry` failed, to free the runtime lock: every remaining step needs a
  build. No runtime step ran. `plc/` was left equal to the committed programs.

**Revision R1** (declared here, before the fix). The in-flight term is rewritten by De Morgan
without `NOT` over an expression:
`IF CellFault <> 0 OR ((Mode <> 1 OR L.State <> IDLE OR ResetNeeded) AND Mode <> 3) THEN`.
The two are equal for every input (`Mode`, `L.State` integers, `ResetNeeded` boolean); the twin
(`planned_stop.robot_busy`) is unchanged. The committed programs are regenerated from their
manifests, and a unit test asserts the new text. The acceptance then reruns from the start as
`launch_w5_v2.ps1`
(identical except its output folder `outputs/s1_w5_20261204_v2`).

### Run v2 (4 December, revision R1): the C1 variant parity failed

Launcher `launch_w5_v2.ps1` (log `docs/evidence/s1-w5-20261204/launch_w5_v2.log`). It waited 421 s
Windows-side and 45 min on the runtime lock. Unit tests, the materialflow suite and the twin-only
parity passed again. The variant, gate-C variant and default dry builds passed (R1 fixed the
build).

**`parity_plc` failed** (`v2_parity_plc_summary.json`):

- Every dry transaction (K 10196, C 10196, S 5098) and every wet transaction (59,431) ran.
- 0 wet command, status and number differences, and the probe was refused once.
- From wet tick 56787 (2.4 s after the stop, line 1 at its release point), the twin reports line 1
  held (code 8) while the PLC reports 0. From dry tick 147240 the twin reports `PStopWet` 0 while
  the PLC reports 2. The PLC never reached STOPPED, so the restart at STOPPED was not exercised.
- **Cause, found in the generated C++.** STruC++ passes a method's named arguments **by
  position**. `LineRecipe.Scan` declares `DownstreamHold, ReleaseHold, ReleaseHoldMode,
  PStopHold`, but W5 inserted `PStopHold := W_PHold` before `ReleaseHold` in the two calls. The
  C++ call therefore passed `W_PHold` as `ReleaseHold`, `W_RHold` as `ReleaseHoldMode` and the
  mode literal as `PStopHold`.
  - In the variant run the line was held as a W3b release hold (`RHeldNow`), not a planned stop.
    This explains why it neither released nor reported held.
  - In the committed programs every one of the three values is FALSE, so their behaviour is
    unchanged. In the gate-C variant (release hold on), however, `PStopHold` would have been the
    constant TRUE.
- The dry program (`plc/dry_line`) has no `LineRecipe`, so it is not affected. Its R4-P1 and S0-6P
  steps in v2 ran on the final dry program.

**Revision R2** (declared here, before the fix):

- **Declaration order.** `PStopHold` is declared before `ReleaseHold, ReleaseHoldMode` in
  `LineRecipe.Scan`'s `VAR_INPUT`, so the declaration order equals the order of the named
  arguments in both calls.
- **New unit test.** For every committed plant program and every generated variant, the test
  asserts that each `Scan(...)` call's named arguments appear in the method's declaration order,
  which guards against the positional mapping.
- **Regeneration.** The committed plant programs are regenerated; the dry program does not change.
- **Stopping v2.** v2 is stopped after its S0-6P steps (it is my process). Its C2/C3 steps would
  run on a plant C2 program that R2 changes.
- **Rerun.** `launch_w5_v3.ps1` reruns everything from the start in
  `outputs/s1_w5_20261204_v3`. R4-P1 and S0-6P run again there, so v3 alone carries every verdict.

v2 after the declaration: R4-P1 replay, gap and repeat and S0-6P received, diverted and refused
exited 0 on the final dry program (summaries `v2_*`, identities in the final results below). I
stopped the launcher during `build_plant_c2` (exit -1 in the log is that stop).

### Run v3 (4 December, 10:12 to 14:49, revisions R1 and R2): passed

Launcher `launch_w5_v3.ps1` at `c2e6667` (log `launch_w5_v3.log`; summaries, build receipts and
variant constants in `docs/evidence/s1-w5-20261204/`). It waited 9,802 s Windows-side for M1e-a
and the merge check, then took the runtime lock with no wait. Every step exited 0.

1. **Unit tests and regeneration.**
   - Unit tests: 146 run, OK, 1 skipped.
   - Materialflow suite: 206 run, OK.
   - Every committed program regenerated from its recorded manifest equals the committed one
     (`regenerated programs equal the committed ones: True`, empty diff stat).
2. **Variants.** The C1 planned-stop variant and the gate-C variant (S1 v3 keys: per-batch join,
   release hold, planned stop) were each generated, translated and built with g++.
3. **Parity of stop -> STOPPED -> resume** (`parity_plc_summary.json`, `passed: true`, chain
   `774d533c`; the twin-only run `parity_twin_summary.json` also passed):
   - Coverage: every recorded transaction ran (K 10196, C 10196, S 5098; 59,431 wet).
   - **0 differences** in:
     - dry outputs, wet commands, status and numbers;
     - the appended planned-stop words;
     - the release-hold words, which stay zero.
   - Timeline:
     - the probe resume at dry tick 120000 was refused (the only refusal);
     - stop issued at 146040, giving STOPPING with in-flight mask 269;
     - STOPPED at 196830 with mask 0 and both wet lines held at their release points (codes [8, 8]);
     - resume issued at 202830, giving RESUMING, then RUN at 202890;
     - both lines released at wet tick 57714, after the resume.
   - Checks:
     - no EXT departure in STOPPING and no inbound departure in STOPPED;
     - no charge, CIP start or release while held;
     - 1,893 block-C scans withheld orders, with at most 2 orders held.
   - **Restart at STOPPED.** The runtime was killed at dry tick 197130 (state STOPPED) and recovered
     from the journal. All 74,043 journaled transactions were re-driven with 0 mismatches, and
     the run then continued to RUN with 0 differences.
4. **Identities on the default programs** (all `passed: true`, all equal to W1/W3b):

   | step | legacy / chain | W1 projection | dropped non-zero |
   |---|---|---|---|
   | R4-P1 replay | 7795f3dd | 507a77f8 | 0 |
   | R4-P1 gap | dcbbc4c7 | b2d5682f | 0 |
   | R4-P1 repeat | 8ce16b66 | f96b5ee5 | 0 |
   | S0-6P received | - | cea50506 | 0 |
   | S0-6P diverted | - | 4c81f7b1 | 0 |
   | S0-6P refused | - | 23f9b3df | 0 |
   | C2-P1 | 91acad49 | - | - |
   | C2-P1d (1.5 kg) | 2b779e59 | - | - |
   | C2-P1d2 (2.5 kg) | b123a5a7 | - | - |
   | C3-P1, six restarts | 61221753 (54,284 transactions, 0 mismatches) | - | - |

   The full-row hashes change only with the layout: R4 replay `8a8e8175`, gap `86a79471`, repeat
   `bcbb6685`; e2e rows `fa8a98b6`, `3b6298c7`, `d08e2018`. The plant gate-C default build passed.

**Verdict:** W5 acceptance passed in v3, after two declared revisions:

- R1: STruC++ cannot compile `NOT` over an expression;
- R2: STruC++ passes named method arguments by position.

v1 and v2 are preserved above: v1 found the fault R1 fixes and v2 the one R2 fixes. The twin-only parity
cannot detect either fault, so the PLC parity is the step that carries the evidence.

## Merge into codex/native-factory-loop (4 December)

The merge applied without text conflicts on top of M1e-a (smoke_v1-v5) and F1-RH. Two
consequences are handled here.

**Recorded source hashes follow the main checkout's bytes.** Regenerated in the main checkout,
`plc/plant/plan_constants.json` and `plc/plant_c2/plan_constants.json` record
`plc/wet_line/WetLineControl.st` and `plc/dry_line/DryLineProgram.st.in` with that checkout's line
endings: LF for the wet program (`feaeeb0c`, unchanged since before W5) and CRLF for the dry template
(`7346e580`). The W5 worktree had the opposite endings (`d3f59a7d`, `9b7526f5`). The generated `.st`
programs are identical apart from line endings. This is the frozen-gate EOL fragility that M1e-a
recorded as finding 3. The main checkout's values are committed, as they were before W5.

**Revision 9a, declared before the change.** W5 edits `sim/materialflow/recipe_plc.py`, one of the
three sources pinned by the F1 source check. Like W3b's edit, it is opt-in: with
`RecipePLC.pstop_hold` left at `None` (the default), every statement and log entry is as before.
Revision 9's successor list (W3b's bytes only) would therefore refuse every native-line run of a plan
without a release hold, which includes the M1e-a development plan.
- **Change.** `F1_SOURCE_SUCCESSORS` gains W5's bytes, LF form
  `0f329a7c590e1558f02e5e5b4bfc1c1fce263c6eb2aa28db6e5e9054a23d0105`. A successor is admitted only
  for a plan with neither `native_line.release_hold` nor `planned_stop`.
- **Unchanged.** A release-hold or planned-stop plan, such as S1 v2 or v3, still needs the F1-RH
  gate. Under `check_f1_mode` its sources must equal the bytes recorded by that F1-RH run. F1-RH v1
  starts after this merge, so it records W5's `recipe_plc.py`.
- **Tests.** The revision-9 tests change to name both successors and to refuse a planned-stop plan.

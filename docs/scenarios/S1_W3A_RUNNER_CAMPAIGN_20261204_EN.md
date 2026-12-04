# Goal 2 M1 W3a: S1 runner and campaign admission (4 December 2026)

W3a is the part of workstream W3 ([declaration](S1_PREREQUISITES_DECLARATION_20261203_EN.md), D1 and D5) that does
not touch `plc/`. It covers:
- wet provenance;
- the S1 horizon caps;
- the campaign-horizon rebuild of the H-fix plant;
- the S1 plan and its stock margins;
- the driver's admission of that plan;
- a read-only design check of the planned stop and the C3 restart.

No Isaac run and no native coupled run was made. The only execution was the OpenModelica build in WSL and admission
probes of the driver with a stub `isaacsim` package that exits at import.

## Changes

| File | Change |
|---|---|
| `sim/materialflow/s1_campaign.py` (new) | Pure admission functions: caps, wet model sources, horizon-only rebuild check, frozen-profile pins, batch-coupling refusal. |
| `sim/materialflow/native_robot_cycle.py` | Admission, caps, provenance and plan loading only (details below). The supply section and W4's container-ingress refusal are untouched. |
| `setup/build_native_io_bounded.py` | `--campaign-horizon`: horizon up to 18,000 s, for profile `filling-slt-hfix-dual-input` only. |
| `configs/design/robot_packaging_native_line_hfix_s1_v1.json` (new) | The S1 plan. |
| `configs/design/boundary_supply_s1_v1.json` (new) | `boundary_supply_v1` with the S1 stock counts. |
| `docs/evidence/s1-w3a-20261204/` | Build command and sanitized build receipt summary. |
| `tests/test_s1_w3a_runner.py` (new) | 25 tests. |

### Driver edits (`native_robot_cycle.py`)

1. **Horizon.** Line 90's literal `3600`/`36000` check is replaced by `s1_campaign.check_horizon`. It raises the same
   error message.
2. **Frozen-profile pins.** `s1_campaign.check_profiles` refuses an S1 run whose control path, profiles or flags differ
   from the plan's pins.
3. **F1 build match.** The match uses `s1_campaign.admitted_build`. For a campaign rebuild, the F1 audit must name the
   *qualified* build, and the two builds must differ only in their horizon.
4. **Build receipt check.** The single `CPSWetThermal.mo` comparison is now `s1_campaign.check_build_sources`, over the
   plan's wet model sources.
5. **Build horizon.** An S1 run needs `horizon_s >= maximum_join_s + maximum_sim_s`. For S1 that is
   4,000 + 10,800 = 14,800 s.
6. **Line-ending tolerance.** The F1 source-hash comparison and the build-source comparison accept a file that differs
   only by CRLF/LF.
   - Reason: with `core.autocrlf=true`, a Windows checkout holds CRLF where the building checkout held LF.
   - Effect: a fresh worktree failed admission on `recipe_plc.py`, `CPSWetSmoothCheck.mo` and `CPSWetSmoothFriction.mo`,
     although the content is identical.
   - The raw hash is tried first. Recorded manifests still hash the raw bytes.
7. **S1 provenance.** An S1 run adds `sim/materialflow/s1_campaign.py` to its sources and writes
   `manifest['s1_campaign']`: declaration, caps, campaign build, qualified build and build horizon.
8. **Batch-coupling refusal.** It sits after `manifest.json` is written, because the plant-PLC generator reads that
   manifest, and before Isaac starts. See [Per-batch join and downstream hold](#per-batch-join-and-downstream-hold).

## Caps mechanism (D5)

The caps live in the plan, are checked against constants, and apply only when the plan is a complete S1 declaration.

- **Default caps.** Every plan keeps simulation ≤ 3,600 s and wall ≤ 36,000 s.
- **S1 caps.** A plan gets simulation ≤ 10,800 s and wall ≤ 129,600 s only if it has an `s1_campaign` section, and
  `check_s1_plan` accepts all of the following:
  - `declaration` is `docs/scenarios/S1_PREREQUISITES_DECLARATION_20261203_EN.md#D5`;
  - the section's caps equal exactly (10,800, 129,600); no other values are admitted;
  - `native_line` is the dual H-fix plant (`steady_local` `SLT-HFIX`, two lines);
  - a `qualified_build` is declared and differs from `build`; this is the campaign-horizon rebuild;
  - the control path equals D1: `plc_plant`, `--dose-coupling`, `plc_bridge`, `ros2_control`;
  - every frozen profile and flag is pinned.
- **Incomplete declarations.** A plan with an `s1_campaign` section that fails any condition is refused. It is not
  silently given the default caps.
- **`qualified_build` outside S1.** A non-S1 plan that declares a `qualified_build` is refused.
- **Plan maxima.** The command line still supplies `--maximum-sim-s` and `--maximum-wall-s`; the caps are maxima.
- **Why in the plan.** The caps live in the plan rather than a command-line switch, so the plan hash that the plant
  PLC's constants carry also pins the campaign identity.

## Build receipt: `outputs/rq_hfix_20261204/dual_build_v2`

| | dual_build_v1 (qualified, F1 DC1 v1) | dual_build_v2 (campaign) |
|---|---|---|
| Model | `CPSWetHFix.DualFillingLineInputSLT` | same |
| Command | `--seconds 7200 --tolerance 1e-9 --wall-seconds 1800` | `--campaign-horizon --seconds 18000`, otherwise the same |
| `horizon_s` | 7,200 | 18,000 (covers 14,800 + 3,200 margin) |
| Status / exit / manifest | terminal / 0 / passed | terminal / 0 / passed, wall 57.5 s |
| Source hashes (14 model files) | — | equal to v1 |
| Variable filter, extra sources, library, compiler, flags | — | equal |
| Runtime members | — | 228 equal. 3 differ: the binary, `_info.json` and `_init.xml`, which embed the stop time. Every Jacobian and `external_functions.json` is identical. |
| Artifact sha256 | `bed2d832…` | `5bc09ff7…` |

- `s1_campaign.horizon_only_difference(v1, v2)` returns no differences.
- The communication interval stays 0.1 s: `numberOfIntervals = seconds × 10`. There is no physics or model change.
- Evidence:
  - `docs/evidence/s1-w3a-20261204/dual_build_v2_receipt_summary.json` (paths stripped);
  - `docs/evidence/s1-w3a-20261204/build_dual_v2.sh`.
- **Checkout byte-matching.** The build hashes the checkout it ran in. The worktree's EOL-only differences were matched
  to the main checkout's bytes for the build, so all 14 hashes equal v1's, and then restored.
- **Location.** The build lies in the W3a worktree's `outputs/`, which is gitignored. Before a run it must be copied to
  `outputs/rq_hfix_20261204/` of the checkout that runs it, together with
  `dual_build_v2_bounded_receipt.json`. Alternatively, rerun `build_dual_v2.sh` there; that takes about 1 minute.

## S1 plan: `robot_packaging_native_line_hfix_s1_v1`

**Lineage.** It derives from `robot_packaging_native_line_hfix_v1`. A test asserts the changed keys: `id`, `lineage`,
`maximum_simulation_s`, `maximum_wall_s`, `native_line`, `s1_campaign`.

**`native_line`.**
- `build`: `outputs/rq_hfix_20261204/dual_build_v2`.
- `qualified_build`: `outputs/rq_hfix_20261130/dual_build_v1`. The F1 gate is the DC1 v1 audit,
  `outputs/rq_hfix_20261130/dc1_audit_v1/readback.json`.
- Line 1 runs `R1,CIP,R2` from 2 s; line 2 runs `R2,CIP,R1` from 60 s. These are the programmes and starts of the
  passed DC1 v1, and they fit the wet PLC step words.
- `join_rule: first_batch` is declared but not implemented (see below).
- The join inventory, `maximum_join_s`, `lane_heads` and timeouts are unchanged.

**`s1_campaign`.**
- Declaration, caps and the D1 control path.
- Pinned profiles:
  - `robot_unloading_v3` (to `outbound_receiving_v4`: boundary collection and `dock_full`);
  - `q502_retention_v9`;
  - `boundary_supply_s1_v1`;
  - `grip_hold_lock_v2`.
- Pinned flags: `--surface-rest-off` and `--scrap-tray-exchange` on; `--arm-velocity-feedforward` off (D3).
- `capping_commissioning_v3` and its matched readback v6 come with the plan.
- The W1 behaviours are opt-in keys inside these profiles, so they need no plan keys.
- Demand, supply counts and margins are recorded in the plan and in the tables below.

**Demand.** 18.5 packages/h over 10,800 s is 55.5 packages. That gives `order_count` 56, 28 per lane.

### Supply counts (per lane)

| Item | Initial | Boundary supply (`boundary_supply_s1_v1`) | Total | Demand | Margin |
|---|---|---|---|---|---|
| Bodies | 9 pre-placed | 21 (`v1`: 15) | 30 (identities A000–A029, ≤ 998) | 28 | 2 |
| Lids | 6 in the magazine | 24 (`v1`: 18) | 30 | 28 | 2 |
| Scrap tray | 3 lids | exchange (S0-1N v4) | — | — | — |

Rates are not binding:
- body ingress: at most one per 30 s per lane, that is ≤ 120/h against 9.25/h;
- lid refill: up to 5 lids per refill, at most one refill per 60 s.

### Wet margins (no refill in S1, D4)

Source: RQ-HFIX DC1 v1, which ran the same programmes and starts standalone to 6,700.5 s
(`dc1_v1/line_res.csv`, `docs/evidence/rq-hfix-20261130/dc1_audit_v1_readback.json`).

| Quantity | Initial | Used (line 1 / line 2) | Final | Limit | Margin |
|---|---|---|---|---|---|
| Water (shared) | 150 kg | 28.18 / 28.49 kg | 93.33 kg | > 0 | 93.3 kg (62 %) |
| Stock (shared) | 100 kg | 18.72 / 18.38 kg | 62.90 kg | > 0 | 62.9 kg (63 %) |
| Waste, line 1 | 0.5 kg | about 12.6 kg per CIP | 13.10 kg | high alarm 42.5 kg | 29.4 kg |
| Waste, line 2 | 0.5 kg | | 13.04 kg | 42.5 kg | 29.5 kg |
| Receiver, line 1 / 2 | — | — | max 19.77 / 19.13 kg (heads filling) | 42.5 kg | ≥ 22.7 kg |

| Product per line (one head per lane) | Batch 1 | Batch 2 | Packages from product | Demand |
|---|---|---|---|---|
| Line 1 → lane A | R1 18.26 kg | R2 15.87 kg | about 33 (0.26 kg purge per head) | 28 |
| Line 2 → lane B | R2 16.29 kg | R1 17.86 kg | about 33 | 28 |

- If both batches reached the receiver before any filling, the receiver would hold about 34 kg. That is below the
  42.5 kg alarm, but it is a mixed product; see the next section.

## Per-batch join and downstream hold

This is a finding: the S1 plan is refused here until W3b.

**What the code does now.**
- The coupled worker joins the dry cell when *every line's whole programme* is done (`native_line_worker.joinable`:
  phase `done`). Its discharge must be closed and its receiver ≥ 6 kg.
- The plant PLC's wet part runs with the per-batch downstream hold switched off. `setup/gen_plant_plc.py`, the C1
  external-dosing patch, writes `W_Hold1 := FALSE; W_Hold2 := FALSE`. The W3a generator probe below confirmed this.

**Consequence.** With `R1,CIP,R2`, the plant would produce both batches into the receiver before the robot cell starts
filling. R1 and R2 would mix: about 34 kg per line. The standalone DC1 v1 did not mix because its own head fillers
emptied the receiver during the programme.

**Interim refusal.** No per-batch join exists yet, so the driver refuses multi-batch programmes:
- `s1_campaign.check_batch_coupling`;
- `SUPPORTED_JOIN_RULES = ()`.

The refusal comes after the manifest and before Isaac. Single-batch plans, which means every earlier plan, are
unaffected.

**What W3b must add (after W4).**
1. A plant-PLC downstream hold driven by the dry side's "receiver drained" condition, instead of `FALSE`. The wet PLC
   already has the shape: `Hold1 := L1.Released > 0 AND NOT Drained1`.
2. The same hold in the worker's `RecipePLC` twin, which mirrors the PLC phases scan by scan.
3. The `first_batch` join: every line `released ≥ 1`, discharge closed, receiver ≥ join kg. It is passed to the worker
   by `NativeLineBridge`, and then added to `SUPPORTED_JOIN_RULES`.

### Where to hold: at charge or at release

**Hold at charge** is what `RecipePLC.downstream_hold` does today: a line does not leave `wait` for its next step while
its receiver holds undrained product.
- The changeover then starves the lane for CIP plus the next recipe, about 820 + 2,560 s ≈ 3,400 s.
- Estimate:
  - the join is at about 2,900 s of native time;
  - batch 1 lasts about 17 packages, roughly 5,100–6,600 s at 9.25–12 packages/h per lane;
  - each lane then waits about 3,400 s;
  - in 10,800 s that gives about 19–24 packages per lane, 13–16 packages/h for the cell, against 28 per lane and
    18.5/h.
- This is an estimate from the DC1 timeline, not a run.

**Hold at release** is the recommended alternative.
- CIP and the next recipe run while batch 1 is being filled.
- The hold applies only to the next batch's discharge into the receiver, held in the reactor or buffer, until the
  receiver is drained to its heel.
- The lane then starves only for the discharge time. W3b must check three things:
  - the buffer capacity: about 20.4 kg high alarm against a 16–18 kg batch;
  - the holding temperature;
  - an accepted changeover heel.

## Admission probes (driver with a stub `isaacsim`)

Each probe ran the S1 arguments: `--cell-control plc_plant --dose-coupling --robot-jobs plc_bridge --robot-control
ros2_control`, the pinned profiles and flags, `--order-count 56 --maximum-sim-s 10800 --maximum-wall-s 129600`, the
DC1 v1 audit as `--native-line-gate`, and `--development-unadmitted` (the Q502 preflight gates are not part of W3a).

| Probe | Result |
|---|---|
| S1 plan as declared | All W3a checks pass. Stops at **W4's container-ingress refusal** (stock 21 > 0 under the dry PLC). |
| Same, supply with zero ingress (probe-only plan copy standing in for W4) | `manifest.json` written: `s1_campaign`, the H-fix model sources and `s1_campaign.py` hashed. Then **refused by the batch-coupling check**. |
| Same, single-batch programmes (probe only) | Reaches the Isaac import (the stub exits). |
| `setup/gen_plant_gc_plc.py --manifest` on the probe manifest with `--order-count 4` | Generates `plc/plant_gc` for `robot_packaging_native_line_hfix_s1_v1`, including `W_Hold1/2 := FALSE`. With order count 56 the generator refuses, because `order_count == 4` is required; W4 removes the baked count. The generated files were discarded and nothing under `plc/` is committed. |

## C3 finding: does the restart keep Isaac and the wet plant running?

**No.** The C3 restart is a coordinated rollback of every participant, not a live PLC restart.

- **What C3 does.** `--c3-checkpoint-frame`, `--c3-crash-frame` and `--c3-resume` checkpoint at a macro frame, crash the
  whole driver, then resume in a new process. That process:
  - restarts the PLC (`plc_restart.RetainPlantRuntime`) and re-drives its journal (`PLCJournal.recover`);
  - restores the wet plant from its MAT checkpoint (`sim/processnet/native_checkpoint.py`);
  - **re-executes Isaac** to frame F.
- **Process structure.** The PLC runtime and the wet worker are children of the Isaac driver and end with it. The wet
  worker is itself the PLC's wet Modbus client (port 15206), so a PLC restart breaks that channel too.
- **Live PLC-only restart.** A restart with the other participants running exists only open-loop:
  `setup/check_plant_c3_restart_replay.py` (C3-P1).
- **Wall budget.** A C3 exercise costs the re-execution of frame F:
  - at about 8–10× wall per simulated second, a campaign with the crash at F costs about (10,800 + F) × r wall seconds
    in total;
  - each segment stays within its own 129,600 s cap.
- **What a live in-run PLC restart would need** (new work, not C3):
  - the driver holds stepping at a quiescent point;
  - `RetainPlantRuntime.restart` plus `PLCJournal.recover`;
  - the wet worker's Modbus client reconnects;
  - the wet OPC UA session is kept alive across the gap. It already idles out after 10 minutes without the keep-alive
    fix (753 s probe).

**Recommendation.** Exercise D5's C3 restart *at the planned stop's STOPPED state*. That is the quiescent point where
re-execution is cheapest to audit. Put the stop early in the campaign to bound the re-executed prefix.

## Planned stop: PLC design (no code)

**Behaviour (D5).**
1. **Stop request.** An operator stop request moves the plant program from `RUN` to `STOPPING`. From then on:
   - the dry cell releases no new order: no new infeed release, no new pick job and no new dose grant;
   - boundary collection keeps running, so finished packages can leave.
2. **In-flight work completes under its own reservations:**
   - active transfers (`OTransfers`/`STransfers`);
   - station claims (capper, weigher, filler);
   - an open dose grant finishes its tail;
   - a robot job runs to its park pose.
3. **Wet lines** hold at the next hold-safe phase boundary:
   - before charging the next step (`wait`);
   - after a batch's discharge has closed;
   - after a CIP drain.

   They never hold during heating, mixing or a transfer. Holding phases keep their thermal control: the plant keeps
   integrating, and the jackets hold the setpoint.
4. **STOPPED.** The plant is `STOPPED` when three things hold:
   - the in-flight count is 0;
   - the robot is parked;
   - both wet lines report held.

   Boundary suppliers pause while the plant is `STOPPED`.
5. **Resume.** After the declared hold (a plan value), a resume command moves the plant to `RESUMING`, then `RUN` once
   the wet holds are released and the first order is released.

**Registers.** All are appended after the existing words, as in S0-6P and W1, so earlier identities replay with them at
zero.

| Area | Appended words | Meaning |
|---|---|---|
| Dry inputs (after `OColPause`) | `PStopSeq` (w), `PStopCmd` (w) | Sequenced command (0 none, 1 stop, 2 resume); journal-replayable like `ORecSeq`. |
| Dry outputs (after `OQ502Outside`) | `PStopState` (w) | 0 RUN, 1 STOPPING, 2 STOPPED, 3 RESUMING |
| | `PStopAck` (w) | Last applied `PStopSeq` |
| | `PStopInFlight` (w) | Open reservations: transfers, claims, robot job, open dose |
| | `PStopHeldOrders` (w) | Orders withheld since the stop |
| Wet outputs (after QW117; W3b took QW111–117 and QL19–20) | `W_PHeld1`, `W_PHeld2` (w) | Per line: held flag and the held phase index |
| | `W_PStopState` (w) | Wet view of the stop state |

- In the plant program, the wet hold is driven internally from `PStopState`. A standalone wet PLC would read the request
  from wet IW5, which is spare today (`wet_plc.N_IW = 16`, IW0–4 used).
- Twins: `dry_plc` mirrors the state machine; `RecipePLC` mirrors the wet hold.
- The driver needs a declared stop schedule: stop time and hold duration in the plan's `s1_campaign`.

## What remains after W4

1. **W4** (identity slots, order count no longer baked in) lands. Container ingress is then admitted under the PLC.
2. **W3b, per-batch coupling:**
   - the plant-PLC downstream hold, at release or at charge (decide using the estimate above);
   - its `RecipePLC` twin;
   - the `first_batch` join in the worker and bridge;
   - `SUPPORTED_JOIN_RULES`.
3. **Plant-PLC regeneration** for the S1 plan:
   - run `setup/gen_plant_gc_plc.py --manifest` on a manifest written by the driver with the S1 arguments and
     `--order-count 56`; its order-count check follows W4;
   - compile with `setup/compile_plant_plc.mjs` and build with `build_plant_plc.py` in WSL;
   - replay the R4-P1, C2-P1 and C3-P1 identities.
4. **Planned-stop PLC code**: the registers above, its twin, and the driver's stop schedule.
5. `sim/runner/adapters/plant_native.py` still hard-codes `SLT`. It was outside W3a.
6. **Build placement.** Copy `outputs/rq_hfix_20261204/dual_build_v2` and its receipt into the running checkout, or
   rerun `docs/evidence/s1-w3a-20261204/build_dual_v2.sh` there.
7. **M1e smoke** on this plan with the readers (D6).

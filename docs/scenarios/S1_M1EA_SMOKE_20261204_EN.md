# Goal 2 M1e-a: single-batch coupled smoke on the S1 control path (4 December 2026)

Status: **declared before running**. Development evidence only (Tier B, `--development-unadmitted`). This smoke
admits nothing, qualifies nothing and is not an S1 campaign run. Results are appended below after the run.

## Purpose

M1e-a is an early smoke of the frozen design on S1 control path D1
(`docs/scenarios/S1_PREREQUISITES_DECLARATION_20261203_EN.md`). The control path is:

- `--cell-control plc_plant --dose-coupling --robot-jobs plc_bridge`;
- ROS 2 on the Isaac stack;
- one batch per line, before W3b. Multi-batch programmes are still refused by `s1_campaign.check_batch_coupling`.

The smoke checks the following, and is meant to surface native problems early:

1. **D3, the filled grip.** The filled grip under ROS 2 without feedforward, judged against the S0-2N load-path
   criteria (`docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md`).
2. **W2 native hooks.** Container ingress re-enabling a parked body, teleport settling, arrival timing, lid refill.
3. **W4.** `dry_loop.bind_entry`: recycled PLC identity slots for supplied bodies.
4. **W1.** Boundary collection and dock_full under the PLC.
5. **R17.** The H-fix plant coupled to the dry cell for the first time.
6. **D6 rehearsal.** Every S1 reader, run on a coupled run.

## Plan variant: `configs/design/robot_packaging_native_line_hfix_s1_dev1.json`

The dev plan is derived from `robot_packaging_native_line_hfix_s1_v1.json`. It is not an S1 campaign plan; it has no
`s1_campaign` section, so `s1_campaign` treats it like any other development plan (default caps, no campaign
admission). It differs from the S1 plan as follows:

- **`s1_campaign`, `native_line.qualified_build` and `native_line.join_rule` are removed.** A plan with an
  `s1_campaign` section must be complete or it is refused. Without the section, `admitted_build` refuses a
  `qualified_build`.
- **The build is `outputs/rq_hfix_20261130/dual_build_v1`, not `dual_build_v2`.** The F1 gate is the DC1 v1 audit
  (`outputs/rq_hfix_20261130/dc1_audit_v1/readback.json`), which suffix-matches the build it qualified: v1. Only an S1
  campaign plan may name the horizon-only v2 rebuild (W3a). W3a showed v1 and v2 are horizon-only equivalent, so v1
  exercises the same plant. v2 itself is first exercised by M1e-b or S1.
- **The programmes are single-batch.** The lines are `R1` from 2.0 s and `R2` from 60.0 s, and
  `maximum_join_s` is 3,600 s.
- **The horizon fits the v1 build.** v1 covers 7,200 s native. The required-horizon check applies only to S1 plans
  and the native worker does not check the horizon, so the smoke keeps join + Isaac horizon at 3,600 + 3,500 s, which
  is no more than 7,200 s. The standalone RQ2 v1 run had every line done at 3,298.9 s native.
- **The run caps are `maximum_simulation_s` 3,600 and `maximum_wall_s` 36,000.**

Compared with `robot_packaging_native_line_hfix_v1.json` (the RQ2 plan), the dev plan differs only in id, lineage, the
maxima, `native_line.basis` and `maximum_join_s`.

## Run declaration

| Item | Value |
| --- | --- |
| Case | `nominal` (S1 is production). Gate C, S0-1N and S0-2N used `weak_closure`, so the scrap exchange and the REJECT route are not exercised here. |
| Orders | 20 (10 per lane). Lane stock is 9 pre-placed bodies plus 21 supplied (`boundary_supply_s1_v1.json`), so at least one supplied body per lane is admitted, bound to a recycled slot and processed. With 6 pre-placed lids per lane, at least 4 lid refills per lane are needed. |
| Isaac horizon | `--maximum-sim-s 3500`, `--maximum-wall-s 36000` |
| Recording | `--record-period-s 2.0` |
| Profiles | inspection `q502_retention_v9`, unload `robot_unloading_v3`, grip hold lock `grip_hold_lock_v2`, boundary supply `boundary_supply_s1_v1`, `--surface-rest-off`, `--scrap-tray-exchange`, grip-load instruments `grip_load_instruments_v1` |
| PLC build | `outputs/s1_m1ea_20261204/plc_build_v1`: `setup/gen_plant_gc_plc.py --manifest` on the probe manifest, then `setup/compile_plant_plc.mjs`, then `setup/build_plant_plc.py` (WSL `CPS-OpenModelica-1.27.1`). The regenerated `plc/plant_gc` stays in the working tree during the run, because DryPLCLoop verifies the build receipt's files against the checkout. It is restored afterwards and never committed. |
| Launcher | `setup/launch_m1ea_20261204.ps1`, run in steps `probe`, `build`, `run`, `audit`, `restore` |
| Wrapper | `setup/run_ros2_robot_cycle.py --ros2-stack isaac --max-attempts 1` per series (`smoke_v1`, `smoke_v2`, ...) |

Capacity expectation, not a criterion:

- the lane-balanced robot cycle is 149.4 s per package;
- Gate C gc_v3 took 817.7 s for 4 orders;
- so 20 orders need about 817 + 16 × 149.4 ≈ 3,207 s simulated, at roughly 10× wall.

If the horizon is reached first, the run is truncated. That is recorded as a capacity observation, not a failure.

## Declared revisions (before any run)

1. **`native_robot_cycle.py --grip-load-instruments <profile>` (record only).** The S0-2N jaw contact points and the
   lid contact sensor existed only under `--drop-recovery`, which is declared for Python cell control and is refused
   under the PLC and job bridge. D3 could not be judged on D1 without them.
   - The new flag installs the same instruments with no drop tray, forced release or recovery.
   - The instruments are `robot.record_contact_points` and the lid sensor with the two jaw, carrier and floor filters.
   - It is refused together with `--drop-recovery`.
   - It changes no physics and only adds `lid_contacts_N` to `handling_physics_witnesses.jsonl.gz`.
   - The profile is `configs/design/grip_load_instruments_v1.json`. Its `load_path` equals `drop_recovery_v2.json`'s,
     the values S0-2N passed with.
2. **`setup/audit_filled_grip.py` instruments mode (reader revision).** When the manifest carries
   `grip_load_instruments` and no `drop_recovery`, the reader:
   - checks the instrument profile snapshot;
   - judges S0-2N verdict item 1 (load path) and item 2 (lid contact);
   - requires that no forced release happened;
   - and stops there. Item 3 (placement) belongs to the cycle reader.

   The drop-recovery path is unchanged. Regression: re-reading S0-2N `acceptance_v1` with the revised reader
   reproduces the stored `docs/evidence/s02n-20261203/acceptance/acceptance_v1_filled_grip_readback.json` exactly,
   including `passed: true`.
3. **`setup/gen_plant_gc_plc.py --manifest` admits any order count ≥ 1.** It used to require 4. W4 removed the
   order count baked into the dry program (completed ring, running count; `IdOverflow` bit 2 is informational when
   `NCompleted > 4`). Regression: regenerating from the gate-C manifest leaves `plc/plant_gc` content unchanged.

## Readers (on the final attempt)

The readers run with `C:\cps-envs\gdn` or, where they need Isaac-era packages, the robot-platform pixi env.

Gate C's set:

- `audit_robot_cycle` and `audit_native_recording`, through `run_frozen_audit.py`;
- `audit_ros2_robot_trace`;
- `audit_dry_plc_trace`;
- `audit_robot_job_trace`;
- `audit_plant_wet_trace`;
- `audit_dose_coupling`;
- `gate_c_evidence`, then `audit_gate_c`.

W1/W2 additions and the rest:

- `audit_native_filling`;
- `audit_native_packaging`;
- `audit_boundary_sink --scope s02n`;
- the fill-time reader `diag_filler_head` (fill time against receiver mass, M1a);
- the D3 load-path reader `audit_filled_grip` (instruments mode).

**D3 criteria (S0-2N, unchanged).** For every filled grip:

- the ledges carry at least 0.8 of the vertical impulse, and the block mean is at least 0.8 of the weight
  (blocks of 6 frames);
- the body moves no more than 1 mm in the tool;
- tool and lid contact stays below 0.1 N, and the lid never touches the floor;
- placement is qualified by the cycle reader.

## What counts as a finding

The smoke has no pass/fail verdict. Each of the following is recorded as a finding for S1 or W3b:

- a driver refusal or crash;
- a native, PLC, ROS 2 or bridge failure;
- a body or lid lost, stalled or unaccounted;
- a D3 load-path or lid-contact violation;
- a reader that refuses or misreads the new features (supplied bodies, recycled slots, H-fix, lid refill,
  instruments-only grip load);
- horizon truncation before the declared order count.

A reader that cannot handle a new feature is recorded, not patched silently. A declared reader revision with a
re-read of the stored run is allowed, and is listed here.

## Attempt policy

At most 3 attempt series. Each failed series is preserved. Before a rerun, a revision is declared in this document,
stating the diagnosis and the change. Only one Isaac instance runs at a time (Zenoh 7472, ROS domain 72). Ports
7472, 15205 and 15206 are checked free before each run.

## Pre-run notes

**Worktree line endings.** Frozen gates hash the main checkout's bytes, which mix LF and CRLF. For example, the capper
reference hashes `capping.py` as LF, while the DC1 F1 plan hashes `line_channels.py` and `native_io.py` as CRLF.
A fresh `core.autocrlf=true` worktree checkout is all CRLF, so the first admission probe was refused
("Capper reference source/profile changed"). The fix makes the run's checkout byte-equal to the main checkout for
every tracked file whose content is unchanged. No content changed, and nothing is committed by it.

Finding for S1: only `s1_campaign.source_matches` tolerates line endings. The capper reference and other
`sha(ROOT/name)` checks in the driver require the building checkout's exact bytes, so a CRLF checkout cannot run.

## Attempt log

### smoke_v1: startup failure, environment (preserved)

`outputs/s1_m1ea_20261204/smoke_v1/attempt_1`; the wrapper classified it `startup_failure`; no physics ran.

**Cause.** The dry PLC owner refused to start with "Another OpenPLC runtime owns this distro". A concurrent W3b
replay (`check_dry_plc_replay.py`, another worktree) had started its own `plc_main` in the shared
`CPS-OpenModelica-1.27.1` distro. That happened after the pre-run check found ports 15205 and 15206 free and no
`plc_main` running. OpenPLC allows one runtime per distro (a fixed control socket), whatever the Modbus port, so the
guard refused cleanly. No other WSL distribution holds the OpenPLC toolchain.

**Masking bug (driver finding).** The failure path then raised `UnboundLocalError: supply_events`. The `finally`
block writes the boundary supply events, but `supply_events` was first assigned after the PLC start. `failure.json`
kept the real error, but the Kit stderr showed only the secondary one.

**Revision 4 (declared before smoke_v2).**

- `native_robot_cycle.py` defines `supply_events=[]` before the main `try`.
- The run is unchanged in every other respect: the same plan, arguments, PLC build and readers.
- smoke_v2 starts only after the distro has held no `plc_main` for 5 consecutive minutes, polled every 20 s.
  The launch follows the quiet window immediately, in the same script.
- Finding for S1 and W3b: the single-runtime-per-distro limit serialises every PLC-bearing run on this machine.
  A multi-hour coupled run blocks other agents' PLC replays for its duration, and their replays block it.

### smoke_v2: startup failure, environment (preserved)

`outputs/s1_m1ea_20261204/smoke_v2/attempt_1` failed at the first native-line transaction (`initialize`), before the
join. The dry plant PLC had started (the 5-minute PLC-quiet window held).

**Cause.** The native owner refused with "Preserve existing local endpoint". A concurrent W3b wet run
(`run_s1_w3b_wet.py`, another worktree) had launched its own native H-fix runtime about 10 s earlier. That runtime
listens on the same fixed local OPC UA endpoint. Like the OpenPLC runtime, the native owner refuses a second
instance cleanly. No leftover process of this run remained, in WSL or on Windows.

**Revision 5 (declared before smoke_v3, the last permitted series).**

- smoke_v3 starts only after the shared distro has run no user process for 10 consecutive minutes, polled every 20 s.
- "User process" means anything other than `init`, `plan9` and the polling `ps`. This covers PLC runtimes, native
  plant runtimes and OPC UA clients.
- Everything else is unchanged.
- Finding for S1 and W3b: the native wet owner's endpoint is a second machine-wide single-instance resource, besides
  the OpenPLC control socket. Coupled runs and W3b wet runs cannot overlap on one machine.

## Results

(appended after the run)

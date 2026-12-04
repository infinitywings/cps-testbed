# Goal 2 M1: S1 prerequisites, declared before any implementation (3 December 2026)

Goal 2 ([roadmap](../../ROADMAP.md)) starts from the frozen design
([freeze record](G0_DESIGN_FREEZE_20261203_EN.md)). S1 (gate G4) needs sustained
production on both lines, with CIP, a recipe change, a planned stop and a restart,
at 18.5 packages per hour, with no state reset. This file declares what must exist
first and the design choices for it. The PI delegated these choices ("你设定好goal之后
持续运行"); each is a declared revision with a new identity where it changes code.

## What the inventory found

All findings are from reading the code and stored runs; nothing was run.

1. **One coupled driver.** `sim/materialflow/native_robot_cycle.py` runs a coupled
   episode when the plan has a `native_line` section. Gate C ran it with
   `--cell-control plc_plant --dose-coupling --robot-jobs plc_bridge` under ROS 2
   (`setup/launch_gc_20261118.ps1`). That run used the SLM-2b plant, Q502 v8, capping v2
   and the unloading v2 profile, so it had no boundary sink.
2. **The H-fix plant is selectable.** `native_line.steady_local: "SLT-HFIX"` maps to
   `CPSWetHFix.DualFillingLineInputSLT` (`line_channels.py:121-149`). A passed dual build
   exists (`outputs/rq_hfix_20261130/dual_build_v1`). Three things block a run today:
   - no plan file uses it;
   - the plant PLC must be regenerated for a new plan;
   - `wet_sources` hashes `CPSWetThermal.mo` but not `CPSWetHFix.mo`, and
     `sim/runner/adapters/plant_native.py:37,121` hard-codes `SLT`.
3. **The frozen dry design is refused under the PLC.**
   - The frozen `robot_unloading_v3` → `outbound_receiving_v4` pair carries
     `boundary_collection`. `native_robot_cycle.py:96-97` refuses it unless the cell
     control is Python.
   - The PLC proof controller replaces Python Q502 in dry mode, and it lacks v9's
     loose-lid domain.
   - Without collection or a `dock_full` refusal, the PLC refuses with
     `entry_unavailable` once a route's 8 zones fill. The unloading cell treats that as
     a fault, so the cell stops after about 8 bodies per route.
4. **The arm feedforward does not apply under ROS 2.** The JointTrajectoryController
   owns the arm targets (`native_robot_loading.py:204-211`). The hold lock is
   tool-level and works on both paths.
5. **Finite stocks cap one episode at 12 packages.**
   - Lids: 6 per lane.
   - Bodies: 9 per lane, at most 12 in the topology.
   - Scrap tray: 3 lids, with the existing exchange.
   - Wet stocks suffice for one R1, CIP, R2 sequence per line: about 19 of 100 kg stock
     and 28 of 150 kg water per line; about 12 kg of waste per CIP, against about 42 kg.
   - There is no refill for lids, bodies or wet supplies.
6. **No planned stop.** No PLC program has a planned-stop command. C3 provides only a
   PLC crash and journal restart.
7. **Episode length.** Isaac is capped at `maximum_sim_s` ≤ 3,600 and
   `maximum_wall_s` ≤ 36,000 (`native_robot_cycle.py:89`); the H-fix build horizon is
   7,200 s. DC1 needed about 6,670 s of wet time for R1, CIP, R2 on both lines. Wall
   time runs at about 8–10× simulated time.

## Decisions

**D1. Control path for S1: the plant PLC and ROS 2.** This is the architecture G3
qualified: the wet line, the dry line and the dose grants on the plant PLC; the robot
under `ros2_control`, with jobs over the PLC bridge. Python cell control is not used in
S1. Drop recovery stays Python-only; it belongs to S2.

**D2. PLC parity for nominal operation (workstream W1).** All three items below are
appended to the existing register map, as in S0-6P, so the earlier identities must
replay with the new words at zero.
- **`dock_full` in the PLC.** `Outbound.Message`, reservation request, refuses with a new
  reason `dock_full` when every storage zone of the route holds a body. The check comes
  after the entry and duplicate checks and before the busy check, as in Python
  (`receiving.py:151-153`).
- **Collection.** Split as S0-1 split it:
  - The PLC owns the 60 s rest timer on the last zone, the one collection request per
    route, and the shipped record. The record is made only once the zone image shows the
    body gone.
  - The physical removal stays the external customer's act at the boundary, done by the
    native side on the PLC's request.
  - Pausing collection is an external-customer input, not a controller input.
- **Q502 v9 loose-lid domain in the PLC proof controller.** It mirrors `q502.py`: offset
  ≤ 1.35 mm unchanged; 1.35–1.6 mm flagged and tested, so that a pull that separates is
  REJECT and a hold is INDETERMINATE, never PASS; above 1.6 mm INDETERMINATE.

**D3. Filled grip under ROS 2.** No feedforward on this path. The frozen tuple's other
parts (`body_gripper_v4`, `grip_hold_lock_v2`) apply unchanged. M1e judges the S0-2N
load-path criteria on the coupled smoke (ledges carry at least 80 % through
lift–carry–place; lid contact below 0.1 N; placement qualified by the cycle reader).
If they fail under ROS 2, that is a finding, and a ROS 2-side revision is declared then.

**D4. Boundary supply actors (workstream W2).** These are external suppliers at the
testbed boundary, outside every controller, like the scrap-tray exchange. Each is
logged with time, count and identity, and none moves an item inside the testbed.
- **Container ingress (the G2 item).** An external supplier places one new empty body,
  with a new identity, at a lane's infeed staging position when that position is free.
  It draws from a counted external stock, at a declared minimum interval. This replaces
  the fixed pre-placed staging as the source of bodies.
- **Lid magazine refill.** When a lane's magazine holds no more than a declared low count
  and the capper is idle, an external refill tops it up to 6 new lids with new
  identities.
- **Wet supplies: no refill in S1.** One R1, CIP, R2 sequence per line fits the finite
  stocks (inventory item 5). The smoke checks the margins. A refill port would change
  the frozen plant and is not declared.

**D5. Long episodes and the planned stop (workstream W3).**
- **Horizon.** The Isaac caps are raised by declaration for S1 only: simulation up to
  10,800 s and wall time up to 129,600 s. The H-fix build horizon is rebuilt to cover
  the campaign. No physics changes.
- **Planned stop.** A PLC-level orderly stop:
  - the cell stops releasing new orders;
  - in-flight transfers complete under their own reservations;
  - both wet lines hold at a phase boundary.
  
  After a declared hold, operation resumes. The C3 journal restart of the PLC is
  exercised once inside the same campaign.
- **Design check first.** Whether the C3 restart keeps the Isaac and wet plants running
  across a PLC restart is checked before W3 is designed in detail.

**D6. Readers and tiers.**
- The S1 readers (capacity, backlog and stock trajectories; fill time against receiver
  mass, from M1a; the existing cycle, packaging, filling, boundary and wet readers) are
  rehearsed on the M1e smoke before any S1 run, per the tiered-acceptance rule.
- M1 items are Tier B. S1 itself (M2) is Tier A.

## Workstreams and order

| Workstream | Content | Files | Can run in parallel with |
|---|---|---|---|
| W1 PLC parity | D2 | `plc/dry_line/*`, `sim/materialflow/dry_plc.py`, `dry_io.py`, `cell_plc.py`, `receiving.py` (no behaviour change), tests | W2 |
| W2 Boundary supply | D4 | `sim/materialflow/dry_chain.py`, `native_capping.py`, the supply section of `native_robot_cycle.py`, new configs, tests | W1 |
| W3 Runner and campaign | D1, D5; the plan file for the frozen design, provenance of `CPSWetHFix.mo`, the `plant_native` identity, horizons, planned stop | `configs/design/`, `native_robot_cycle.py` (admission and horizon), `plant_native.py`, the PLC generator | after W1 lands |
| M1e Smoke | D3, D6 | runs only | after W1–W3 |

Each workstream ends with unit tests, regenerated PLC programs (W1 and W3) and identity
replays of R4-P1, C2-P1 and C3-P1 with the appended words at zero. No native run is part
of W1 or W2.

## Amendment 1 (4 December): W4, PLC identity slots

**Why.** W2 found that the dry PLC binds body identity to a fixed set: 9 bodies per lane,
18 dense indices. The tables involved:
- `dry_plc.BODIES = 9`;
- the `IdxOf` modulus in `DryLineProgram.st.in`;
- the `Transport` bitmasks;
- the station claim arrays, sized 16;
- `order_count = 4`, baked in by the generators.

A supplied body A009 would alias B000. Container ingress is therefore refused under
the PLC ([W2 report](S1_W2_BOUNDARY_SUPPLY_20261203_EN.md)).

**W4, declared now; it starts after W1 lands.**
- A recycled-slot identity table replaces `CodeOf`/`IdxOf`. A slot is bound when a body
  enters at the boundary and freed when it leaves. An unknown code faults explicitly.
- The bitmask and array widths are sized to the slot count.
- The station claim arrays and the outbound pending entries become ring or retire
  structures keyed by slot, each with an overflow flag.
- The order count is no longer baked in.
- The `dry_plc` twin is mirrored.
- The earlier identities must replay unchanged, as in W1.

## Amendment 2 (4 December): W3b, per-batch join

**Why.** W3a found that the coupled worker joins the dry cell only after a line's whole
programme ends, and the plant PLC runs with the batch hold forced off. Under R1, CIP, R2
both batches (about 34 kg) would collect and mix in the receiver before filling starts.
The driver now refuses multi-batch programmes
([W3a report](S1_W3A_RUNNER_CAMPAIGN_20261204_EN.md)).

**Decision: hold at release, not at charge.** Holding the next batch before charging
starves each lane for about 3,400 s at the changeover. W3a estimates, from the DC1
timeline, 13–16 packages per hour against the 18.5 target. Holding at release lets CIP
and the next recipe run while batch 1 is still being filled; only the discharge into the
receiver waits.

**W3b scope.**
- **Release hold.** A batch-release hold in the plant PLC's wet sequence, with its twin
  in the worker's sequencer: the next batch's discharge waits until the receiver has
  drained to its declared heel.
- **Per-batch join.** A `first_batch` (per-batch) join rule in the worker and the bridge,
  added to `SUPPORTED_JOIN_RULES`.
- **Recipe changeover in the receiver.** The R1 heel left in the receiver before R2 is
  discharged is handled by a declared mechanism (drain, or purge to waste as in the
  filling start-up purge). Its effect on package stock share is a reported quantity, not
  hidden.
- **Registers.** Appended only.
- **Replays.** The earlier identities replay unchanged.

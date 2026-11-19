# Gate C: dual-line campaign with causal trace, maps and witnesses — 19 November 2026

**Verdict: gate C passes (`gc_v3`).** The plant ran both wet production lines in one
closed loop. Line 1 fed lane A through head 1A, and line 2 fed lane B through head
2B. The plant PLC, the native OpenModelica wet plant, the dry-line PLC loop and the
UR10 under ROS2 control handled four orders, two per lane. All ten readers pass on
the first attempt:

- the frozen readers: cycle (revised Q502 reader), recording, ROS2, dry PLC, job,
  wet and dose;
- the gate-C reader, which judges the three G3 deliverables (one causal trace, the
  signal and layer maps, and the command-to-physical-response witnesses).

Two earlier gate runs failed and are preserved:

- `gc_v1`: a scrap-tray instrument definition;
- `gc_v2`: the same single-lid assumption, left in the independent cycle reader.

Both were revised and declared before the rerun. `gc_v3` also ran on a declared
ROS2-stack revision, a PI decision after a startup-crash investigation and A/B test.

Evidence: [`docs/evidence/plant-gc-20261118`](../evidence/plant-gc-20261118) and
[`docs/evidence/ros2-startup-ab-20261119`](../evidence/ros2-startup-ab-20261119).
[The plan](../PLAN_NEXT_STEPS_20261109_EN.md), phase C (gate C), holds:

- the declarations;
- the frozen hashes;
- each revision, in its order.

The previous step is [C3](PLANT_RESTART_GATE_C3_20261117_EN.md).

**Scope.** These are finite commissioning orders under the weak-closure case. The
gate does not qualify:

- steady-state capacity;
- full wet/CIP production;
- recovery beyond the declared Q502 reject path;
- the whole testbed.

G0–G7 remain open.

## Design (declared 18 November, before any gate-C code or run)

- **Topology.**
  - Line 1 (R1 at 2 s) feeds lane A through head 1A.
  - Line 2 (R2 at 60 s) feeds lane B through head 2B.
  - Heads 1B and 2A are commanded 0.
  - The plant is the dual SLM-2b build. Its native-line gate is GC-0: `rq2_run_v3`,
    read by the unchanged F1 reader, which passed.
- **PLC.** The plant program is generated from the C1 base for `order_count` 4, with:
  - the dry part as in R4;
  - the wet part as plan P for two lines with external dosing;
  - the C2 grant per mapped head (`W_GA1`, `W_GB2`).
- **Cycle.** `--order-count 4`, weak-closure case. Each lane gets two robot-handled
  orders with Q502 inspection and a reject path to a load-cell scrap tray.
- **Deliverables**, judged by `setup/audit_gate_c.py`:
  - **G1.** One causal trace on the common clock, with layer, source sequence and
    causal parent for every record.
  - **G2.** Signal and layer maps generated from the frozen contracts.
  - **G3.** Command-to-physical-response witnesses for every actuator class,
    against declared latency bounds.

## History of the gate runs

| Run | Stack | Result |
|---|---|---|
| `path_preflight_r11` | pixi | Admitted |
| `gc_v1` | pixi | **Failed, preserved.** Attempt 1: native heap corruption in ROS2 controller-manager setup (retried by policy). Attempt 2 final: A001's reject recovery timed out in `SCRAP_RELEASE`. LA001 lay on LA000 in the tray, and the instrument counted a lid only if that lid itself carried ≥ 0.8 of its weight on the floor. |
| Scrap-tray revision | — | The tray became a load-cell instrument: lids in the tray volume, counted lowest first up to total support ÷ (0.8 lid weight). Capacity and recovery logic unchanged. |
| `path_preflight_r12` | pixi | Admitted |
| `gc_v2` | pixi | **Failed on one reader check, preserved.** Attempts 1–2: startup crashes in `cm_setup` (retried). Attempt 3 final: all four orders exported, and every other reader passed. The independent cycle reader still used the single-lid rule, so `lid_in_tray_*` failed for A001. |
| Cycle-reader revision | — | `setup/audit_cycle_q502.py` recomputes the tray from raw contact rows with the load-cell rule, and still requires the instrument to name the lid. Regression unchanged on `f2r_v1`, `c3_v2_seg2`, `c2_v1` and `c1_v1`. `gc_v2` re-read passes (report only, not the gate result). |
| Startup A/B `ab_v1` | A pixi / B Isaac | A 4/40 native crashes, B 0/40. One-sided Fisher p = 0.058; the declared criterion p < 0.05 is **not met**. |
| ROS2-stack revision | — | PI decision ("Adopt B, preflight, then gc_v3"): the series launcher's `--ros2-stack isaac` runs the unchanged cycle with Isaac's bundled ros2_control/rcl/rmw_zenoh first in the process. |
| `path_preflight_r13` | Isaac | Admitted on attempt 1. This was the first full post-activation run on B. |
| `dev_gc_smoke_v3` | Isaac | As expected. The witness counts equal `dev_gc_smoke_v2`'s exactly. |
| **`gc_v3`** | Isaac | **PASS.** Attempt 1 final; all readers pass. |

## Startup-crash investigation (summary)

**Incidence.** 9 of 46 recorded attempts that reached ROS2 startup crashed natively.
Six were access violations and two were heap corruption (0xc0000374). Except for one
crash, all fell between `backend_ready` and `configured`.

**Mechanism found.** The WER dumps' module lists show a mixed C++ stack in the Isaac
process:

- Isaac's in-process ros2_control host was built against controller_manager 4.43 and
  hardware_interface 4.45. It ran against the pixi 4.49 runtime.
- The JTC and JSB controller plugins loaded from Isaac's 4.45 bundle.

This is an ABI mismatch in both directions. The dumps place the corruption detection
in the host DLL → rclcpp, or on a zenohc thread.

**Test.** `ab_v1` was declared before its runs:

| Arm | Activated | Native crashes |
|---|---|---|
| A (today's mixed stack) | 36 / 40 | 4 / 40 |
| B (Isaac's coherent stack) | 40 / 40 | 0 / 40 |

The direction is as predicted, but the result is not significant under the declared
test. Adopting B is an engineering decision, not a confirmation of the hypothesis.

**B's known side effect.** One non-fatal 0xc0000139 per run, from pixi rclpy's
introspection typesupport.

**On `gc_v3`.** At activation, controller_manager, hardware_interface, rclcpp, rcl,
rmw_zenoh, zenohc, realtime_tools and JTC were all loaded from Isaac's bundle
(`gc_v3_loaded_modules.json`). The only native message was the known 0xc0000139.

## `gc_v3` results (`gc_v3/attempt_1`)

**Run.**

- **Startup.** Activated at 478 s wall time, after the native lines reached their
  join, with no startup failure.
- **Duration.** 817.7 s simulated in 2 h 05 min wall time.
- **Robot.** 73 ROS2 goals requested and completed.
- **Orders.** All four were completed and exported on supported receivers, with no
  falls or overlaps:
  - A000 and A001 were rejected by Q502 (lid relative separation, 0.51 and 0.60 mm).
    Their lids were scrapped, and the tray count went 0 → 1 → 2. Both bodies were
    exported on REJECT.
  - B000 and B001 passed on measured contact proof (21 hold samples, 1.85–2.01 N).
    Both were exported on GOOD.
- **Dosing.** Four PLC-granted doses per lane: A from head 1A, B from head 2B.
  - Each wet measurement matches the body's contents within 6.3e-8 kg.
  - Each matches the dry filler's load cell within 9.6e-6 kg.

**Readers.**

| Reader | Result |
|---|---|
| Cycle (`setup.audit_robot_cycle`, revised Q502 reader `0a2dcbe9…` from the source snapshot) | **PASS**, all 29 checks. 98,124 physics frames. `independent_every_body_Q502_proof` passes, including the stacked second scrap lid. |
| Recording | **PASS.** 4,089 frames to 817.7 s. |
| ROS2 | **PASS.** 73 requests and results; maximum target − reference 1.2e-7 rad. |
| Dry PLC | **PASS.** 8 outbound and 8 inbound messages. |
| Job | **PASS.** 73 jobs; 16,354 PLC scans, all forwarded; job − JTC reference 0 rad. |
| Wet (W1–W6) | **PASS.** 37,450 transactions; join tick 29,274; 0 bad ticks, images, command differences or phase disagreements. |
| Dose (D1–D7) | **PASS.** D4: 4 doses per lane, equal to the filler completions. 0 head and 0 request mismatches. |
| **Gate C: G1** one causal trace | **PASS.** 140,437 records: plant 37,452, wet 37,450, native 46, dry K/C 16,354 each, job 16,354, goals 73, physics 8,177, dry S 8,177. Order and parent links hold; 0 missing links; chain equal. |
| **Gate C: G2** signal and layer maps | **PASS.** 582 signals, all 578 required present, fields complete. Active heads `line1_fill_a` and `line2_fill_b`, as declared. |
| **Gate C: G3** command → physical response | **PASS.** All witnesses were recounted from the raw records; every judged pair is within its bound (see below). |

**G3 witnesses.**

| Class | Pairs | Judged | Max latency | Bound |
|---|---|---|---|---|
| Belt speed | 644 | 644 | 0.1 s | 0.2 s |
| Filler mechanism | 48 | 48 | 0.1 s | 0.3 s |
| Dosing head | 16 | 16 | 0.0 s | 0.3 s |
| Wet valve (native) | 54 | 36 (18 receipt-only) | 0.1 s | 1.0 s |
| Robot goal | 73 | 72 (1 receipt-only) | 0.25 s | 0.5 s |

All 54 native receipts arrived within one tick, and all 73 robot targets left hold.

## What this shows and what it does not

**Shown.** In one closed-loop run, these components acted together, and every layer's
records join into one causal trace:

- both wet lines;
- the plant PLC's dosing grants;
- the dry-line PLC;
- the robot cell under ROS2 control;
- the Q502 inspection with its reject path.

Every actuator command class has a measured physical response within its declared
bound. This is the G3 evidence the plan asked for.

**Not shown.**

- **Capacity.** Steady-state capacity is not qualified (`steady_state_capacity_qualified: false`).
- **Wet production.** Full wet production with CIP is not in this cycle.
- **Recovery.** Recovery other than the declared reject path is not covered.
- **Isaac stack.** One full gate run plus one preflight is not a reliability estimate.
  The ABI hypothesis was not confirmed at the declared level.
- **Wall-clock throughput.** About 2 h per 818 s simulated stays a practical limit.

## Next

Per the PI's order: Q2 adversarial stress testing with the LAN Qwen model, then Q1
faults, then the S and G phases. See [the plan](../PLAN_NEXT_STEPS_20261109_EN.md),
phase Q.

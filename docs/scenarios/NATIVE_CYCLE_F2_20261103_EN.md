# Isaac A/B cycle on the native filling plant (plan F2) — 3 November 2026

Plan F2 couples the Isaac discrete chain to the OpenModelica plant on one
clock. Package fill mass then comes from actual R1 product in the native
receiver, not from a prepared inlet. The plant is the PI-adopted SLM-1
(`CPSWetThermal.FillingLineInputSL`, build `filling_sl_build_v2`). It was admitted by the
[passed F1 v4 audit](WET_NATIVE_SLM1_20261103_EN.md#f1-v4-on-slm-1-gate-pass).
Evidence is in `outputs/materialflow_native_cycle_20261103/`.

## F2 v1: FAIL — native join censored by a step timeout

Preregistration RKA `jrn_01M6HD1WRXTYX1GNJZVW0XY0X1`; finding
`jrn_01M6HDEP6W6AH0K5ATW1625060`.

**Run.**
- The Isaac app started normally. The native plant then advanced alone toward
  the 6 kg join inventory.
- From 0 to 338.7 s it averaged 0.007 wall-s per 0.1 s step.
- The step to 338.8 s, 0.6 s after the reactor transfer starts, took 42.9 s.
- The step to 351.0 s did not return within the 120 s request timeout.
- No packaging, robot or proof result exists. `cycle_v1` is preserved as it
  stopped.

**Command difference from F1.**
- The command values are identical to F1 v4, but each transition was applied
  0.1 s earlier.
- Cause: `native_line_worker.advance` ran the PLC scan for time *t* on the row
  observed at *t* − 0.1 s. `setup/run_native_recipe.py` scans at *t* on the row
  at *t*.

**Headless replay (diagnostic; `stall_probe_v1`).**
- The probe replays F2's recorded native transactions with the worker's
  timing (`--worker-timing`) on the same build, with no Isaac.
- It reproduces both slow steps: 42.65 s at 338.8 s and **330.3 s** at
  351.0 s. It then runs normally to 420 s.
- So the stall is deterministic numerics, not contention with Isaac.
- Mass is conserved: the mixing-section residual is 1.0e-7 kg.
- At 351 s the recirculation discharge check valve sits at −1.7e-5 kg/s, the
  knee of its regularization. With SLM-1's algebraic pipe flows, this is the
  likely Newton trouble spot (not yet confirmed from Jacobians).

**Open issue SLM-STALL.**
- The SLM-1 plant is numerically fragile in the first ~15 s after the
  transfer starts.
- F1 v4's exact command history passes this window, with steps of at most
  0.28 s. A history shifted by 0.1 s needs 373 wall-s for 1.3 s simulated.

## Declared repairs before F2 v2

- **Worker timing.** The PLC scan now uses the observed row's time, the same
  timing F1 qualified. Before the join, F2 should then replay F1 v4's command
  history exactly; a headless join check verifies this.
- **Step timeout.** The plan's `native_line.step_wall_timeout_s` is now 900 s
  (previously a fixed 120 s), for the worker's native request and the bridge.
  This bounds one slow but conserving step. Physics, controls and the 7,200 s
  run wall limit are unchanged.
- SLM-STALL itself is not repaired.
- **Verification** (`worker_join_check_v1`; RKA `jrn_01M6HE44T91BCMK3DX12JXEKZJ`).
  The repaired worker ran headless and joined at native 2,369.7 s (receiver
  19.80 kg) in 169 wall-s; its slowest step took 0.87 s.
  - All 29 pre-join transactions match F1 v4 in id and recipe-PLC values.
  - The only difference is F1's headless fill sequencer opening both heads on
    the last tick. In F2 that is Isaac's job.
  - The mixing-section residual trajectory is identical to F1 v4 (worst
    1.0162053e-7 kg).

## F2 v2: PASS

Preregistration RKA `jrn_01M6HE45C6ZF0FTK24JYEK9ZWB`; finding
`jrn_01M6HJ1Z5WBJHQPCYWZTXBBEN0`. F2 v2 keeps the F2 v1 protocol and
criteria; only the two declared repairs differ. Output `cycle_v2`.

**The first Isaac A/B fill-to-export cycle dosing actual R1 product from the
native plant passes both frozen audits.**

[English-narrated native recording](../evidence/native-line-cycle-20261103/native_line_AB_cycle_EN.mp4)
([transcript](../evidence/native-line-cycle-20261103/narration_en.md)).
- All 2,453 native 1280×720 frames at 5× playback, then a labelled 9.24 s
  final-frame freeze; 107.4 s in total.
- No attack; no generated or replayed scene.
- The Isaac scene shows the downstream cell. The native plant has no 3D
  geometry in this episode; its tanks appear only in the separate Blender
  wet-plant replay ([`setup/render_wetplant_replay.py`](../../setup/render_wetplant_replay.py)).

![Actual Q502 retention test of A000](../evidence/native-line-cycle-20261103/actual_q502_frame.png)

### Run

- **Native join.** At native 2,369.7 s, with 19.80 kg in the receiver after R1
  released. This is identical to the headless join check.
- **Isaac.** Then 490.5 s on the shared clock: 4,905 macro scans and 58,860
  physics frames; exit 0.
- **Native plant after the join.** Every one of the 4,905 steps returned; the
  slowest took 0.275 s. No step exceeded 120 s, so SLM-STALL did not occur. The
  native process exited with code 0.

### Audit results

| Criterion | Result |
|---|---|
| Cycle audit, frozen (`cycle_readback.json`, `0240eab4…`) | **PASS**: 28/28 checks; snapshot unchanged |
| Exports | A000 and B000 physically supported across the export plane; no missing robot handoff |
| Q502 retention | A 1.853–2.022 N, B 1.854–2.019 N for 1 s (criterion 2.0 ± 0.15 N) |
| Filling reconstruction (restored reader `df5a7bc9`) | spill 2.0e-13 kg; weight-instrument error 0 |
| Process balances | 1.5e-10 kg; 6.2e-14 kg tracer; 1.5e-4 J |
| Robot FK discrepancy | 9.6 µm / 25.7 µrad |
| Recording audit, frozen (`recording_readback.json`, `d4536d91…`) | **PASS**: 2,453 frames, 0.1–490.5 s every 0.2 s |

### Event-derived stage times (s)

| Event | A000 | B000 |
|---|---:|---:|
| PICK departure | 178.95 | 323.20 |
| Q502 supported receipt | 200.45 | 344.70 |
| Retention hold | 230.20–231.20 | 374.45–375.45 |
| Q502 departure | 263.29 | 407.54 |
| Supported outbound entry | 290.10 | 434.35 |
| Supported external export | 345.19 | 489.47 |

### Package contents (report only)

- Contents come from the native receiver.
  - A000/B000: 1.004411 kg.
  - A001/B001: 1.005542 kg.
  - A002/B002: 1.005300 kg.
  - A003/B003: 1.003560 kg.
- Lanes A and B are mirror-identical.
- Each lane's sum, 4.0188125 kg, equals that head's integrated transfer to
  within 1e-13 kg.
- Other bodies remain finite work in progress when the two-order objective
  ends.

### Comparison with the 27 October cycle

The prepared-inlet cycle of 27 October ran 502.8 s, with exports at 357.45 s
and 501.78 s. This cycle exports each order about 12 s earlier.

## Scope

- Finite commissioning of two orders.
- Disclosed: the SLM-1 S2 deviation and the open SLM-STALL issue.
- Not claimed: the reject path, recovery, PLC/ROS2, capacity, or G0–G7.
- Next steps are in plan F3: settle the load-path configuration conflict and
  add crash/restart reservation reconciliation. A reject path with supported
  reject receiving is still part of F2's scope. SLM-STALL should be addressed
  before long or perturbed campaigns.

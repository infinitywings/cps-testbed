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

## F2 v2

Preregistration RKA `jrn_01M6HE45C6ZF0FTK24JYEK9ZWB`. It keeps the F1 v1
protocol and criteria; only the two declared repairs differ. Output
`cycle_v2`.

## Scope

- Finite commissioning of two orders.
- Not claimed: the reject path, recovery, PLC/ROS2, capacity, or G0–G7.

# Driven low-level trips on the adopted SLM-2b plant — 5 November 2026

The PI chose the driven trips as the next SLM-2b re-qualification (reply "选项1").
The earlier trip gates ran on the cold feed line: A1 (single line, failed its
1 s window) and A2 (dual line, passed). Neither ran on SLM-2b. Evidence is in
`outputs/native_trip_slm2b_20261105/`. Preregistration RKA `jrn_01M6N4KQQQTAGVBEFC6FKZ3M0S`.

## Plan (preregistered before any run)

**What carries over.**
- The filling plant (`CPSWetThermalSLM.FillingLineInputSLT` and its dual identity)
  has the same vessel geometry and the same initial state as the cold line:
  mix tanks 0.5 kg, reactor and buffer 1 kg, receiver 1 kg (read from RQ1 v1
  and A1 at t = 0).
- Every valve involved is a `MeteredPipe` with the declared first-order
  actuator, τ = 0.2 s. A2's 2 s settling window was derived from that actuator
  and applies unchanged.
- The A1 (`close-trip`) and A2 (`dual-asym`) programmes run unchanged.

**What is new: the filling plant's own low-level cut-offs.**
- **Waste route.** `to_waste` opens with the mix → reactor close (line 1 at
  30 s, line 2 at 45 s). The reactor-low switch must then cut reactor → waste
  as well as reactor → buffer.
- **Dosing heads.** Both heads of a line open after its expected buffer-low
  trip (line 1 at 62 s, line 2 at 82 s) and stay commanded open. The
  receiver-low switch must cut both.
- Utilities, jackets and the thermal plant stay idle.

**Declared code** (no plant or model change):
- [`line_channels.py`](../../sim/materialflow/line_channels.py): schedules
  `slt-close-trip` (130 s, 13 epochs) and `slt-dual-trip` (150 s, 21 epochs),
  each the A1/A2 schedule merged with the additions above. Existing schedules
  are unchanged.
- [`run_native_line_pilot.py`](../../setup/run_native_line_pilot.py): an `slt-`
  schedule runs on the filling SLT contract and records `cip`, `filling` and
  `steady_local` in its plan, so the replay generator sees the full command
  layout.
- New reader [`audit_native_trip_slt.py`](../../setup/audit_native_trip_slt.py)
  (SHA-256 `95b426b7…`).

**Regressions before the run.**
- The A2 reader, run with the revised schedule module, reproduces A2 v2's
  readback (identical apart from the spelling of the input paths; the input
  hashes are identical).
- A smoke run of the new reader on RQ1 v1's recorded rows, deliberately
  mislabelled `slt-close-trip`, completes. Balances and protection pass on
  that real data; the schedule-specific checks fail, as they must.

**Runs.** One native owner at a time; each step has a 7,200 s wall budget, and
exhaustion is censoring, not a pass.
- **TR1, single line.** The plant build `rq1_build_v1` is reused (same
  identity, `FillingLineInputSLT`). Pilot `slt-close-trip`; replay reference
  of its consumed transactions on the same plant, to 130 s.
- **TR2, dual line.** The plant build `rq2_build_v1` is reused
  (`DualFillingLineInputSLT`). Pilot `slt-dual-trip`; replay reference to 150 s.

**Verdict.** A run passes when `trip_gate_passed` is true. The reader checks:
- completion: exit 0, every row to the horizon;
- transport with the BOOL-INIT rule;
- receipts: one per schedule epoch, consumed at its tick;
- balances over the plant plus dosing-head transfers and utilities:
  mass 1e-5 kg, tracer 1e-10 kg, energy 5 J, utility water 1e-5 kg;
- the replay reference within the frozen bounds, with identical applied
  commands;
- row-wise protection logic for transfers, the waste route and the dosing
  heads, with the BOOL-INIT rule at t = 0;
- movement through recirculation and the three transfers;
- every commanded closure: |flow| ≤ 1e-4 kg/s from 2 s after the close;
- every driven trip (five per line: reactor → buffer, buffer → receiver,
  reactor → waste, head A and head B):
  - it cuts a still-commanded valve;
  - it latches to the horizon (vessel below 0.015 m, effective command 0);
  - |flow| ≤ 1e-4 kg/s from 2 s after the cut.

**Report only:** trip times and their order; post-cut flow decay; the
comparison with A1/A2; wall cost.

## Scope

- Cold hydraulics on the adopted filling plant.
- Not claimed: high-level trips, thermal trips, recipe, CIP, dual CIP,
  PLC/ROS2, or G0–G7.

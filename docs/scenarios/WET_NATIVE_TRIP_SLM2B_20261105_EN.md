# Driven low-level trips on the adopted SLM-2b plant — 5 November 2026

The PI chose the driven trips as the next SLM-2b re-qualification (reply "选项1").
The earlier trip gates ran on the cold feed line: A1 (single line, failed its
1 s window) and A2 (dual line, passed). Neither ran on SLM-2b. Evidence is in
`outputs/native_trip_slm2b_20261105/`. Preregistration RKA `jrn_01M6N4KQQQTAGVBEFC6FKZ3M0S`;
finding `jrn_01M6N561WC53WBEB7RHP16JWEZ`. Portable copies are in
[`docs/evidence/trip-slm2b-20261105/`](../evidence/trip-slm2b-20261105/).

**Result: TR1 and TR2 both pass every preregistered criterion.** All 15
driven low-level trips cut a still-commanded valve, latch to the horizon and
leave at most 2.6e-6 kg/s two seconds after the cut. This covers the reactor-low
and buffer-low trips of A1/A2 on both lines, and, for the first time, the waste
route and the dosing heads.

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

## Results

### TR1 (single line, `slt-close-trip`): PASS

Pilot `tr1_pilot_v1`; audit readback `tr1_audit_v1/readback.json` (`28d7d4a5…`).

| Criterion | Result |
|---|---|
| Completion; native exit 0 | 1,301 rows to 130 s; 13/13 receipts |
| Transport | pass; BOOL-INIT `line[1].receiverHigh` at t = 0 handled by the rule |
| Balances | 5.4e-10 kg / 6.5e-16 kg / 1.9e-4 J / 0 utility water |
| Replay reference | 9.5e-8 kg, 6.3e-13 kg, 0.0099 J, 0.080 Pa, 1.2e-6 kg/s, 5.2e-8 K; applied commands identical |
| Protection, waste, dosing-head logic | 0 / 0 / 0 violations |
| Movement | recirculation 2.14 kg; to reactor / buffer / receiver 0.55 / 0.69 / 1.26 kg |
| Four commanded closures, \|flow\| from 2 s after the close | ≤ 2.9e-5 kg/s |

| Driven trip | Cut at | Level at cut | Flow at cut | \|flow\| from 2 s after | Latched |
|---|---:|---:|---:|---:|---|
| reactor-low → reactor → buffer | 39.5 s | 0.01474 m | – | 1.6e-6 kg/s | yes |
| reactor-low → reactor → waste | 39.5 s | 0.01474 m | 0.037 kg/s | 1.7e-6 kg/s | yes |
| buffer-low → buffer → receiver | 54.0 s | 0.01489 m | – | 1.7e-6 kg/s | yes |
| receiver-low → head A | 95.0 s | 0.01500 m | 0.023 kg/s | 1.1e-6 kg/s | yes |
| receiver-low → head B | 95.0 s | 0.01500 m | 0.023 kg/s | 1.1e-6 kg/s | yes |

### TR2 (dual line, `slt-dual-trip`): PASS

Pilot `tr2_pilot_v1`; audit readback `tr2_audit_v1/readback.json` (`579aace5…`).

| Criterion | Result |
|---|---|
| Completion; native exit 0 | 1,501 rows to 150 s; 21/21 receipts |
| Transport | pass; BOOL-INIT `line[2].temperatureHigh` at t = 0 handled by the rule |
| Balances | 2.9e-10 kg / 8.2e-14 kg / 5.3e-5 J / 0 utility water |
| Replay reference | 5.6e-7 kg, 1.2e-12 kg, 0.058 J, 0.052 Pa, 1.6e-6 kg/s, 5.3e-8 K; applied commands identical |
| Protection, waste, dosing-head logic | 0 / 0 / 0 violations |
| Movement, line 1 | recirculation 2.07 kg; to reactor / buffer / receiver 0.54 / 0.69 / 1.25 kg |
| Movement, line 2 | recirculation 4.38 kg; to reactor / buffer / receiver 1.16 / 1.16 / 1.72 kg |
| Eight commanded closures, \|flow\| from 2 s after the close | ≤ 5.6e-5 kg/s |

| Driven trip | Line 1 cut at | \|flow\| from 2 s after | Line 2 cut at | \|flow\| from 2 s after |
|---|---:|---:|---:|---:|
| reactor-low → reactor → buffer | 39.3 s | 2.6e-6 kg/s | 57.6 s | 1.8e-6 kg/s |
| reactor-low → reactor → waste | 39.3 s | 2.6e-6 kg/s | 57.6 s | 1.8e-6 kg/s |
| buffer-low → buffer → receiver | 53.9 s | 1.6e-6 kg/s | 72.5 s | 1.6e-6 kg/s |
| receiver-low → head A | 94.9 s | 1.0e-6 kg/s | 125.0 s | 7.5e-7 kg/s |
| receiver-low → head B | 94.9 s | 1.0e-6 kg/s | 125.0 s | 7.5e-7 kg/s |

All ten trips latched to 150 s. Final levels: every reactor 0.0142 m, buffer
0.0146 m and receiver 0.0148 m, held just below the 0.015 m switch.

### Report only

- **Order and timing.** On each line the trips follow the drainage path:
  reactor, then buffer, then receiver.
  - The open waste route drains the reactor faster than in A1/A2, so the
    reactor-low trip comes about 7 s earlier: line 1 at 39.5 s against A1's
    46.2 s and A2's 45.9 s.
  - The buffer-low trip moves with it: 54.0 s against 60.7 s (A1) and 60.3 s (A2).
  - On line 2 the two trips come at 57.6 s and 72.5 s, against 64.6 s and
    79.5 s in A2.
- **Shared supply.** The second line's start does not change line 1's trip
  times: 39.3 s and 53.9 s against TR1's 39.5 s and 54.0 s.
- **Post-cut decay.** The largest flow 2 s after any cut is 2.6e-6 kg/s,
  38 times below the bound. This is consistent with the τ = 0.2 s actuator
  (A2: 2.5e-6 kg/s).
- **Cost.**
  - TR1: 56 s of wall time for the 130 s pilot plus an 87 s reference. A1
    needed 265 s and 263 s on the cold smooth-check feed line.
  - TR2: 162 s plus a 190 s reference. A2 needed 717 s and 1,395 s.

## Scope

- Cold hydraulics on the adopted filling plant.
- Not claimed: high-level trips, thermal trips, recipe, CIP, dual CIP,
  PLC/ROS2, or G0–G7.

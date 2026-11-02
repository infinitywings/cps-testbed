# Closing and driven-trip gate (plan A1), adopted single line — 2 November 2026

This is plan phase A1 of [the whole-testbed plan](../PLAN_WHOLE_TESTBED_20261102_EN.md).
It was preregistered in RKA `jrn_01M6F03F6JCGH73HTGBKP06G39` before any run.
Evidence is in `outputs/wet_native_closetrip_20261102/`; the audit readback is
`trip_gate_audit_v1/readback.json` (`d80c4f4d…`).

**Verdict: FAIL** on one preregistered criterion, the post-trip flow window.
- Every other criterion passed.
- Both driven trips occurred and latched.
- The failing quantity is fully explained by the declared valve actuator lag.
- Per the no-post-hoc-threshold rule, the verdict stands. Fresh trip evidence
  will come from a new preregistered gate (A2) whose settling window is derived
  in advance from the actuator constants.

## Schedule `close-trip`

80 s, 801 ticks, 12 epochs.

| Time | Command |
|---:|---|
| 0–26 s | The cold-transfer schedule (pumps, inlets, recirculation, three transfers) |
| 30 s | close mix2 → reactor |
| 34 s | close stock inlet |
| 38 s | close water inlet |
| 42 s | recirculation off |
| 66 s | both supply pumps off |

Reactor → buffer and buffer → receiver stay **commanded open** throughout. Only
the local low-level switches (level < 0.015 m) may cut them. The reference is
`CPSWetTransferGate.CloseTripReference`.

## Results

| Criterion | Result |
|---|---|
| Complete run | 801 rows to 80 s, exit 0, 12/12 receipts |
| Readback transport | pass |
| Prefix balances M / T / E | 6.2e-11 kg / 1.8e-16 kg / 3.8e-4 J |
| Reference maxima | mass 1.0e-7 kg, tracer 9.7e-14 kg, energy 0.011 J, pressure 0.081 Pa, flow 6.3e-7 kg/s; command vectors identical |
| Movement | recirculation 2.13 kg; toReactor / toBuffer / toReceiver 0.43 / 0.99 / 1.56 kg |
| Protection logic | 0 violations over 801 rows |
| Commanded closures, \|flow\| ≤ 1e-4 kg/s from 2 s after the close | pass for all four. Maxima: to_reactor 3.3e-6, stock 9.1e-6, water 9.4e-6, recirculation 3.4e-5 kg/s |
| Driven trip, reactor-low cuts reactor → buffer | trips at 46.2 s (level 0.01494 m), latched to 80 s; **flow 1 s after the cut 3.2e-4 kg/s > 1e-4: FAIL** |
| Driven trip, buffer-low cuts buffer → receiver | trips at 60.7 s (level 0.01495 m), latched to 80 s; **flow 1 s after the cut 3.2e-4 kg/s > 1e-4: FAIL** |

## Cause of the failure

The flow after each cut decays exponentially, by a factor of about 12 per
0.5 s:

| Time after cut | 0 s | 0.2 s | 0.5 s | 1.0 s | 1.5 s | 2.0 s | 3.0 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| reactor → buffer flow (kg/s) | 4.2e-2 | 1.9e-2 | 4.0e-3 | 3.2e-4 | 2.6e-5 | 2.2e-6 | 1.5e-8 |

- **What it is.** This is the first-order valve actuator, `CPSProcess.Actuator`
  with τ = 0.2 s and rate 5 /s, closing the transfer valve. It is not a leak
  or a hold-up drain: the retained pipe inventory stays at 25.06 g
  throughout. The flow integrated after the cut, 9.8 g, equals the metered
  transfer after the cut.
- **Expected settling.** With τ = 0.2 s, flow falls from 0.043 kg/s to the
  1e-4 kg/s bound in about ln(430) · 0.2 ≈ 1.2 s. The flow first reaches the
  bound 1.3 s after the reactor cut and 1.3 s after the buffer cut.
- **Why the criterion was wrong.** The 1 s trip window was inconsistent with
  the declared actuator, while the commanded closures were given 2 s. This is
  a preregistration error, not a plant fault. The plant behaved as modelled.

## Report-only items

- **Prefix identity.** Over 0–20 s the run equals the cold-transfer pilot
  exactly (all compared channels, maximum difference 0.0;
  `prefix_vs_transfer_v1`).
- **Final state.** Reactor 0.0146 m and buffer 0.0146 m, both held just below
  the 0.015 m switch with no chattering. Receiver 0.0513 m.
- **Cost.**
  - Pilot wall 265 s for 80 s; offline reference 263 s.
  - LOG_STATS: 1,059,241 steps, 25,239 Jacobians and 16,394 error-test
    failures.

## Consequence for the plan

- A1 is recorded as failed and preserved.
- The trip-response property is retested on fresh data in A2. Its settling
  window will be fixed before the run from the actuator constants, as the
  first time after which a first-order closure from nominal flow must be below
  the frozen flow bound, with margin.
- Scope: a cold single line. High-level trips are not covered, and nothing
  here claims thermal, recipe, CIP or G0–G7 qualification.

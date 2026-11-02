# Asymmetric dual-line gate (plan A2) — 2 November 2026

This is plan phase A2 of [the whole-testbed plan](../PLAN_WHOLE_TESTBED_20261102_EN.md).
It was preregistered in RKA `jrn_01M6F0TWTXRNYHBP1GCMV1TRW5` before any run.
Evidence is in `outputs/wet_native_dualasym_20261102/`; the audit readback is
`asym_gate_audit_v2/readback.json` (`769b9306…`).

**Verdict: PASS** on every preregistered criterion.

## Setup

- **Plant.** The adopted dual default, `CPSWetSmoothCheckDual.FeedLineInput`:
  two lines on shared finite water and stock supplies, tolerance 1e-9, DASSL
  order ≤ 5.
- **Schedule `dual-asym`.** 100 s, 1001 ticks, 19 epochs:

  | Command | Line 1 | Line 2 |
  |---|---|---|
  | water inlet | 2–38 s | 6–70 s |
  | stock inlet | 10–34 s | 14–70 s |
  | recirculation | 20–42 s | 24–74 s |
  | mix → reactor | 22–30 s | 28–45 s |
  | reactor → buffer | from 24 s | from 32 s |
  | buffer → receiver | from 26 s | from 34 s |

  Supply pumps run at 0.8 from 1 s to 80 s. Reactor → buffer and
  buffer → receiver stay commanded open on both lines, so closing mix → reactor
  drives two low-level trips per line.
- **Trip settling window.** 2 s, fixed before the run from the declared valve
  actuator: τ · ln(0.06 / 1e-4) = 1.28 s, plus margin. The failed A1 gate used
  an inconsistent 1 s window ([A1 report](WET_NATIVE_CLOSE_TRIP_GATE_20261102_EN.md)).
- **Launch history.** The first launch failed before any build or simulation:
  a builder argument-order crash (RKA `jrn_01M6F0Y1G46V0WP4GR7W41QBG3`). Its
  logs are kept. The fix touched no criterion, schedule, model or audit, and
  the gate ran as v2. The audit was executed from a snapshot of commit
  `1c628e9`, whose reader hashes (`2d6b432a`, `a79e1005`) match the
  preregistration.

## Results

| Criterion | Result |
|---|---|
| Complete run | 1001 rows to 100 s, exit 0, 19/19 receipts |
| Readback transport | pass |
| Prefix balances M / T / E | 4.7e-9 kg / 8.0e-16 kg / 6.9e-4 J |
| Reference maxima | mass 1.1e-6 kg, tracer 1.2e-12 kg, energy 0.11 J, pressure 0.058 Pa, flow 1.4e-6 kg/s (both recirculation flows included); command vectors identical |
| Movement, line 1 | recirculation 2.07 kg; toReactor / toBuffer / toReceiver 0.41 / 0.98 / 1.54 kg |
| Movement, line 2 | recirculation 4.36 kg; toReactor / toBuffer / toReceiver 0.90 / 1.47 / 2.03 kg |
| Protection logic | 0 violations over 1001 rows on both lines |
| Eight commanded closures, \|flow\| from 2 s after the close | ≤ 5.7e-5 kg/s (largest: line 2 recirculation) |
| Line 1 reactor-low trip → reactor → buffer cut | 45.9 s, latched; flow 2 s after the cut 1.7e-6 kg/s |
| Line 1 buffer-low trip → buffer → receiver cut | 60.3 s, latched; 2.5e-6 kg/s |
| Line 2 reactor-low trip | 64.6 s, latched; 2.5e-6 kg/s |
| Line 2 buffer-low trip | 79.5 s, latched; 2.2e-6 kg/s |

The trip times match the preregistered expectations: about 46 s and 60 s for
line 1, about 65 s and 80 s for line 2.

## Report-only items

- **Shared-supply coupling.** It is causal and visible:

  | Time | Line 1 water feed | Line 2 water feed | Water header pressure |
  |---:|---:|---:|---:|
  | 5.9 s | 0.115 kg/s | 0 | 110.6 kPa |
  | 7.0 s | 0.077 kg/s | 0.077 kg/s | 102.9 kPa |

  Opening line 2's water inlet cuts line 1's feed by 33 %. The stock side
  behaves the same way: line 1's stock feed falls from 0.113 to 0.075 kg/s
  when line 2's stock inlet opens at 14 s, and the stock header falls from
  110.4 to 103.0 kPa. The two lines share the finite supply hydraulically, not
  by bookkeeping.
- **Cost.**
  - Pilot wall 717 s; offline reference 1,395 s.
  - LOG_STATS: 1,611,485 steps, 49,102 Jacobians and 32,167 error-test
    failures.

  Nineteen dual-line input events are expensive. Plan item A3 measures the
  long-horizon cost before the recipe horizons are fixed.

## Scope

- Cold hydraulics only. High-level trips are not covered, and nothing here
  claims thermal, recipe, CIP or G0–G7 qualification.
- The low-level protection response is now qualified on fresh data for both
  lines.

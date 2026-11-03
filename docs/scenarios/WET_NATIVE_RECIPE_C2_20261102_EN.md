# Closed-loop recipe batch (plan C2) — 2 November 2026

This is plan phases C1 and C2 of [the whole-testbed plan](../PLAN_WHOLE_TESTBED_20261102_EN.md).
Evidence is in `outputs/wet_native_recipe_20261102/`.

## C1: control and audit chain

- **Controller.** [`sim/materialflow/recipe_plc.py`](../../sim/materialflow/recipe_plc.py)
  is a replaceable recipe soft-PLC. It scans every 0.1 s and runs one
  sequencer per line: wait → water → stock → mix → transfer → heat → hold →
  cool → release → done. It also runs hysteresis thermostats for the utility
  skids.
- **What it sees.** It receives only public instruments, filtered by the
  runner:
  - the measured mixing, reactor and buffer masses;
  - the two mix fractions;
  - a 1 s reactor thermometer;
  - the utility reservoir thermometers.
- **How it acts.** It acts only through epoch/receipt transactions. Local
  protection switches stay in the plant. The recipes are the PI-frozen
  synthetic R1 and R2 (D2).
- **Runner.** [`setup/run_native_recipe.py`](../../setup/run_native_recipe.py)
  runs the closed loop.
- **Reference.** [`setup/make_replay_reference.py`](../../setup/make_replay_reference.py)
  turns the run's consumed transactions into a fixed offline Modelica
  programme on the same plant. Agreement with it checks the native I/O path;
  the controller logic is not re-implemented.
- **Audit.** [`setup/audit_native_recipe.py`](../../setup/audit_native_recipe.py)
  judges the recipe outcome from recorded physical truth:
  - stock share from the metered feeds;
  - true reactor temperature in band;
  - release temperature;
  - delivered mass.

  It also checks transport, receipts, balances, the reference and the
  protection logic.
- **Result size.** Recipe and replay builds keep only the I/O contract's
  channels in their result files: 248 instead of about 6,000 columns, with 0
  channels missing (`filter_probe_v1`).

## C2 v1: FAIL (G0 design flaw found)

Preregistration RKA `jrn_01M6F711D4N74P0YMN9CH7PNMV`; finding
`jrn_01M6F7KMHW8F71TW7M921EM9Z8`.

- **Phases that worked.** Charging (water to 114 s, stock to 175 s) and mixing
  (|f1 − f2| < 3e-8) worked.
- **The stall.** The mix → reactor transfer stalled with 4.85 kg still in the
  mix tanks. The mix2 surface (1.2 + 0.142 m) had reached the reactor surface
  (0.8 + 0.54 m). A 0.4 m gravity drop cannot deliver a 20 kg batch. The
  legacy cold sequence hid this by draining the reactor at the same time.
- **Numerical failure.** At 2,751 s DASSL failed to converge (h = 1e-7 s),
  6 s after a utility event, with the open transfer line at near-zero head.
  This is logged as open issue **STAG-OPEN**: an open line at stagnation is
  numerically fragile.
- **Declared revisions for v2.**
  - Elevated mixing deck: the mix → reactor drop goes from 0.4 to 1.0 m over
    a 1.1 m pipe, so the mix floor sits 0.15 m above the reactor's high-level
    surface.
  - Controller transfer-stall timeout.
  - The runner keeps partial results.
  - The 3D build derives support heights from the model's rises.

## C2 v2: closed loop qualifies, recipe outcome FAIL

Preregistration RKA `jrn_01M6F7KN49ATWR5ZKDJ9822S1V`; finding
`jrn_01M6F8NYADTZW9GGSBHV5SN23W`. The audit readback is `r1_audit_v2`
(`eaab8d63…`).

| Criterion | Result |
|---|---|
| Transport | pass; BOOL-INIT `temperatureHigh` at t = 0 reported per the declared rule |
| Controller transactions | 16/16 consumed on their tick |
| Balances: process / tracer / utility water / energy | 5.4e-9 kg / 1.4e-14 kg / 0 / 7.1e-4 J |
| Replay reference | mass 2.0e-7 kg, tracer 9.5e-14 kg, energy 0.021 J, pressure 0.11 Pa, flow 1.2e-6 kg/s, temperature 6.0e-8 K; commands identical |
| Protection logic | 0 violations |
| Stock share | 0.325 (12.45 kg water, 6.00 kg stock); pass (0.30 ± 0.03) |
| Transfer | 338.9 → 642.5 s to the 1.8 kg heel; the elevated deck works |
| **Hold** | **43 s in band; fail** |
| Release / delivery | not reached |

**Cause of the hold failure.**
- The thermostat closed the hot jacket at 55.5 °C. The jacket's metal wall and
  water (about 7 kJ/K at about 70 °C) kept heating the reactor, which
  overshot to 56.27 °C.
- The reactor has no heat path other than the jackets, and the controller had
  no cooling trim. It therefore stayed at 56.27 °C, outside ±1 K, until the
  3,600 s horizon.
- **Physics gap noted.** Process vessels have no ambient heat loss. This is a
  candidate declared revision for later.

**Cost.** The run took 559 s of wall time for 3,600 simulated seconds, and the
replay reference 413 s.

## C2 v3

Preregistration RKA `jrn_01M6F8NYWH7KBAHVVW29M8H9VA`. This is a declared
controller revision; the plant and the frozen audit are unchanged.
- The heat phase ends 1.5 K below the setpoint, to anticipate the jacket
  discharge.
- The hold is split-range: hot jacket below sp − 0.5 K, cold jacket above
  sp + 0.5 K, both closed within ±0.25 K.

## C2 v3 result: PASS

The audit readback is `r1_audit_v3/readback.json` (`a11e20fd…`). This is the
first complete closed-loop synthetic production batch on the native wet line.
The controller acts only on public instruments and only through native
transactions.

| Phase (controller log) | Start |
|---|---:|
| water | 2.0 s |
| stock (measured mix ≥ 14 kg) | 114.1 s |
| mix (measured mix ≥ 20 kg) | 174.9 s |
| transfer (\|f1 − f2\| ≤ 3e-8 after 164 s of mixing) | 338.9 s |
| heat (mix heel < 1.8 kg) | 642.5 s |
| hold (53.5 °C anticipation point) | 1,117.7 s |
| cool (180.1 s within ±1 K) | 1,311.0 s |
| release (≤ 36 °C) | 1,820.9 s |
| done (reactor heel ≤ 1 kg) | 2,166.6 s |

| Criterion (from physical truth) | Result |
|---|---|
| Stock share, metered | 0.325 (12.45 kg water, 6.00 kg stock); pass |
| True reactor temperature within 55 ± 1 °C during the hold | 181.0 s; pass. Maximum 55.50 °C, no overshoot |
| True reactor temperature at release start | 35.97 °C; pass |
| Delivered reactor → buffer | 18.29 kg; pass |
| temperatureHigh after t = 0 | never |
| Transport | pass; BOOL-INIT at t = 0 reported per the declared rule |
| Controller transactions | 26/26 consumed on their tick |
| Balances: process / tracer / utility water / energy | 5.8e-9 kg / 1.4e-14 kg / 0 / 0.14 J |
| Replay reference | mass 3.4e-7 kg, tracer 1.6e-13 kg, energy 0.22 J, pressure 0.11 Pa, flow 9.7e-7 kg/s, temperature 3.8e-7 K; commands identical |
| Protection logic | 0 violations |

**Split-range hold in action.**
- 1,117.7 s: heating stops at the 53.5 °C anticipation point, and the jacket
  discharge carries the reactor to 55.5 °C.
- 1,200.8 s: the cold jacket trims.
- 1,230.2 s: the hot jacket reopens.
- During release, the buffer discharges to the receiver from 1,835.4 s, once
  it holds at least 2 kg.

**Cost.**
- The run took 564 s of wall time for 2,196.6 simulated seconds (1,090,971
  steps); the replay reference took 408 s.
- A complete 36-minute batch therefore simulates in under 10 minutes.

**Scope.**
- One synthetic R1 batch on one line.
- Not covered: CIP, repeated batches, R2, the dual line on shared utilities,
  filling, external PLC/ROS2, and G0–G7 admission.
- Open issues: BOOL-INIT, STAG-OPEN, and the missing ambient heat loss of the
  process vessels.

## C3: dual-line staggered R1/R2 on shared supplies and utilities — FAIL on one criterion

Preregistration RKA `jrn_01M6F9XD58XHEZ2AM62VSZQ37Z`. Launch v1 was refused
before any simulation: the two-line I/O contract named the single-line model
(RKA `jrn_01M6FA0GYTMM803YGTCG509Q0A`). After the fix it ran as v2. The audit
readback is `dual_audit_v2/readback.json` (`a951b6a9…`).

| Criterion | Line 1 (R1 from 2 s) | Line 2 (R2 from 60 s) |
|---|---|---|
| Done | 2,591.7 s | 2,778.2 s |
| Metered stock share | 0.324; pass (0.30 ± 0.03) | **0.657; fail** (0.60 ± 0.03) |
| True in-band hold | 181.0 s at 55 ± 1 °C (max 55.44 °C) | 241.0 s at 60 ± 1 °C (max 60.43 °C) |
| Release temperature | 35.99 °C | 35.98 °C |
| Delivered to buffer | 18.27 kg | 16.30 kg |
| temperatureHigh after t = 0 | never | never |

Global results:
- 27/27 transactions.
- Balances 9.5e-9 kg / 3.2e-15 kg / 0 utility water / 0.15 J.
- Replay reference: 2.7e-7 kg, 3.2e-13 kg, 0.23 J, 0.12 Pa, 1.9e-6 kg/s,
  3.9e-7 K; commands identical.
- 0 protection violations.
- No BOOL-INIT occurrence in this build.

**Why line 2 fails: a definition mismatch fixed in the preregistration.**
- The controller counts the 1.58 kg initial water heel in the mix tanks as
  part of the batch. It switches from water to stock at a measured 7.2 kg and
  stops at 18 kg, so it charges 10.8 kg of stock into an 18 kg batch. By its
  own definition that is exactly 0.60.
- The audit's share counts the metered feeds only and leaves out the heel.
  R1 passed only because its bias is smaller.
- The verdict stands as preregistered.

**Report only: product composition from physical truth.** This is the tracer
in the delivered product divided by the stock tracer fraction (2e-6).

| Run | Delivered | Stock share of the product |
|---|---:|---:|
| C2 v3, R1 | 18.29 kg | 0.282 |
| C3 line 1, R1 | 18.27 kg | 0.281 |
| C3 line 2, R2 | 16.30 kg | 0.561 |

Each reactor also starts with a 1 kg water heel. The product is therefore
diluted to about 6.0/21 ≈ 0.286 (R1) and 10.8/19 ≈ 0.568 (R2). This is a
genuine heel carry-over effect. In repeated batches it becomes carry-over of
the previous product.

**Report only: shared-resource contention.**
- Line 1's water feed falls from 0.112 to 0.068 kg/s while line 2 charges.
  In the single-line run at the same time it was 0.107 kg/s.
- While both reactors heat (688–1,245 s), the jackets draw up to 13.4 kW
  against the 9 kW heater, which stays on 100 % of the time. The hot
  reservoir sags from 75 °C to 69.4 °C.
- Line 1's heat-up takes 557 s instead of 475 s alone (+17 %).

**Cost.** The run took 1,061 s of wall time for 2,808 simulated seconds
(1,380,990 steps); the replay reference took 1,308 s.

**Prospective rule from D2 on (declared before any phase-D data).**
- Product quality is judged from physical truth: the tracer-derived stock
  share of the delivered product must be within ±0.03 of the recipe share.
- To meet this, the controller gets heel-aware charging. It reads the public
  reactor mass before charging and assumes the heel has the previous batch's
  composition (water before the first batch).
- C2 v3 and C3 keep their verdicts.

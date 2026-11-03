# Repeated production with CIP and changeover (plan D1/D2) — 3 November 2026

This is plan phases D1 and D2 of [the whole-testbed plan](../PLAN_WHOLE_TESTBED_20261102_EN.md).
Evidence is in `outputs/wet_native_cip_20261103/`. Preregistration RKA
`jrn_01M6FCSBETYXFZ21147CQY9ZP3`; prospective product-share rule
`jrn_01M6FCEHHD24MJR7PSTK9VW335`.

## D1: plant, controller and audit

- **Plant.** `CPSWetThermal.ProductionLineInput` is the C2 jacketed line
  (elevated deck, constant-property utilities) plus a CIP route:
  - a reactor bottom drain (metered smooth-check pipe, 0.4 m drop) to a finite
    50 L waste tank holding 0.5 kg at the start;
  - local protection that closes the drain on waste-high (0.85 m) or
    reactor-low (< 0.015 m).

  The non-CIP thermal I/O contract is byte-identical to the committed one, so
  the C2/C3 evidence is untouched.
- **Controller.** [`RecipePLC` v4](../../sim/materialflow/recipe_plc.py) runs a
  program list per line without any state reset between steps. It adds:
  - **heel-aware charging.** The stock target is share × (batch + reactor heel)
    − assumed heel share × (mix heel + reactor heel). The heel is assumed to
    be water at the start and after CIP, and the previous product after a
    batch.
  - **CIP (D4).** Three 4 kg water rinses go through the water feed, the mix
    tanks and the transfer. Rinse 1 is heated to at least 45 °C and circulated
    for 60 s. Each rinse is drained reactor → waste down to 0.6 kg.
  - **Buffer → receiver discharge** whenever product is buffered, with a 60 s
    stall close.
- **Audit.** [`setup/audit_native_production.py`](../../setup/audit_native_production.py)
  judges every program step from recorded physical truth:
  - product share from the delivered tracer;
  - holds and release from the true reactor temperature;
  - CIP rinse temperature, reactor-heel cleanliness, mass drained to waste and
    waste-route protection.

  It also checks transport, receipts, balances (including the waste nodes),
  the replay reference and the protection logic.

## D2 v1: production outcome PASS, gate FAIL on one t = 0 row

Program R1 → CIP → R2 on one line from 2 s; horizon 6,000 s. Finding RKA
`jrn_01M6FH27HPJKNBTJ8CFCF66SFS`. The audit
readback is `production_audit_v1/readback.json` (`d33334a4…`).

| Program step | Window | Result (physical truth) |
|---|---|---|
| R1 | 2.0 – 2,181.5 s | stock share **0.296** (0.30 ± 0.03); hold 181.0 s in 55 ± 1 °C (max 55.50 °C); release 35.97 °C; 18.28 kg delivered — **pass** |
| CIP | 2,181.5 – 2,992.8 s | rinse 1 ≥ 45 °C for the full 60 s circulation; final reactor heel 0.593 kg at a tracer fraction of **2.1 %** of R1's product (limit 10 %); 12.59 kg drained to waste — **pass** |
| R2 | 2,992.8 – 5,273.8 s | stock share **0.595** (0.60 ± 0.03); hold 241.0 s in 60 ± 1 °C (max 60.44 °C); release 35.97 °C; 15.87 kg delivered — **pass** |

| Criterion | Result |
|---|---|
| Complete; native process exit 0 | yes; program done at 5,273.8 s, run end 5,303.8 s |
| Transport (BOOL-INIT rule) | pass; `line[1].receiverHigh` reads True at t = 0 in the public stream |
| Controller transactions | 76/76 consumed on their tick |
| Balances: process / tracer / utility water / energy | 1.0e-8 kg / 2.2e-14 kg / 0 / 0.16 J |
| Replay reference | mass 3.4e-7 kg, tracer 4.3e-13 kg, energy 0.33 J, pressure 0.12 Pa, flow 1.2e-6 kg/s, temperature 6.5e-6 K; commands identical |
| Waste-route protection | 0 violations; waste never high |
| temperatureHigh after t = 0 | never |
| **Protection logic** | **1 violation — fail** |

**Why the gate fails.**
- The single violation is the t = 0 row. `receiverHigh` reads True while the
  receiver level is 0.020 m.
- This is the BOOL-INIT stale Boolean of the stock OPC UA server (the native
  result has False). In this build it lands on `receiverHigh`, not
  `temperatureHigh` as in C2.
- The frozen audit applied the BOOL-INIT exclusion to transport only, not to
  the protection consistency check.
- No command was nonzero at t = 0, and the controller does not act at t = 0.
  The physical run is therefore unaffected.
- The preregistered verdict stands: **FAIL**.

**Report only.**
- **Carry-over into R2.** At R2's start the mix tanks and reactor held 1.75 kg
  containing 9.2e-9 kg of tracer. That is 0.05 % of the tracer R2 delivered.
- **Waste.** 13.10 kg (level 0.26 m) at 6.5 % of the stock fraction.
- **False discharge stalls.** Three "DISCHARGE STALLED" events occurred during
  R2's release (5,002.6 s, 5,080.8 s, 5,163.5 s).
  - The reactor was still feeding the buffer faster than the buffer drained,
    so the buffer mass did not fall. The stall test misread this as gravity
    equalisation.
  - Each time the discharge reopened after +1 kg and the run was unaffected,
    but this is a controller logic flaw.
- **Receiver capacity.** The receiver ended at 27.8 kg (0.56 m), with 8.3 kg
  still in the buffer. Its level rises about 0.020 m/kg, so the 0.85 m
  receiverHigh is reached after about two batches per line. Repeated
  production beyond that needs the filling stage (phase F) or a receiver
  outlet.
- **Utilities.** The hot reservoir minimum was 73.6 °C.
- **Cost.** The run took 2,650 s of wall time for 5,304 simulated seconds; the
  replay reference took 1,544 s.
- **Visual replay.**
  `outputs/wetplant_visual_20261102/replay_production_d2v1/replay.mp4`.
  It has 2,652 frames, one per 2 s simulated (stride 20). At 25 fps that is
  50× real time, about 106 s of video. The earlier C2 and B1 replay
  manifests mis-stated their stride. They were corrected afterwards from
  their row counts (8 and 5), and the renderer now records the stride.

## Prospective revisions for D3 (declared before any D3 data)

- **Audit (BOOL-INIT in the protection check).** The protection consistency
  check applies the same BOOL-INIT rule as transport. Discrete switch rows at
  t = 0 are reported separately, not counted as violations, provided every
  command is 0 at t = 0. That last condition is checked.
- **Controller (discharge stall).** The stall test runs only while the line's
  reactor → buffer transfer is closed. While product flows in, a non-falling
  buffer is not a stall.
- D2 v1 keeps its verdict. Its production outcome is evidence for repeated
  production with CIP on one line, not a formal gate pass.

## D3: dual-line production with CIP — CENSORED

Preregistration RKA `jrn_01M6FH5B2ZJNE1NPK2DYZTTPGV`.

**v1 was refused before any simulation.** The builder caps declared horizons
at 7,200 s, and the launch asked for 8,000 s (RKA
`jrn_01M6FH6JHCM131DA1R2MS124W9`). v2 is the same plan with a 7,200 s
horizon.

**v2 is censored by the wall budget** (RKA
`jrn_01M6FRTZ2CJ0TVFZBAF0ED3NWA`). The run used its full 7,200 s of wall
time and stopped at 3,036.2 s simulated. No program completed. This is
censoring: it is neither a pass nor a physics verdict.

Progress up to that point:
- **Line 1:** R1 done at 2,589.9 s. The hot CIP rinse circulated from 2,832
  to 2,892 s and was drained, and rinse 2 was charged.
- **Line 2:** R2 done at 2,777.7 s, and rinse 1 reached 45 °C at 3,020 s.
- **Transactions:** 45 consumed.

**Wall profile.** Measured from `io_events.jsonl`:
- **Normal:** quiet windows cost about 8 wall-s per 100 simulated seconds, and
  event windows 54–654 s.
- **Slow regime:** from about 2,900 s a persistent stiff regime set in at
  about 45 wall-s per simulated second; 2,900–3,000 s alone took 3,284 s. It
  persisted across several command changes.
- **What coincided with it:** line 2's hot jacket branch carried 0.336 kg/s,
  while line 1's closed hot branch decayed through near-zero flows
  (1.7e-47 → 2.6e-160 kg/s). The native log shows min/max warnings on
  `hot.branchFlow[1]` near −8e-95.

**Open issue.** This is logged as **DUAL-CIP-STIFF**, related to STAG-OPEN. It
needs a solver-statistics or Jacobian diagnosis of that window before a dual
CIP rerun. The single line ran the same programme at 0.5 wall-s per simulated
second (D2).

**Partial audit (report only).** The frozen audit cannot serialise a censored
run, because steps that never started have an infinite start time. It was
therefore run unchanged through a wrapper that writes infinity as a string.
The readback is `production_dual_audit_v2_partial_reportonly/`.

| Item | Result |
|---|---|
| Line 1 R1 | stock share **0.295**; hold 181.0 s in band; 18.26 kg delivered; passes |
| Line 2 R2 | stock share **0.592**; hold 241.0 s in band; 16.29 kg delivered; passes |
| CIP steps | not complete (censored) |
| Balances | 1.3e-8 kg / 6.6e-14 kg / 0.06 J / 0 utility water |
| Replay reference | 3.8e-7 kg, 5.5e-13 kg, 0.11 J, 0.12 Pa, 1.5e-6 kg/s, 1.8e-6 K; commands identical |
| Protection | 0 violations; 0 waste violations |

- **Heel-aware charging on the dual line.** It removes the C3 share failure:
  0.592 for R2, against 0.657 metered in C3.
- **The offline reference is just as slow.** It needed 5,099 s of wall time
  for 3,037 simulated seconds, so DUAL-CIP-STIFF lies in the plant numerics,
  not in the native I/O path.

## Scope

- One line; synthetic R1/R2; water/thermal CIP.
- Not covered: the dual line under CIP, more than two batches per line (limited
  by the receiver), concentration, filling, external PLC/ROS2, and G0–G7
  admission.
- Open issues: BOOL-INIT (now seen on two different channels), STAG-OPEN, and
  the missing ambient heat loss of the process vessels.

# Re-qualification of the earlier line gates on the adopted SLM-2b plant — 4 November 2026

The PI asked to re-qualify the earlier single-line and dual-line gates on SLM-2b
(reply "Re-qualify on SLM-2b"). SLM-2b (`CPSWetThermalSLM.FillingLineInputSLT`)
was adopted for the single filling line only. Its F1 v5 and F2 v3 gates pass, but
every earlier gate was run on a different model identity. Evidence is in
`outputs/native_requalify_slm2b_20261104/`. Preregistration RKA
`jrn_01M6M1KA7YCWCBRZVFYX0YXF5T`; finding `jrn_01M6M2XT0T2R078B4XESY1AE0N`; RQ2 v2 preregistration
`jrn_01M6MX05WBK1940F5SHJQ3BEBH`, finding `jrn_01M6MXM7YH2ZFQ5T2DRMVZ75GY`. Portable copies of the
plans, launchers, audit readbacks and controller regressions are in
[`docs/evidence/requalify-slm2b-20261104/`](../evidence/requalify-slm2b-20261104/).

**Result: RQ1 passes; RQ2 fails one criterion.**
- **RQ1 (single line, R1 → CIP → R2 with filling)** passes the frozen F1
  reader. This re-qualifies the D2 programme, the thermal holds and the
  transfers on SLM-2b.
- **RQ2 (dual line, C3 stagger with filling)** passes everything except 2 of
  34 packages. The first R2 package on each of line 2's heads holds stock share
  0.568, against a lower bound of 0.57. Each dosing hose starts primed with
  35 g of water, and the whole slug goes into its first package.
- **RQ2 v2 (RQ2 plus a declared start-up purge, revised reader)** passes. All
  34 packages, the four first packages included, hold their receiver's share.
- The runs are much cheaper than on the earlier identities (see below).

## Results

### RQ1 v1: PASS

Run `rq1_run_v1`; audit readback `rq1_audit_v1/readback.json` (`ee318bf6…`).

| Step | Window | Result (physical truth) |
|---|---|---|
| R1 | 2.0–2,165.9 s | hold 181.0 s in band; release 35.97 °C; 18.28 kg delivered; batch share 0.329 against the plan's 0.333 |
| CIP | 2,165.9–2,977.1 s | rinse ≥ 45 °C for 60 s; reactor heel tracer fraction 0.0 at four decimals; 12.59 kg drained to waste |
| R2 | 2,977.1–5,206.0 s | hold 241.0 s in band; release 35.97 °C; 15.87 kg delivered; batch share 0.637 against the plan's 0.643 |
| Packages | 34 in total | R1: 18, share 0.285–0.295; R2: 16, share 0.583–0.594; 0.9994–1.0028 kg |

| Criterion | Result |
|---|---|
| Completion; native exit 0 | yes; run end 5,734.7 s |
| Transport and receipts | pass; 99 transactions; BOOL-INIT `receiverHigh` at t = 0 handled by the rule |
| Balances | 2.5e-8 kg / 9.6e-14 kg / 0.40 J / 0 utility water |
| Replay reference | 4.8e-7 kg, 3.9e-13 kg, 0.46 J, 0.0025 Pa, 1.3e-6 kg/s, 5.3e-6 K; applied commands identical |
| Protection, waste, filling logic | 0 / 0 / 0 violations |
| Unattributed head transfer | 9.5e-7 kg per head |

Report only:
- **Downstream hold before R2.** It lasted 0.1 s. R1's last package finished
  at 2,760.5 s, before CIP ended at 2,977.1 s, so the hold never bound.
- **R2's charge plan** read a 2.27 kg R1 heel at share 0.3 and planned 0.643.
- **Cost.** 429 s of wall time for 5,735 simulated seconds, plus a 138 s
  reference. D2 v1 needed 2,650 s for the same programme on its MSL-pipe
  identity.

### RQ2 v1: FAIL (2 packages)

Run `rq2_run_v1`; audit readback `rq2_audit_v1/readback.json` (`e9e173bd…`).

**Passed:**
- completion and exit 0 (run end 3,308.0 s);
- 63 receipts;
- balances 5.7e-8 kg / 1.5e-13 kg / 0.92 J / 0;
- replay reference within bounds (tracer 1.2e-12 kg, energy 0.61 J,
  0.0024 Pa, 1.7e-6 kg/s, 8.8e-7 K);
- 0 protection violations;
- both recipes:
  - line 1 R1: hold 181 s, release 35.99 °C, 18.26 kg, share 0.328 against 0.333;
  - line 2 R2: hold 241 s, release 35.98 °C, 16.28 kg, share 0.665 against 0.674.

**Packages.**
- 32 of 34 pass: line 1 has 18 R1 packages; line 2 has 16 R2 packages, of
  which 14 pass.
- `L2A000` and `L2B000` (2,927.3–2,965.3 s) each hold 1.003 kg at share 0.568,
  below the 0.57 bound.

**Cause, read from recorded state.**
- At their fill start the receiver held 17.8 kg at share 0.589.
- Each head's hose held 0.0351 kg of its initial water (share 0).
- 0.589 × (1 − 0.035) = 0.568, the measured package share.
- After the first package the hoses hold product at 0.589.

**Why the earlier gates did not show it.** The same slug dilutes every fresh
line's first package by about 3.5 %.
- For R1 that costs about 0.010 in share, inside the 0.03 tolerance:
  RQ1's first R1 packages were at 0.285 (F1 v5's were not re-read here).
- In RQ1, R2's hoses held R1 product, not water.
- RQ2 is the first run where a 0.6-share product goes first through a
  water-primed hose.
- This is a filling start-up property, not an SLM-2b or dual-line effect.

**Report only.**
- **Contention.** Line 1's water feed falls from 0.112 kg/s (30–60 s, alone)
  to 0.069 kg/s (70–100 s, while line 2 charges), −38 %. C3 measured −39 %.
- **Cost.** 346 s of wall time for 3,308 simulated seconds, plus a 146 s
  reference. C3 needed 1,061 s and 1,308 s.

The preregistered verdict stands: **FAIL**. Fixing it needs a declared change
and a fresh run. Options:
- a start-up purge of each water-primed hose, with an audit that accepts
  declared purge fills;
- product-primed hoses at plant start.

## RQ2 v2: declared start-up purge (preregistered after RQ2 v1)

The PI chose the start-up purge (reply "就选1"). RQ2 v1's verdict stands; RQ2 v2
is a fresh run with the change below, declared before any v2 data.

**Washout, measured on RQ2 v1's recorded rows** (both heads of both lines,
identical per line):

| Transferred through a water-primed hose | 0.035 kg | 0.1 kg | 0.15 kg | 0.2 kg |
|---|---|---|---|---|
| Line 2 outflow share (receiver at 0.589) | 0.354 | 0.576 | 0.588 | 0.589 |
| Line 1 outflow share (receiver at 0.294) | 0.180 | 0.288 | 0.294 | 0.294 |

**Declared changes.**
1. **Start-up purge** ([`fill_sequencer.py`](../../sim/materialflow/fill_sequencer.py),
   opt-in `--purge` in [`run_native_recipe.py`](../../setup/run_native_recipe.py)).
   - With the purge, each lane's first fill is a declared purge (`L{line}{lane}PURGE`)
     into the nozzle's purge cup. It closes at a filtered 0.25 kg (`PURGE_KG`,
     about 7 hose volumes), under the same receiver-mass start condition, stall
     rule and settle time as a package.
   - Purges are recorded in `result['purges']`, not as packages. Package numbering
     is unchanged, so `L2A000` is still each lane's first package.
   - Only the start-up purge is declared. A product changeover (R1 → R2 on one
     line) is not purged; RQ1 showed that carry-over inside the share tolerance.
   - The purge is virtual, like the packages. The F2 Isaac chain has no purge cup.
2. **Prospective audit revision**
   ([`audit_native_line_filling.py`](../../setup/audit_native_line_filling.py),
   SHA-256 `a75ace16…`, replacing `77366e51…` for runs from RQ2 v2 on).
   - A run whose plan declares the purge passes `packages_passed` only if every
     head has exactly one accepted purge, it finishes before that head's first
     package, and its true transfer is at least 0.25 − 0.02 kg.
   - Purge transfer is attributed to its head (the unattributed limit stays
     1e-4 kg) but is not a package. Packages are judged exactly as before.
   - A run without the purge is read exactly as before. On F1 v5, RQ1 v1 and
     RQ2 v1 the revised reader writes the same readback (the only difference is
     the spelling of the input paths; the input hashes are identical).

**Regressions before the run.**
- The purge-off controller stages the recorded transactions identically on F1
  v5 (46), RQ1 v1 (99) and RQ2 v1 (63).
- A synthetic closed loop (two heads draining a 20 kg receiver at 0.03 kg/s)
  purges 0.255 kg per head, starts both first packages 3 s after the purges, and
  leaves the package masses unchanged.

**Preregistered run.**
- The plant build `rq2_build_v1` is reused (same identity and sources).
- Programmes `R1@2` and `R2@60`, per-batch filling, `--purge`; horizon 5,400 s,
  tail 30 s, 7,200 s wall budget per step.
- Replay reference on `CPSWetThermalSLMDual.DualFillingLineInputSLT`.
- Verdict: the revised reader (`a75ace16…`); pass when `filling_gate_passed`.
- Report only: purge shares, the first packages' shares against RQ2 v1, wall
  cost, and line 1's feed reduction.

### RQ2 v2: PASS

Run `rq2_run_v2`; audit readback `rq2_audit_v2/readback.json` (`e3f52eab…`),
written by the revised reader `a75ace16…`.

| Criterion | Result |
|---|---|
| Completion; native exit 0 | yes; run end 3,324.5 s (all lines done at 3,294.5 s) |
| Transport and receipts | pass; 67 transactions; BOOL-INIT `line[2].temperatureHigh` at t = 0 handled by the rule |
| Balances | 5.2e-8 kg / 1.3e-13 kg / 0.84 J / 0 utility water |
| Replay reference | 4.4e-7 kg, 1.2e-12 kg, 0.54 J, 0.0024 Pa, 1.7e-6 kg/s, 8.8e-7 K; applied commands identical |
| Protection, waste, filling logic | 0 / 0 / 0 violations |
| Line 1 R1 | hold 181 s, release 35.99 °C, 18.26 kg, share 0.328 against 0.333 |
| Line 2 R2 | hold 241 s, release 35.98 °C, 16.28 kg, share 0.665 against 0.674 |
| Purges | 4 accepted, one per head, each before its head's first package: line 1 0.264 kg (2,787.7–2,799.1 s), line 2 0.261 kg (2,927.3–2,938.8 s) |
| Packages | 34 pass, 0.9989–1.0028 kg; line 1: 18 at share 0.2943; line 2: 16 at share 0.5891 |
| Unattributed head transfer | 5.6e-7 kg (line 1), 5.0e-7 kg (line 2) per head |

Report only:
- **Purge shares.** The purges carried share 0.255 (line 1) and 0.510
  (line 2), i.e. the hose water plus product.
- **First packages.** `L2A000`/`L2B000` hold 0.5891 (RQ2 v1: 0.5685);
  `L1A000`/`L1B000` hold 0.2943 (RQ2 v1: 0.2840). Every package now carries
  its receiver's share to four decimals.
- **Package count** is unchanged at 34. The 1.04 kg of purges came out of
  what RQ2 v1 left in the receivers as heel.
- **Contention.** Line 1's water feed falls from 0.112 to 0.069 kg/s while
  line 2 charges (−38 %, the same as RQ2 v1; C3: −39 %).
- **Cost.** 374 s of wall time for 3,325 simulated seconds, plus a 141 s
  reference. The plant build was reused from RQ2 v1.

## Earlier gates and what re-qualifies them

| Earlier gate | Model identity | Result then | Re-qualified by |
|---|---|---|---|
| A0 20 s input, A0 cold transfer | `CPSWetSmoothCheck.FeedLineInput` | pass | RQ1 (transfers, receipts, replay reference); the fixed schedules are not rerun |
| A1 closing and driven trips | same | fail (1 s window) | TR1 ([driven trips on SLM-2b](WET_NATIVE_TRIP_SLM2B_20261105_EN.md), 5 November) |
| A2 asymmetric dual, driven trips | `CPSWetSmoothCheckDual.FeedLineInput` | pass | RQ2 for shared-supply contention; TR2 for the driven trips |
| B1 jacketed thermal | `CPSWetThermal.HeatGateInput` | fail (BOOL-INIT) | RQ1 holds and release (BOOL-INIT rule applied since D3) |
| C2 R1 batch | `CPSWetThermal.ThermalLineInput` | pass | F1 v5 already; RQ1 |
| C3 dual R1/R2 staggered | `CPSWetThermal.DualThermalLineInput` | fail (share accounting) | RQ2 |
| D2 R1 → CIP → R2 | `CPSWetThermal.ProductionLineInput` | outcome pass, gate fail (t = 0 row) | RQ1 |
| D2 dual with CIP | `CPSWetThermal.DualProductionLineInput` | censored (DUAL-CIP-STIFF) | DC1 ([dual CIP on SLM-2b](WET_NATIVE_DUALCIP_SLM2B_20261105_EN.md), 5 November): passes; no stiff regime |

Every earlier verdict stands for its own identity and is not rewritten.

## Declared changes before any RQ data

1. **Per-batch filling** ([`run_native_recipe.py`](../../setup/run_native_recipe.py),
   [`recipe_plc.py`](../../sim/materialflow/recipe_plc.py)). Before this, the
   fillers started only after a line's whole programme was done. An R1 → CIP → R2
   programme would therefore have mixed both batches in the receiver.
   - A line's fillers now start once a batch has been released and the buffer
     discharge is closed, and never during a release.
   - A later batch is charged only after the previous one has been filled down
     to the receiver heel. Its downstream-heel plan (declared after F1 v1) then
     reads a settled buffer + receiver inventory.
   - For a single-batch programme both rules coincide with the old ones.
2. **Open-loop controller regression**
   ([`check_recipe_controller_replay.py`](../../setup/check_recipe_controller_replay.py)).
   A fake owner feeds a recorded run's rows to the current controller and
   records what it stages. No plant is simulated.
   - On F1 v5's rows the revised controller stages all 46 recorded
     transactions identically.
   - On D2 v1's rows the HEAD and revised controllers stage the same 64
     transactions (SHA-256 `4bc7a85c…` for both). Both differ from D2 v1's 76
     recorded transactions from 1,895 s on, because of the D3 discharge-stall
     revision declared after D2 v1.
3. **Dual SLM-2b identity**
   ([`CPSWetThermalSLMDual.mo`](../../models/materialflow/CPSWetThermalSLMDual.mo)).
   `DualFillingLineInputSLT` is `FillingLineInputSLT` with two lines.
   - The same `each` modifiers make both lines' suction, circulation and
     equalizer pipes steady with the C∞ transition friction.
   - The shared supply pipes are the single-line model's.
   - It lives in its own file, so the single-line SLM-2b builds keep their
     source hashes. Builder profile `filling-slt-dual-input`.
   - No separate slow-equivalence admission is run. The dual identity is
     qualified by RQ2 itself: its replay reference, balances and outcome.

## Preregistered runs

One native owner at a time; each step has its own 7,200 s wall budget.
Wall-budget exhaustion is censoring, not a pass.

**RQ1, single line.**
- Build `filling-slt-line-input`, horizon 7,200 s.
- Programme `R1,CIP,R2@2` with per-batch filling; run horizon 7,000 s, tail 30 s.
- Replay reference of its own consumed transactions on
  `CPSWetThermalSLM.FillingLineInputSLT`.

**RQ2, dual line.**
- Build `filling-slt-dual-input`, horizon 5,400 s.
- Programmes `R1@2` (line 1) and `R2@60` (line 2), the C3 stagger, with per-batch
  filling on both lines; run horizon 5,400 s, tail 30 s.
- Replay reference on `CPSWetThermalSLMDual.DualFillingLineInputSLT`.

**Verdict.** The frozen F1 reader
[`audit_native_line_filling.py`](../../setup/audit_native_line_filling.py)
(SHA-256 `77366e51…`) runs unchanged. A run passes when `filling_gate_passed` is
true. The reader checks:
- completion and exit 0;
- transport, with the BOOL-INIT rule;
- receipts;
- balances: process plus packaged mass 1e-5 kg, tracer 1e-10 kg, energy 5 J,
  utility water 1e-5 kg;
- the replay reference bounds;
- protection, waste and filling-head logic;
- every recipe and CIP step from physical truth: share against the logged plan
  ± 0.03, hold, release, ≥ 15 kg delivered, rinse ≥ 45 °C for 60 s, reactor
  heel ≤ 10 % of the previous fraction, ≥ 10 kg drained;
- no receiver-high or temperature-high after t = 0;
- at least 15 packages, each 1 ± 0.02 kg at its product's share ± 0.03;
- unattributed head transfer ≤ 1e-4 kg.

The reader takes the dual contract from `line_channels.py`, which now maps SLT
with two lines to the dual identity; the reader file itself is unchanged.

**Report only:**
- wall cost;
- the downstream hold time before R2;
- line 1's feed reduction while line 2 charges, against C3's 39 %;
- package counts per product.

## Scope

- Synthetic R1/R2, water/thermal CIP, gravity filling into virtual 1 kg
  packages.
- Not claimed: driven protection trips on SLM-2b, dual CIP, Isaac discrete
  handling in these runs, PLC/ROS2, or G0–G7.

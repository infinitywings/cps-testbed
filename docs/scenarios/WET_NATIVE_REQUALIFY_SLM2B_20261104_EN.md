# Re-qualification of the earlier line gates on the adopted SLM-2b plant — 4 November 2026

The PI asked to re-qualify the earlier single-line and dual-line gates on SLM-2b
(reply "Re-qualify on SLM-2b"). SLM-2b (`CPSWetThermalSLM.FillingLineInputSLT`)
was adopted for the single filling line only. Its F1 v5 and F2 v3 gates pass, but
every earlier gate was run on a different model identity. Evidence is in
`outputs/native_requalify_slm2b_20261104/`. Preregistration RKA
`jrn_01M6M1KA7YCWCBRZVFYX0YXF5T`.

## Earlier gates and what re-qualifies them

| Earlier gate | Model identity | Result then | Re-qualified by |
|---|---|---|---|
| A0 20 s input, A0 cold transfer | `CPSWetSmoothCheck.FeedLineInput` | pass | RQ1 (transfers, receipts, replay reference); the fixed schedules are not rerun |
| A1 closing and driven trips | same | fail (1 s window) | not covered: no driven trip on SLM-2b |
| A2 asymmetric dual, driven trips | `CPSWetSmoothCheckDual.FeedLineInput` | pass | RQ2 for shared-supply contention; driven trips not covered |
| B1 jacketed thermal | `CPSWetThermal.HeatGateInput` | fail (BOOL-INIT) | RQ1 holds and release (BOOL-INIT rule applied since D3) |
| C2 R1 batch | `CPSWetThermal.ThermalLineInput` | pass | F1 v5 already; RQ1 |
| C3 dual R1/R2 staggered | `CPSWetThermal.DualThermalLineInput` | fail (share accounting) | RQ2 |
| D2 R1 → CIP → R2 | `CPSWetThermal.ProductionLineInput` | outcome pass, gate fail (t = 0 row) | RQ1 |
| D2 dual with CIP | `CPSWetThermal.DualProductionLineInput` | censored (DUAL-CIP-STIFF) | not attempted; DUAL-CIP-STIFF stays open |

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

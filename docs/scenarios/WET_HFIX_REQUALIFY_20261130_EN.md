# Plan RQ-HFIX: wet requalification on the H-fix plant

Declared 30 November 2026, before any RQ-HFIX run. Gate 4 of
[plan H-fix](WET_HFIX_DECLARATION_20261130_EN.md); GitHub issue
[#3](https://github.com/infinitywings/plantarena/issues/3). Part of the current goal
(design freeze with the wet-line fixes, [ROADMAP](../../ROADMAP.md)).

## Why

Plan H-fix changed three protections of the adopted SLM-2b line (`CPSWetHFix`, both
lines in the dual identity):

- the mix → reactor low cut reads a **latched combined mix level** (trip below
  0.015 m, release above 0.040 m) instead of `mix2.level < 0.015`;
- `inletHigh` is **latched** (trip above 0.85 m in either mix tank, release when both
  are below 0.80 m) and **also cuts recirculation**;
- an **isolating recirculation valve** (τ 0.05 s) closes when recirculation is not
  effectively commanded.

HF0–HF2 showed the fixes work in isolation. Every wet gate that passed on SLM-2b must
now pass again on `SLT-HFIX`, so the fixes break nothing that already worked.

## What is rerun

Each gate repeats its **passing SLM-2b configuration**, changing only the plant
identity. The verdicts on SLM-2b stand; these runs qualify the H-fix plant.

| Gate | Passing SLM-2b run | Driver / programme | Reader and verdict field |
|---|---|---|---|
| TR1 | TR1 v1 | pilot `slt-close-trip`, single line, 130 s | `audit_native_trip_slt.py --bool-init-all-switches`, `trip_gate_passed` |
| TR2 | TR2 v1 | pilot `slt-dual-trip`, dual line, 150 s | same |
| H1a | H1a v2 | trip driver `high-a`, horizon 7,100 s | `audit_native_driven_trip.py`, `driven_trip_gate_passed` |
| H1b | H1b v2 | trip driver `high-b`, horizon 7,100 s | same |
| H2 | H2 v2 | trip driver `thermal`, horizon 6,000 s | same |
| RQ1 | RQ1 v1 | recipe `R1,CIP,R2@2`, per-batch filling, horizon 7,000 s | `audit_native_line_filling.py`, `filling_gate_passed` |
| RQ2 | RQ2 v2 | recipes `R1@2` / `R2@60`, filling with start-up purge, horizon 5,400 s | same |
| DC1 | DC1 v1 | recipes `R1,CIP,R2@2` / `R2,CIP,R1@60`, filling with purge, horizon 7,000 s | same |

Tails are 30 s, as before. Each run gets a replay reference of its own consumed
transactions, on `CPSWetHFix.FillingLineInputSLT` (single) or
`CPSWetHFix.DualFillingLineInputSLT` (dual).

**Gate 4 passes when all eight verdict fields are true.** Issues #1, #2 and #3 close
only then.

## Declared changes before any RQ-HFIX data

1. **Plant identity in the runners.** `run_native_line_pilot.py` gains
   `--steady-local {SLT,SLT-HFIX}` for the `slt-*` schedules (default `SLT`, the old
   behaviour); `run_native_recipe.py` and `run_native_plc_recipe.py` accept
   `SLT-HFIX`. The trip driver already had it (plan H-fix v2). The identity maps to the
   `CPSWetHFix` models in `line_channels.py`; the native I/O owner refuses a build whose
   model differs.
2. **Builds.** One single-line build (`filling-slt-hfix-line-input`) and one dual build
   (`filling-slt-hfix-dual-input`), both with a 7,200 s horizon. The SLM-2b runs used
   per-gate builds with 5,400–7,200 s horizons; the build horizon is only the stop-time
   bound of native stepping, every run declares its own.
3. **Reader revision RQ-HFIX.** All three readers check the protection logic row by
   row through the shared `transfer_checks`, which encodes the old rules. They would
   flag the H-fix plant's correct behaviour as violations (for example, `inletHigh`
   still true at 0.83 m). The revision:
   - **Selection.** The H-fix rules apply **only when the run's plan names
     `SLT-HFIX`**. Every other run is read exactly as before (regression below).
   - **Latches.** `hfix_latches` reconstructs both latches from the recorded levels,
     with the model's semantics: edge-triggered `when … elsewhen`, start false, and a
     condition already true at t = 0 does not fire.
   - **Row-wise rules (`transfer_checks`).** `inletHigh` must equal its reconstructed
     latch; recirculation is blocked by `recirculationLow` or `inletHigh`; mix → reactor
     is blocked by `reactorHigh` or the combined mix-low latch. The other four rules are
     unchanged.
   - **Driven-trip reader.** A recirculation cut may be caused by `inletHigh` (kind
     high, vessel mix), as well as by `recirculationLow`. A `mixLow` cause is the
     reconstructed latch. The recirculation valve now isolates, so its commanded stops
     are judged as commanded closures (|flow| ≤ 1e-4 kg/s from 2 s after the stop),
     not reported only. The readback gains a `protection_rules` field for H-fix runs
     only.
   - **Unit tests** (`tests/test_reader_hfix_rules.py`, 7 tests): the latch semantics,
     the combined rather than mix2-only cut, no firing at t = 0, the hysteresis band, the
     H-fix rules passing on H-fix rows that the old rules flag, and a reopening inside
     the band being flagged.
4. **TR reader flag.** TR1/TR2 are read with `--bool-init-all-switches`, the opt-in
   BOOL-INIT rule declared in plan H-fix v4. It was regression-checked on TR1 v1's own
   rows (identical readback), and the latches add equations that move the t = 0 Boolean
   artifacts, as HF0 showed.

## Reader regression (before any RQ-HFIX run)

On all eight stored SLM-2b gate runs (TR1 v1, TR2 v1, RQ1 v1, RQ2 v2, DC1 v1, H1a v2,
H1b v2, H2 v2), the revised readers and the HEAD readers (`3367daa`, extracted with
`git archive`) were run on the same inputs. **All eight readbacks are identical in
every field** (`setup/compare_readbacks.py`, 0 differences), and every verdict field is
still true ([script](../evidence/rq-hfix-20261130/regress_readers_v1.sh),
[log](../evidence/rq-hfix-20261130/regress_readers_v1.log),
[comparisons](../evidence/rq-hfix-20261130/regression/)). Reader hashes:
`audit_native_line_readback.py` `55e5d9e5…`, `audit_native_line_filling.py`
`fa37dd8b…`, `audit_native_trip_slt.py` `453e1e22…`, `audit_native_driven_trip.py`
`08c11cb5…` ([all sources](../evidence/rq-hfix-20261130/source_sha256.txt)).

## Runs

All from [`launch_rq_hfix_v1.sh`](../evidence/rq-hfix-20261130/launch_rq_hfix_v1.sh):
both builds, then TR1, TR2, H1a, H1b, H2, RQ1, RQ2 and DC1 in that order, one native
owner at a time, each step within a 7,200 s wall budget. Wall-budget exhaustion is
censoring, not a pass. A failure is kept beside a declared revision and a fresh rerun,
as in every earlier plan.

**Report only:** wall cost per run; against the SLM-2b run of the same gate, the number
of `inletHigh` and mix-low cuts, recirculation flow while stopped, package counts and
shares.

## Scope

The eight wet gates on the H-fix plant. Not claimed: PLC gates (P1/P2, CL1/CL2) on the
H-fix plant, the concentration requirement (issue #5), STAG-OPEN (#4), Isaac or ROS2
handling, or any whole-testbed gate G0–G7.

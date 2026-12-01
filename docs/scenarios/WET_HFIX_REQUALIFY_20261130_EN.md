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

## v1 results (1 December 2026, UTC)

Builds: `single_build_v1` and `dual_build_v1` (both exit 0).

### TR1 v1: PASS

`trip_gate_passed` true: transport, receipts, balances, replay reference, protection
(0 violations under the H-fix rules), movement, commanded closures and driven trips.
Recirculation flow from 2 s after its commanded stop: 9.3e-9 kg/s (TR1 on SLM-2b: the
non-isolating pump).

### TR2 v1: PASS

`trip_gate_passed` true on the dual H-fix plant, every component check true. Stopped
recirculation: 9.3e-9 and 9.0e-9 kg/s on lines 1 and 2.

### H1a v1: FAIL (4 inlet-high cuts read as chatter)

`driven_trip_gate_passed` false; every other component passes (transport, receipts,
balances, reference, protection with 0 violations, 29 commanded closures, all five
required driven switches). 37 cut instances; the failures are 4 `inletHigh` cuts, each
counted three times (water inlet, stock inlet, recirculation), at 104.3, 639.4, 1,714.9
and 3,499.1 s.

What the rows show (cut at 104.3 s):
- Recirculation pumps mix1 → mix2, so **mix2** reaches 0.85 m first (mix1 at 0.68 m).
  The latch cuts both feeds and recirculation.
- With recirculation stopped, mix2 drains back to mix1 through the equalizer. At
  118.0 s mix2 is 0.7999 m and mix1 0.733 m, both below 0.80 m, so the latch releases
  at its declared release level after a 13.7 s hold. The driver still commands feed,
  so mix2 refills to 0.85 m in 8 s and the latch cuts again (126 s). The driver ends the
  stage on its stall rule at 130.3 s and withdraws the command.
- Each cut stops its flows (≤ 7.8e-6 kg/s from 2 s after the cut) and the overfill
  stays within 0.001 m. No cut is shorter than 13 s.

**Diagnosis: reader.** The driven-trip reader's chatter rule predates hysteresis. It
accepts only three endings while the command is still applied: withdrawn, run end, or a
release action (an outlet of the vessel opened). A latched switch that releases itself
at its declared release level after a long hold is the designed H-fix behaviour, the
same case HF2's reader judges with its 2 s no-chatter hold. The plant is not changed.

## Declared revision v2 (after H1a v1; before any v2 run)

**Reader revision RQ-HFIX v2** (`audit_native_driven_trip.py`, H-fix plans only):
- A cut caused by `inletHigh` that ends while its command is still applied ends as
  `hysteresis_release` when, on its first open row, `inletHigh` is off and both mix
  levels are below 0.80 m (the latch's release condition), and the cut held at least
  2 s (the closure settling time, as HF2's no-chatter rule).
- A cut caused by the combined `mixLow` latch ends the same way when the combined
  level is above 0.040 m on its first open row and the hold was at least 2 s.
- Anything else still ends as chatter. Flow, overfill, driven-switch and every other
  criterion are unchanged; non-H-fix plans are read exactly as before (the regression
  of the v1 revision is repeated with the v2 reader).

**Reruns.** H1a v2 is rerun fresh with the v2 reader. H1b and H2 v1 still run in the v1
batch; if either fails on the same rule alone, it is rerun fresh as v2 as well. The v1
verdicts stand.

### H1b v1: FAIL (same rule); H2 v1: PASS

- **H1b v1** fails only on the same chatter rule: 4 `inletHigh` cuts (104.3, 639.4,
  2,296.6 and 3,850.4 s), each released after about 14 s. Every other component passes
  (0 protection violations, 38 commanded closures, every required driven switch). It
  is rerun fresh as v2.
- **H2 v1 PASS:** `driven_trip_gate_passed` true; the temperature-high cut of reactor →
  buffer holds and stops its flow, 5 commanded closures, 0 protection violations.

### Reader v2 regression (after H2 v1, before any v2 run)

- Reader v2 hash `0a3d316d…`. On the stored SLM-2b H1a v2, H1b v2 and H2 v2 runs, its
  readbacks are identical to HEAD `3367daa`'s in every field
  ([script](../evidence/rq-hfix-20261130/regress_readers_v2.sh),
  [log](../evidence/rq-hfix-20261130/regress_readers_v2.log),
  [comparisons](../evidence/rq-hfix-20261130/regression_v2/)).
- Five more unit tests (12 in `tests/test_reader_hfix_rules.py`): release below 0.80 m
  after the hold, opening above 0.80 m, a hold shorter than 2 s, the mix-low release at
  0.040 m combined, and no self-release for other switches.
- Report only, not a verdict: on the H-fix H1a v1 and H1b v1 rows, reader v2 reads every
  failed cut as `hysteresis_release`.

### v2 runs and the concurrent-run protocol (declared before the v2 runs)

The v2 reruns are the first runs of the native job pool (branch
`codex/parallel-native-runs`, merged after the v1 batch ends):
- **Pool.** `setup/run_native_pool.py` runs native steps on distinct local OPC UA
  ports (4851–4854; the runners gained `--port`, default 4841, recorded in the plan only
  when not default). Replay, reference and reader steps need no port and overlap with
  other jobs' native runs. Unit tests: `tests/test_native_pool.py` (7).
- **Jobs** ([`pool_v2_jobs.json`](../evidence/rq-hfix-20261130/pool_v2_jobs.json)),
  all four at once:
  - H1a v2 and H1b v2: the v1 commands on the same build, fresh outputs, reader v2;
  - two **determinism checks**: TR1 and TR2 rerun under the same concurrency.
- **Determinism criterion.** Each check's `line_res.csv` and `owner/native_res.csv` must
  be byte-identical (`cmp`) to the sequential TR1 v1 and TR2 v1 files.
- **If a determinism check fails,** the concurrent H1a v2 and H1b v2 verdicts are void,
  both are rerun one at a time, and the pool is not adopted.
- Wall times from concurrent runs are reported as concurrent and are not compared with
  the sequential ones.

### v1 batch, remaining gates: RQ1, RQ2 and DC1 PASS

| Gate | Verdict | Packages | Notes |
|---|---|---|---|
| RQ1 v1 | `filling_gate_passed` true | 34 | R1 → CIP → R2, single line; every component true |
| RQ2 v1 | true | 34 | dual R1/R2 with purge; purges pass |
| DC1 v1 | true | 68 | dual R1→CIP→R2 / R2→CIP→R1 with purge |

Every component check of all three is true, including the protection logic under the
H-fix rules (0 violations). The v1 batch ran from 00:40 to 01:54 UTC.

## v2 results (1 December 2026): H1a and H1b PASS; concurrency deterministic

The four pool jobs ran at once (peak 4 native owners, ports 4851–4854), 01:54–02:05 UTC
([summary](../evidence/rq-hfix-20261130/pool_v2_summary.json)).

- **Determinism: PASS.** Under four-way concurrency, TR1's and TR2's `line_res.csv` and
  `owner/native_res.csv` are byte-identical to the sequential TR1 v1 and TR2 v1 files
  (`cmp` exit 0, all four). The concurrent H1a v2 and H1b v2 verdicts therefore stand.
- **H1a v2 PASS** ([readback](../evidence/rq-hfix-20261130/h1a_audit_v2_readback.json)):
  `driven_trip_gate_passed` true; 37 cut instances, every one passes. The four
  `inletHigh` cuts that ended while feed was commanded end as `hysteresis_release`;
  the rest are withdrawn. 29 commanded closures, 0 protection violations.
- **H1b v2 PASS** ([readback](../evidence/rq-hfix-20261130/h1b_audit_v2_readback.json)):
  same picture, 44 cut instances, 38 commanded closures, 0 protection violations.

**Report only: wall time.**
- The same four runs with their post steps took 26.8 min sequentially (TR1/TR2 v1,
  H1a/H1b v1) and 10.3 min in the pool, about 2.6× faster.
- Each concurrent native run was 4–17 % slower than alone (TR1 81 s against 69 s,
  TR2 185 s against 169 s, H1a 346 s against 333 s, H1b 447 s against 424 s).

## Verdict: gate 4 PASS

All eight gates pass on `SLT-HFIX`: TR1, TR2, H2, RQ1, RQ2 and DC1 at v1, H1a and H1b at
v2. With HF0–HF2, plan H-fix is complete. Issues #1, #2 and #3 close.

Kept failures: H1a v1 and H1b v1, both on the reader's chatter rule alone (the inlet-high
latch releasing itself at 0.80 m after about 14 s holds); the plant was not changed.

The native job pool is adopted for later plans. Every plan that uses it declares its
concurrency, and wall times measured under concurrency are reported as such.

## Scope

The eight wet gates on the H-fix plant. Not claimed: PLC gates (P1/P2, CL1/CL2) on the
H-fix plant, the concentration requirement (issue #5), STAG-OPEN (#4), Isaac or ROS2
handling, or any whole-testbed gate G0–G7.

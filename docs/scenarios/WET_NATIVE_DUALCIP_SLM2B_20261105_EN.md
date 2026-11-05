# Dual-line production with CIP on the adopted SLM-2b plant — 5 November 2026

The PI chose dual CIP as the next SLM-2b item (reply "1"). On the earlier
identity `CPSWetThermal.DualProductionLineInput`, the dual programme D3 was
censored by the wall budget. A persistent stiff regime (about 45 wall-s per
simulated second) set in at about 2,900 s; this is open issue DUAL-CIP-STIFF
([D2/D3 report](WET_NATIVE_PRODUCTION_D2_20261103_EN.md)). Evidence is in
`outputs/native_dualcip_slm2b_20261105/`. Preregistration RKA `jrn_01M6N6DXKWVR5B55DEC3W4P6DW`.

## Diagnosis before the run (report only, not a gate)

**Hypothesis.** The D3 slow regime began just after line 2's hot jacket
opened (2,877.7 s) while line 1's closed hot valve was still decaying.
- Line 1's valve had closed at 2,832 s. Its first-order actuator never
  reaches exactly zero, so its branch flow decayed through 1e-47 … 1e-160 kg/s.
- On the single line, a second hot branch is never open while one is
  decaying.
- SLM-2b changed the line pipes and supply headers, not the utility circuits,
  so this mechanism would survive on SLM-2b.

**Fixture.** Diagnostic schedules `slt-dual-hotdx-a/b/c` in
[`line_channels.py`](../../sim/materialflow/line_channels.py), run on the dual
SLM-2b build `rq2_build_v1` for 400 s each. Utility pumps run from 1 s and the
heater from 10 to 300 s; the supply side is idle.
- A: line 1's hot jacket open 10–100 s; line 2's opens at 150 s.
- B: as A, but line 2 never opens.
- C: line 1 never opens; line 2 opens at 150 s.

| Variant | Wall for 400 s | Steady windows (wall-s per 25 s) | Line 1 hot branch after its close |
|---|---:|---:|---|
| A | 174 s | 2.4–3.6 | 9.7e-41 → 4.2e-194 kg/s, then 0 |
| B | 139 s | 2.0–3.0 | 9.7e-41 → 3.6e-183 kg/s |
| C | 116 s | 1.7–3.7 | (never opened) |

**Reading.** The hypothesis is rejected on SLM-2b.
- A reproduces D3's utility pattern (a decaying closed branch while another
  branch carries 0.336 kg/s) and shows no slow regime. Its steady windows cost
  about 0.1 wall-s per simulated second.
- The remaining wall cost sits at command events (13–29 s per event window),
  in all three variants alike.
- RQ2 (dual SLM-2b, both hot jackets cycling) also ran at about 0.1 wall-s
  per simulated second.
- So DUAL-CIP-STIFF may have been a property of the earlier identity's
  dynamic-momentum line pipes, which SLM-2b replaced. The run below tests this
  directly; the fixture does not establish it.

## Plan (preregistered before any run)

**DC1, dual-line production with CIP and filling on SLM-2b.**
- Plant `CPSWetThermalSLMDual.DualFillingLineInputSLT`: a fresh build with a
  7,200 s horizon (the builder cap). It has the same identity and sources as
  `rq2_build_v1`, whose 5,400 s horizon is too short.
- Programmes: D3's, i.e. line 1 `R1,CIP,R2@2` and line 2 `R2,CIP,R1@60`.
- Per-batch filling and the declared start-up purge, as in RQ2 v2. A product
  changeover (line 1 R1 → R2, line 2 R2 → R1) is not purged.
- Run horizon 7,000 s, tail 30 s.
- Replay reference of its consumed transactions on the same plant.
- One native owner at a time; each step has a 7,200 s wall budget, and
  exhaustion is censoring, not a pass.

**Verdict.** The filling reader
[`audit_native_line_filling.py`](../../setup/audit_native_line_filling.py)
(SHA-256 `a75ace16…`, unchanged since RQ2 v2) runs unchanged. The run passes
when `filling_gate_passed` is true. That requires:
- completion and exit 0; transport with the BOOL-INIT rule; receipts;
- balances 1e-5 kg / 1e-10 kg / 5 J / 1e-5 kg;
- the replay reference within its bounds;
- protection, waste and dosing-head logic;
- every recipe step and both CIP steps from physical truth on both lines;
- no receiver-high or temperature-high after t = 0;
- at least 15 packages, each 1 ± 0.02 kg at its product's share ± 0.03;
- one accepted start-up purge per head before its first package;
- unattributed head transfer ≤ 1e-4 kg.

**Report only:**
- the wall profile against D3 (DUAL-CIP-STIFF);
- the changeover carry-over in each line's first package of its second product;
- package counts per line and product;
- contention while both lines charge.

**Declared code since TR2.** The diagnostic schedules only. The pilot's line
count check now accepts any `slt-dual-` schedule, and `slt-close-trip` and
`slt-dual-trip` are unchanged (13 and 21 epochs). No plant, controller or
reader change.

## Scope

- Synthetic R1/R2, water/thermal CIP, gravity filling into virtual 1 kg
  packages, on both lines sharing the supplies and utilities.
- Not claimed: high-level or thermal trips, the Isaac discrete chain,
  PLC/ROS2, or G0–G7.

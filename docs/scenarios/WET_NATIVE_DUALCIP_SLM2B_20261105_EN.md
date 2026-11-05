# Dual-line production with CIP on the adopted SLM-2b plant — 5 November 2026

The PI chose dual CIP as the next SLM-2b item (reply "1"). On the earlier
identity `CPSWetThermal.DualProductionLineInput`, the dual programme D3 was
censored by the wall budget. A persistent stiff regime (about 45 wall-s per
simulated second) set in at about 2,900 s; this is open issue DUAL-CIP-STIFF
([D2/D3 report](WET_NATIVE_PRODUCTION_D2_20261103_EN.md)). Evidence is in
`outputs/native_dualcip_slm2b_20261105/`. Preregistration RKA `jrn_01M6N6DXKWVR5B55DEC3W4P6DW`; finding `jrn_01M6N7PFXPXZZH0SX0CNJ3EF7D`. Portable copies
are in [`docs/evidence/dualcip-slm2b-20261105/`](../evidence/dualcip-slm2b-20261105/).

**Result: DC1 passes every preregistered criterion.** Both lines run
R → CIP → R with filling on shared supplies and utilities: 68 packages, all
four purges and every recipe and CIP step pass. The run took 723 s of wall
time for 6,693 simulated seconds, with no stiff regime. **DUAL-CIP-STIFF does
not occur on SLM-2b**; it stays recorded for the earlier identity.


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

## Results: DC1 v1 PASS

Run `dc1_run_v1`; audit readback `dc1_audit_v1/readback.json` (`79bf4e3c…`),
written by the unchanged filling reader `a75ace16…`.

| Criterion | Result |
|---|---|
| Completion; native exit 0 | yes; all lines done at 6,663.2 s, run end 6,693.2 s |
| Transport and receipts | pass; 162 transactions; BOOL-INIT `line[2].temperatureHigh` at t = 0 handled by the rule |
| Balances | 6.1e-8 kg / 1.9e-13 kg / 0.97 J / 0 utility water |
| Replay reference | 7.6e-7 kg, 2.3e-12 kg, 0.52 J, 0.043 Pa, 3.1e-6 kg/s, 1.1e-5 K; applied commands identical |
| Protection, waste, dosing-head logic | 0 / 0 / 0 violations |
| Purges | 4 accepted, one per head before its first package: line 1 0.264 kg, line 2 0.261 kg |
| Packages | 68 pass, 0.9989–1.0028 kg |
| Unattributed head transfer | 1.0e-6 kg per head |

| Line | Step | Window | Result (physical truth) |
|---|---|---|---|
| 1 | R1 | 2.0–2,584.8 s | hold 181 s; release 35.99 °C; 18.26 kg; share 0.328 against plan 0.333 |
| 1 | CIP | 2,584.8–3,409.4 s | rinse ≥ 45 °C for 60 s; reactor heel fraction 1.4e-8; 12.58 kg to waste |
| 1 | R2 | 3,409.4–5,971.4 s | hold 241 s; release 35.99 °C; 15.87 kg; share 0.627 against plan 0.633 |
| 2 | R2 | 60.0–2,775.5 s | hold 241 s; release 35.98 °C; 16.28 kg; share 0.665 against plan 0.674 |
| 2 | CIP | 2,775.5–3,604.8 s | rinse ≥ 45 °C for 60 s; reactor heel fraction 3.1e-8; 12.53 kg to waste |
| 2 | R1 | 3,604.8–6,088.1 s | hold 181 s; release 35.99 °C; 17.86 kg; share 0.270 against plan 0.270 |

| Line | Product | Packages | Share range | First package |
|---|---|---:|---|---|
| 1 | R1 | 18 | 0.2943 | `L1A000`/`L1B000` 0.2943 |
| 1 | R2 | 16 | 0.5835–0.5940 | `L1A009`/`L1B009` 0.5835 |
| 2 | R2 | 16 | 0.5891 | `L2A000`/`L2B000` 0.5891 |
| 2 | R1 | 18 | 0.3017–0.3117 | `L2A008`/`L2B008` 0.3117 |

### Report only

- **DUAL-CIP-STIFF.** The run passed D3's onset window without slowing.
  - 2,800–2,900 s cost 15.7 wall-s; 2,900–3,000 s cost 15.2 wall-s. In D3,
    2,900–3,000 s alone took 3,284 s.
  - The costliest 100 s window was 3,000–3,100 s, at 18.2 wall-s, while both
    CIPs were running.
  - Per 500 s, the wall cost ranged from 19 to 77 s.
  - The offline reference took 274 s for 6,694 s; D3's took 5,099 s for 3,037 s.
  - So the slow regime belonged to the earlier identity's line hydraulics.
    The utility-branch fixture above had already excluded the closed hot valve.
- **Changeover carry-over.** Each hose still holds 35 g of the previous product
  when the second product starts (declared: no changeover purge).
  - Line 1's first R2 packages: 0.5835, against 0.594 in the receiver.
    Expected 0.594 × 0.965 + 0.294 × 0.035 = 0.5835.
  - Line 2's first R1 packages: 0.3117, against 0.3017 in the receiver.
    Expected 0.3017 × 0.965 + 0.589 × 0.035 = 0.3118.
  - Both are within the ± 0.03 share tolerance.
- **Heel-aware charging.** Line 2's R1 charge plan read the R2 heel and
  planned 0.270; the delivered batch held 0.270. The packages then carried
  0.302–0.312, within tolerance of the 0.3 target.
- **Contention.** Line 1's water feed falls from 0.112 to 0.069 kg/s while
  line 2 charges, −38 %, as in RQ2.
- **Cost.**
  - 723 s of wall time for the run (613 s of native stepping) plus a 274 s
    reference.
  - The plant build took 58 s.
  - The run directory holds 3.8 GB of rows; it stays in `outputs/`.

## Scope

- Synthetic R1/R2, water/thermal CIP, gravity filling into virtual 1 kg
  packages, on both lines sharing the supplies and utilities.
- Not claimed: high-level or thermal trips, the Isaac discrete chain,
  PLC/ROS2, or G0–G7.

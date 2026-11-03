# Steady-state local momentum revisions SLM-1 / SLM-1b, F1 v3 and F1 v4 — 3 November 2026

The [FILL-STIFF probe](WET_NATIVE_FILLING_F1_20261103_EN.md#fill-stiff-replay-probe)
traced the censored F1 v2 run to a near-undamped 6.37 kHz acoustic pair in the
line suction pipe. The pair is re-excited by every valve transaction. The PI
chose the declared physics revision that the
[stiffness note](WET_NATIVE_STIFFNESS_20261102_EN.md) had kept as an option
(reply "Yes, revise physics"). Evidence is in `outputs/wet_native_slm1_20261103/`.

## Revisions

Both are new model identities in
[`CPSWetThermal.mo`](../../models/materialflow/CPSWetThermal.mo). They are
additive: every earlier model and its evidence are unchanged. Each sets
Modelica.Fluid `momentumDynamics=SteadyState` in selected short, unvalved local
pipes. Mass, trace and energy storage and the medium compliance are kept; only
the pipe inertance is removed. Valved metered pipes, dosing heads, instruments,
protection and the I/O contract are unchanged.

| Identity | Steady-state pipes | States |
|---|---|---:|
| `FillingLineInput` (original) | none | 282 |
| `FillingLineInputSL` (SLM-1) | water/stock suction and headers; line suction, circulation and equalizer | 266 |
| `FillingLineInputSL2` (SLM-1b) | water/stock suction and headers; line suction | 271 |

The compiler warnings of both builds are identical to the original's. In the
code the revision is selected with `steady_local` (`True`/`'SL'` or `'SL2'`) in
`thermal_line_spec`, `--steady-local [SL|SL2]` in the runner and probe, and
`steady_local` in the F2 `native_line` plan section.

## Admission method

Preregistration RKA `jrn_01M6GW8QT5F0RGHZBY6A0C4TP9` (SLM-1) and
`jrn_01M6GWMEMD0R0F5EAD44EDJ8BZ` (SLM-1b).
[`setup/probe_native_filling_stiffness.py`](../../setup/probe_native_filling_stiffness.py)
`--steady-local` replays F1 v2's 40 recorded native transactions on the revised
build. It runs no controller and keeps every published row.
[`setup/compare_steady_local.py`](../../setup/compare_steady_local.py) then
applies two criteria:

- **S1 cost.** The horizon of 2,620 s is reached. The mean tick wall over
  2,410–2,450 s is at most 3× that over 2,380–2,400 s. The mean over
  2,405–2,620 s is at most 0.05 s.
- **S2 slow equivalence** against F1 v2, tick by tick on identical commands:
  - raw and vessel masses within 0.01 kg;
  - integrated transfers within 0.005 kg;
  - temperatures within 0.05 K;
  - recipe share within 0.003.
  - Pressures are reported only.

## SLM-1: not admitted

RKA finding `jrn_01M6GWME1XA0M3EZ0Z3ERCNJR8`; readback `admission_v1/readback.json`.

- **S1 passes.** The probe reached 2,620 s in 205 wall-s; the FILL-STIFF probe
  had needed 1,959 s to reach only 2,452 s. Mean tick wall: 0.0066 s quiet,
  0.0101 s slow (ratio 1.5), 0.0096 s for 2,405–2,620 s.
- **S2 fails on one channel.** `line[1].mix2.mass` differs by up to 0.0172 kg
  at 358 s, with mix1 at −0.014 kg on the same tick; their sum there is
  0.0032 kg. (Correction, 3 November: an earlier version said the sum stays
  within 0.0032 kg throughout. Over all ticks its worst value is 0.0037 kg, at
  175.5 s. See [SLM-STALL](WET_NATIVE_SLMSTALL_20261103_EN.md#correction).) The excursion exceeds 0.01 kg on 0.44 % of ticks, all between 3.5
  and 362 s, mostly in the ~20 s after the transfer starts (pump off). Every
  other S2 channel passes.
- **Cause.** The equalizer and the recirculation path, together with the two
  free surfaces, form a slow U-tube level mode. Its inertance is physical, and
  SLM-1 removed it. S2 caught this as intended.

## SLM-1b: admitted

RKA finding `jrn_01M6GX8MKQ8JQBDRS1C2GJP1FH`; readback `admission_sl2_v1/readback.json`.

- **S1 passes.** 614 wall-s to 2,620 s. Mean tick wall: 0.0155 s quiet,
  0.0234 s slow (ratio 1.5), 0.0266 s for 2,405–2,620 s.
- **S2 passes.** Worst vessel mass 0.0030 kg (mix1, 339.5 s); transfers
  0.0025 kg; temperatures 5.4e-4 K; share 1.4e-4.
- **Report only:** the Jacobian captures (`stiff_analysis_sl2_v1`) contain no
  kHz pair. The one lightly damped pair left is mix1 level with equalizer
  momentum, about 5 Hz with ζ ≈ 0.003. Steps are 0.02–0.34 s.

## F1 v3 on SLM-1b: gate FAIL (numerical conservation)

RKA finding `jrn_01M6GYNR5VS2DM44G4T7V5WZDE`. Readback
`filling_audit_v3/readback.json` (`55fe22a4…`), produced by the frozen audit on
the unchanged run. A first audit call passed the reference CSV instead of its
directory and stopped before reading any data. Its folder is kept as
`filling_audit_v3_invocation_error_wrong_reference_path`.

The run used the F1 v2 protocol unchanged. It completed 2,790.6 s in **703 wall-s**;
F1 v2 had been censored at 2,621.6 s after 7,200 s.

| Criterion | Result |
|---|---|
| Complete, transport, receipts | yes; 46 transactions; native exit 0 |
| R1 | hold 181.0 s; release 35.97 °C; 18.28 kg delivered; share 0.3285 vs planned 0.3330 — pass |
| Protection | 0 violations (BOOL-INIT t = 0 `receiverHigh`, commands 0) — pass |
| Packages | 18 of ≥ 15, all pass: 0.9998–1.0028 kg; share 0.2846, then 0.2949; unattributed 5.0e-7 kg — pass |
| **Balances** | **mass 2.1e-4 kg (bound 1e-5); energy 22.5 J (5); tracer 1.4e-10 kg (1e-10) — fail** |
| **Replay reference** | **mass 7.0e-4 kg (1e-5); tracer 4.8e-10 kg; energy 74 J; pressure/flow/temperature pass — fail** |

**Where the residual is (report only).**
- The whole mass residual sits in mix1 + mix2. No flow crosses the
  mixing-section boundary at those times.
- It is +1.2e-6 kg within the first second, then grows while the heel is
  quiescent (650–2,166 s).
- The supply, reactor, buffer, receiver and waste sections balance to about
  1e-8 kg.

The same section balance on the other runs on the same commands:

| Run | Mixing-section residual by 2,400 s |
|---|---:|
| F1 v2 (original model) | 1.9e-8 kg |
| SLM-1 probe | 4.4e-10 kg |
| SLM-1b probe | −5.3e-4 kg |
| F1 v3 (SLM-1b) | +1.3e-4 kg |

The signs differ, so the drift is numerical.

**Interpretation.** SLM-1b keeps the equalizer and circulation inertance while
the suction flow becomes algebraic. That leaves an almost undamped
tank–equalizer mode, which DASSL steps over. The mixing tanks use level states,
not extensive ones, so the under-resolved mode breaks mass conservation.
SLM-1, which removes that inertance too, conserves better than the original.

**Lesson.** The admission S2 had no conservation criterion. Any further
admission must include the section balances.

## PI decision: SLM-1 adopted

The PI was offered (a) adopting SLM-1 with its S2 deviation disclosed, or
(b) a further variant, and replied "Adopt SLM-1". RKA
`jrn_01M6HCNTY9PCYYH1WX6Q4N8TEN` records the decision and preregisters F1 v4.

**Disclosed deviation.** After the transfer starts, mix1/mix2 differ from the
original model by up to 0.017 kg for about 20 s; their sum is unchanged.

**Rebuild.** `filling_sl_build_v1` was compiled before SLM-1b was added to
`CPSWetThermal.mo`, so the F2 plant-source check would reject it.
`filling_sl_build_v2` is the same model compiled from today's source. Its
runtime differs only in the GUID, the generation time and the output paths
(68 bytes of the executable). The compiler warnings are identical apart from
paths.

## F1 v4 on SLM-1: gate PASS

RKA finding `jrn_01M6HD1W784B3V1QXKM60SKCDP`. Readback
`filling_audit_v4/readback.json` (`a104319b…`). The frozen reader (bytes
`77366e51…`, the same as F1 v3) ran on the unchanged run.

| Criterion | Result |
|---|---|
| Complete, transport, receipts | yes; 2,790.5 s in **213 wall-s**; 46 transactions; native exit 0 |
| R1 | hold 181.0 s; release 35.97 °C; 18.28 kg delivered; share 0.3285 vs planned 0.3330 — pass |
| Protection | 0 violations (BOOL-INIT t = 0 `receiverHigh`, commands 0) — pass |
| Packages | 18 of ≥ 15, all pass: 0.9998–1.0028 kg; unattributed 5.0e-7 kg — pass |
| Balances | mass 3.6e-9 kg; tracer 1.1e-13 kg; energy 0.039 J — pass |
| Replay reference | mass 4.8e-7 kg; tracer 3.8e-13 kg; energy 0.20 J; pressure 0.018 Pa; flow 6.5e-7 kg/s; temperature 2.3e-6 K — pass |

**Mixing-section balance (report only).** The same calculation that gives
+1.3e-4 kg at 2,400 s for F1 v3 gives a worst-case residual of 1.0e-7 kg
for F1 v4.

## Audit file repair

The F1 filler commit `f5e413b` replaced `setup/audit_native_filling.py`, the
Isaac-side filling reconstruction that `audit_native_packaging.py` and
`audit_robot_cycle.py` import, with the headless F1 audit. The cycle audit
could therefore not run. No earlier readback was affected.

The repair (RKA `jrn_01M6HCYWQTVMF75A6NEHYR81RM`, commit `423a418`):
- The original is restored byte-exactly (`df5a7bc9…`, the auditor hash in the
  qualified 27 October cycle readback).
- The F1 audit is kept, byte-identical, as
  [`setup/audit_native_line_filling.py`](../../setup/audit_native_line_filling.py).

## Status

- F2 is preregistered (RKA `jrn_01M6HD1WRXTYX1GNJZVW0XY0X1`) with plan
  `configs/design/robot_packaging_native_line_v2.json`. The plan uses the
  `filling_sl_build_v2` build and `steady_local` `SL`.
- Both robot preflight gates match today's sources.

## Scope

- Single filling line, R1, headless virtual 1 kg packages.
- Earlier single- and dual-line gates remain valid for their original model
  identities and are not re-qualified on any SLM variant.
- DUAL-CIP-STIFF is not addressed.
- No whole-testbed (G0–G7) claim.

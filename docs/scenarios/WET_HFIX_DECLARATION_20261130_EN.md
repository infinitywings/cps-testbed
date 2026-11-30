# Plan H-fix: mix-low switch with hysteresis and an isolating recirculation valve

Declared 30 November 2026, before any H-fix code is run. Part of the current goal
(design freeze with the wet-line fixes, [ROADMAP](../../ROADMAP.md)); GitHub issues
[#1](https://github.com/infinitywings/plantarena/issues/1),
[#2](https://github.com/infinitywings/plantarena/issues/2) and
[#3](https://github.com/infinitywings/plantarena/issues/3).

## Why

Plan H ([report](WET_NATIVE_HIGH_TRIP_SLM2B_20261106_EN.md)) left two plant findings open:

1. **Mix-low chatter.** The mix → reactor low cut reads `mix2.level < 0.015 m` only
   (`CPSNativeLine.CommandedLine`). mix1 keeps refilling mix2 through the equalizer, so
   a drain to the switch opened and closed the cut nine times between 519.5 s and
   528.6 s, until both tanks settled at the switch level.
2. **Non-isolating recirculation.** The recirculation is a pump with a forward check,
   not an isolating valve. A stopped pump passed up to 0.018 kg/s mix1 → mix2 while
   mix → reactor drew mix2, and kept lifting mix2 after an inlet-high cut (peak
   0.896 m against the 0.85 m switch). H2 v1 failed its closure criterion on it.

## The revision (opt-in, two parameters)

Both changes are **parameters that default to the old plant**, so every earlier build
profile, trace and replay stays unchanged. A new build profile turns them on.

- **`mixLowHysteresis` (in `CPSNativeLine.CommandedLine`, default `false`).** When
  true, the mix → reactor low cut reads the **combined mix level**, the mean of
  `mix1.level` and `mix2.level` (the two tanks have the same 0.015 m² area, so this is
  the combined inventory). It **latches** when the combined level falls below
  0.015 m and **releases** only when it rises above 0.040 m. The release level is
  below the 1.8 kg working heel (combined level 0.06 m), so a normal recharge releases
  the latch. When false, the old `mix2.level < 0.015` rule applies.
- **`isolatingRecirculation` (in `CPSWetProduction.PreparationLineHardware`, default
  `false`).** When true, an isolating valve (`Modelica.Fluid.Valves.ValveIncompressible`,
  check function on, no reverse flow, nominal 0.08 kg/s at 500 Pa) sits between the
  circulation pipe outlet and mix2, driven by the same first-order actuator as the
  transfer valves. It opens on the effective recirculation command, which is already
  gated by `recirculationLow`. When false, the circulation pipe connects to mix2
  directly, as before.

The 500 Pa nominal drop is about 5 cm of head against the pump's 0.6 m shut-off head,
so recirculation flow while open changes only slightly; the requalification below
measures it.

## Gates (in order; each fresh, each with its reader)

1. **HF0 regression (no H-fix).** Build with both parameters false. A short existing
   gate (TR1, 20 s replay reference) must reproduce its stored readback within the
   reference bounds, and the flattened model must have the same equation count as the
   pre-revision build. This proves the defaults change nothing.
2. **HF1 driven drain to the mix-low switch** (both parameters true). The driver
   drains the mix pair through mix → reactor until the switch acts.
   - Pass if the cut acts once and holds (no reopening while the combined level stays
     below 0.040 m), and |flow| ≤ 1e-4 kg/s from 2 s after the cut until the driver
     withdraws the command.
3. **HF2 recirculation isolation** (both true). Recirculation runs, then stops while
   mix → reactor draws mix2, and again after a driven `inletHigh` cut.
   - Pass if every stopped-recirculation instance has |flow| ≤ 1e-4 kg/s from 2 s
     after the stop (the commanded-closure criterion of plans TR and H), and mix2 rises
     no more than 0.0009 m after an `inletHigh` cut (the largest admitted rise of the
     other cuts in H).
4. **Requalification** on the revised plant (both true), fresh outputs, existing
   readers unchanged: RQ1/RQ2, DC1, TR1/TR2, H1a/H1b/H2. Any reader change is declared
   in this report before its run.

Failures are kept beside a declared revision, as in every earlier plan.

## Revision before any run (30 November): HF0 equation count

The compile check (`setup/check_hfix_models.py`, `checkModel` only, no simulation)
showed that the flattened models with both parameters false are not equation-for-
equation identical to the pre-revision sources:

| Model | Pre-revision | H-fix parameters false | H-fix parameters true |
|---|---|---|---|
| `CPSWetThermalSLM.FillingLineInputSLT` (single) | 6,571 | 6,572 | 6,608 (`CPSWetHFix.FillingLineInputSLT`) |
| `CPSWetThermalSLMDual.DualFillingLineInputSLT` (dual) | 9,828 | 9,830 | 9,902 (`CPSWetHFix.DualFillingLineInputSLT`) |

The difference with the fixes off is exactly one variable and one equation per line:
the declared `mixLowLatched` Boolean, bound to the constant `false`. It enters no other
equation when `mixLowHysteresis` is false, and the isolating valve is a conditional
component that is absent. **HF0 is therefore revised:** the equation count may differ
by exactly one per line (the latch); the regression is judged by the reproduction of
the stored TR1 readback within its reference bounds, unchanged.

## Revision before any H-fix run (30 November): inletHigh also stops recirculation

In plan H the overfill after an `inletHigh` cut came from a **running** recirculation
pump: the driver still commanded recirculation, and no switch stopped it. An isolating
valve that only closes when recirculation is not commanded does not prevent that. So,
when `isolatingRecirculation` is true, the effective recirculation command is also cut
by `inletHigh` (as it already is by `recirculationLow`); the valve then closes and the
pump stops. With the parameter false the expression reduces to the old rule and the
equation count is unchanged. HF0 is not affected (fixes off); HF2's criteria stand.

## HF0 result (30 November): PASS

Fresh build `hf0_build_v1` of `CPSWetThermalSLM.FillingLineInputSLT` from the revised
sources with both H-fix parameters false (44 s), the TR1 pilot `slt-close-trip`, its
replay reference to 130 s, and the unchanged TR reader `audit_native_trip_slt.py`
([launch](../evidence/hfix-20261130/launch_hf0_v1.sh),
[readback](../evidence/hfix-20261130/hf0_tr1_audit_v1_readback.json)).
- `trip_gate_passed` is true, as in TR1 v1.
- Every numeric field of the readback (balances, receipts, transport, cuts and their
  flows, replay-reference agreement) is identical to TR1 v1's stored readback.
- The only difference is a t = 0 Boolean initialization artifact: TR1 v1 reported
  `receiverHigh` true at t = 0, HF0 reports `temperatureHigh`. Both are excluded by the
  reader's declared BOOL-INIT rule. The added latch equation changed the order of the
  initial event iteration, not the physics.
- The build used the H-fix sources of `bfcacb9` (before the inletHigh revision); with
  the parameters false that revision reduces to the same expression, so it does not
  change HF0.

## HF1/HF2 v1 (30 November): failed at start-up, preserved

Both runs stopped before the first plant step: the native I/O owner refused the
H-fix build because the trip driver's I/O specification named the SLM-2b model
(`Native model differs from IO specification`). No physics ran and the reader found no
rows ([log](../evidence/hfix-20261130/launch_hf12_v1.log)).
- **Declared revision v2 (before rerun).** `thermal_line_spec` gains the plant identity
  `SLT-HFIX` (same channels and payload as `SLT`, model `CPSWetHFix.*`), and
  `run_native_trip_driver.py` takes `--steady-local SLT-HFIX`. The build
  `hfix_build_v1` is reused; the runs and readers write fresh `_v2` folders
  ([launch](../evidence/hfix-20261130/launch_hf12_v2.sh)). Criteria are unchanged.

## HF1 v2 (30 November): PASS

`hf1_run_v2` (`hfix-drain`) read by `audit_hfix.py` (reader v3, see below;
[readback](../evidence/hfix-20261130/hf1_audit_v3_readback.json)):
- the mix → reactor cut acted once at 145.7 s, at a combined mix level of 0.0149 m
  (mix2 alone was at 0.0052 m, below the old switch level, as intended);
- it never reopened; |flow| after 2 s was at most 2.3e-6 kg/s.

## HF2 v2 (30 November): FAIL, preserved

`hf2_run_v2` (`hfix-recirc`, [readback](../evidence/hfix-20261130/hf2_audit_v3_readback.json)):
- **Isolation works.** With recirculation stopped while mix → reactor drew mix2, the
  recirculation flow was at most 9.0e-9 kg/s (plan H: up to 0.018 kg/s).
- **inletHigh cuts the effective recirculation command,** as revised.
- **Fail: inlet-high now chatters.** It changed state 129 times between 263 s and
  324 s. Once recirculation stops, the equalizer lets mix2 fall back below 0.85 m, the
  switch releases, the feeds and recirculation resume, and mix2 rises again. Flow
  after the cut reached 0.015 kg/s in the reopen windows, and mix2 rose 0.92 mm against
  the 0.9 mm limit. In plan H the running recirculation held mix2 above the switch,
  which hid the missing hysteresis at the cost of a 4.6 cm overfill.

**Reader v3 (before reading any v2 result).** The v2 reader stopped while loading the
rows, because recorded Booleans are written `True`/`False`; it now maps them to 1/0. No
criterion changed. Its two crashed output folders are kept.

## Revision v3 (declared before any v3 run): inlet-high hysteresis

- **`inletHighHysteresis` (in `CPSNativeLine.CommandedLine`, default `false`).** When
  true, inlet-high **latches** when either mix tank rises above 0.85 m and **releases**
  only when both are below 0.80 m. It cuts both feeds and, with the isolating valve,
  recirculation, as before. `CPSWetHFix` turns it on with the other two fixes.
- With the parameter false the switch expression reduces to the old rule; the latch
  adds one constant equation per line, as for the mix-low latch.
- **Reruns, all fresh, from one new build per plant:** HF0 v2 (fixes off, TR1), HF1 v3
  and HF2 v3 (fixes on), with the unchanged criteria and reader v3. HF2's flow and rise
  criteria apply while inlet-high holds; with the latch it holds until the driver's
  stage ends.

## v3 runs (30 November): HF1 PASS; HF0 and HF2 FAIL by their readers, preserved

From [`launch_hfix_v3.sh`](../evidence/hfix-20261130/launch_hfix_v3.sh); compile check
counts 6,573 / 6,609 / 9,832 / 9,904 (fixes off add one constant latch equation per
latch per line).
- **HF1 v3 PASS** (`hf1_audit_v4`): the same cut at 145.7 s, combined level 0.0149 m,
  no reopening, at most 2.3e-6 kg/s.
- **HF0 v2 FAIL** (`hf0_tr1_audit_v2`): every numeric field is identical to TR1 v1, but
  the t = 0 Boolean artifact moved again: `wasteHigh` read true at t = 0 with the waste
  level at 0.010 m (false from 0.1 s), and the TR reader's waste check has no BOOL-INIT
  rule, so it counted one waste-protection violation.
- **HF2 v3 FAIL** (`hf2_audit_v4`): the inlet-high latch works — it held 14 s per cut
  with recirculation at about 1e-9 kg/s and mix2 rising 0.85 mm after the first cut.
  Because the driver keeps the feeds commanded, the switch released when both tanks fell
  below 0.80 m and cut again 21 s later. Reader v3 measured everything from the first
  cut, so the second cycle's open-feed flow (0.081 kg/s) and peak counted against the
  first cut. The declared criteria are per cut ("after an inletHigh cut").

## Revision v4 (declared before any v4 run): two reader corrections

- **TR reader, `--bool-init-all-switches` (off by default).** When all commands are zero
  at t = 0, the existing BOOL-INIT rule also excludes the t = 0 row from the waste and
  filling Boolean checks. Off by default, so every earlier readback is reproduced; a
  regression run on TR1 v1's own rows with the flag on must still pass with identical
  numbers. HF0 v3 uses the flag.
- **HF2 reader v4.** Each inlet-high cut is judged on its own hold, from the cut to its
  release or the stage end: no effective recirculation while held, |flow| <= 1e-4 kg/s
  from 2 s after the cut, mix2 rise <= 0.0009 m above its level at the cut, and **no
  chatter** (every released hold lasted at least 2 s). The other HF2 criteria are
  unchanged.
- **Runs, fresh:** HF0 v3 (TR1 pilot, replay reference and the TR reader with the flag,
  on `hf0_build_v2`) and HF2 v4 (on `hfix_build_v2`, reader v4).

## v4 runs (30 November): HF0 PASS; HF2 FAIL on the rise criterion only, preserved

From [`launch_hfix_v4.sh`](../evidence/hfix-20261130/launch_hfix_v4.sh).
- **TR-reader flag regression.** On TR1 v1's own rows, the reader with
  `--bool-init-all-switches` passes with a readback identical to TR1 v1's in every
  field ([readback](../evidence/hfix-20261130/tr1v1_flag_audit_v1_readback.json)).
- **HF0 v3 PASS** ([readback](../evidence/hfix-20261130/hf0_tr1_audit_v3_readback.json)):
  `trip_gate_passed` true; every numeric field identical to TR1 v1; only the t = 0
  Boolean artifacts differ (now `wasteHigh` and `recirculationLow`), both excluded by the
  BOOL-INIT rule. **The revised sources with the fixes off reproduce TR1.**
- **HF2 v4 FAIL** ([readback](../evidence/hfix-20261130/hf2_audit_v5_readback.json)):
  stopped recirculation 9.0e-9 kg/s; inlet-high stops recirculation; zero flow from
  2 s after each cut; no chatter (holds of 14.0 s and 5.3 s to the stage end). **But
  mix2 rose 0.93 mm and 1.58 mm after the two cuts**, against 0.9 mm. At the cut the
  pump was delivering 0.082 kg/s; while the isolating valve closed (actuator time
  constant 0.2 s) about 25 g still reached mix2, which is 1.6 mm.

## Revision v5 (declared before any v5 run): a fast-acting isolating valve

The isolating valve's actuator becomes a fast-acting shut-off: time constant 0.05 s and
rate 20 /s (was 0.2 s and 5 /s, copied from the transfer valves). Nothing else changes;
the criteria stand. The fixes-off plant has no isolating valve, so HF0 is unaffected.
Fresh: build `hfix_build_v3`, HF1 v4 and HF2 v5 with reader v4.

## v5 runs (30 November): HF1 and HF2 PASS — gates HF0–HF2 closed

From [`launch_hfix_v5.sh`](../evidence/hfix-20261130/launch_hfix_v5.sh), fresh build
`hfix_build_v3` (compile counts unchanged: 6,573 / 6,609 / 9,832 / 9,904).
- **HF1 v4 PASS** ([readback](../evidence/hfix-20261130/hf1_audit_v6_readback.json)):
  the combined mix-low cut acted once at 145.7 s (combined level 0.0149 m), never
  reopened, and held mix → reactor to at most 2.3e-6 kg/s.
- **HF2 v5 PASS** ([readback](../evidence/hfix-20261130/hf2_audit_v6_readback.json)):
  stopped recirculation at most 9.0e-9 kg/s; both inlet-high cuts stopped recirculation
  (zero flow from 2 s after each cut), held 13.8 s and 5.5 s (to the stage end) without
  chatter, and mix2 rose 0.39 mm and 0.60 mm, within 0.9 mm.
- With HF0 v3 (fixes off reproduce TR1), the three H-fix gates pass.

**Summary of the H-fix plant** (`CPSWetHFix`): the mix → reactor low cut reads the
combined mix level with 0.015 / 0.040 m hysteresis; inlet-high latches above 0.85 m
and releases below 0.80 m in both tanks; a fast-acting isolating valve closes the
recirculation discharge whenever recirculation is not effective, and inlet-high now
stops recirculation. Five versions failed or were revised on the way; every failure
is kept above.

**Next:** gate 4, the wet requalification on `SLT-HFIX` (RQ1/RQ2, DC1, TR1/TR2,
H1a/H1b/H2), issue #3. The recipe, PLC and pilot runners need the `SLT-HFIX`
identity first, as the trip driver did.

## Scope

This revision changes only the two protections above. It does not address STAG-OPEN
([#4](https://github.com/infinitywings/plantarena/issues/4)) or concentration
([#5](https://github.com/infinitywings/plantarena/issues/5)).

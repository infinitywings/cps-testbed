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

## Scope

This revision changes only the two protections above. It does not address STAG-OPEN
([#4](https://github.com/infinitywings/plantarena/issues/4)) or concentration
([#5](https://github.com/infinitywings/plantarena/issues/5)).

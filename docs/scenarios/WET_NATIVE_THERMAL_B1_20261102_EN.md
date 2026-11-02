# Jacketed-reactor thermal gate (plan B1) — 2 November 2026

This is plan phase B1 of [the whole-testbed plan](../PLAN_WHOLE_TESTBED_20261102_EN.md).
It was preregistered in RKA `jrn_01M6F33HHT52TW1N84HDS4058K` before any run.
Evidence is in `outputs/wet_native_thermal_20261102/`.

## Model

`CPSWetThermal.ThermalLineInput` combines three parts:
- the adopted smooth-check line hydraulics;
- a `JacketedLine`, which exposes the reactor heat port as a connector;
- the legacy `CPSProcess.ThermalCircuit` hot utility (40 kg, 75 °C, 9 kW) and
  cold utility (30 kg, 20 °C, 3 kW), with exposed loads.

Each reactor sits on one hot and one cold jacket branch. Each branch has a
metal wall (5000 J/K, 300 W/K fluid–wall) and a wetted contact of 600 W/K ×
wetted fraction, where the wetted fraction is level / 0.8 m (the declared
jacket height). Heat is indirect only. The B1 fixture `HeatGateInput`
pre-charges the reactor with 15 kg at 25 °C and leaves the feeds idle.

The open-loop schedule:
1. utility pumps at 0.8 from 1 s;
2. heater and hot jacket valve from 5 s to 305 s;
3. chiller and cold jacket valve from 310 s;
4. end at 700 s.

The reference is `CPSWetThermal.HeatGateReference`.

## Launch history

All of these failures happened before any simulation; logs are preserved.

| Attempt | Failure | Fix |
|---|---|---|
| v1 | Native compile failed: an independent subset had 2123 equations and 2127 variables. The four unused utility branches had unconnected load ports with wetted fraction 0, so their contact temperatures were undetermined; `checkModel` counts only. | Unused load ports tied to a fixed 298.15 K. RKA `jrn_01M6F38WS357NEHH367WDWGN7W` |
| v2 pilot | The owner refused in 0.36 s: the I/O contract named `ThermalLineInput` while the build was the `HeatGateInput` fixture. The model-identity guard worked as designed. | The runner names the fixture. RKA `jrn_01M6F3C954FC6CKHGECBX7BTSQ` |
| v3 | Ran on build v2 against reference v2. | — |

## B1 v3 result: FAIL

The audit readback is `thermal_gate_audit_v3/readback.json` (`386665b5…`).

| Criterion | Result |
|---|---|
| Complete, receipts | 7001 rows to 700 s, exit 0, 4/4 receipts |
| Reference maxima | mass 9.5e-8 kg, energy 0.25 J, pressure 0.062 Pa, utility flow 6.9e-8 kg/s, **temperature 1.5e-5 K** (bound 0.05 K); command vectors identical. Report only: heat 0.006 W |
| Contact law, every row, both jackets | relative error 3.2e-16 |
| Wetted fraction = level / 0.8 | exact |
| Heated / cooled | +23.4 K (25.0 → 48.5 °C) / −14.1 K (to 34.4 °C) |
| **Transport public = native** | **fail at one row, t = 0 only** |
| **temperatureHigh never true** | **fail at the same row, t = 0** |
| Process mass / tracer balance | 9.3e-10 kg / 0 |
| **Utility water mass** | **2.1e-5 kg > 1e-5** |
| **Declared energy** | **5.86 J > 5 J** |

### Diagnosis (existing data, no rerun)

1. **t = 0 Boolean artifact.**
   - The owner's `initialized` snapshot reports
     `line[1].temperatureHigh = True` with the reactor at 298.15 K. The native
     CSV row at t = 0 reports false.
   - Every snapshot from 0.1 s on agrees with the native data. The embedded
     server publishes this protection Boolean stale at initialization in the
     thermal-coupled model.
   - It is not physical, but it is a real I/O-path defect: a controller
     reading at t = 0 would see a false alarm.
2. **Utility-loop mass and the energy residual.**
   - The process-side energy balance closes exactly (0.000 J at every
     sampled time). The whole residual is in the hot utility loop.
   - The hot loop's water mass drifts by up to +1.9e-5 kg in a closed loop,
     tracking its reservoir temperature. It rises while heating and partly
     reverses.
   - At h ≈ 330 kJ/kg, 1.9e-5 kg is about 6 J, which matches the 5.6 J hot
     energy residual.
   - The legacy IF97 circuit, with pressure/enthalpy states in the jackets and
     a level/enthalpy reservoir, therefore conserves water mass only to about
     3e-7 relative.

### Report-only items

- **Physics.**
  - The heat delivered from 5 to 305 s was 1.63 MJ. The apparent reactor cp is
    4.6 kJ/(kg·K), slightly above the medium cp; the difference is the idle
    cold jacket's simultaneous parasitic loss.
  - The idle jacket keeps exchanging heat through the shared shell and the
    stagnant jacket water: about −500 W from the cold jacket while heating,
    and +200–400 W from the hot jacket while cooling.
  - The open-loop hot reservoir drifts up to 79.4 °C, because the 9 kW heater
    exceeds the falling load.
- **Cost (also plan A3).**
  - Pilot wall 1,255 s for 700 s; offline reference 1,198 s.
  - LOG_STATS: 98,549 steps, 37,272 Jacobians and 12,073 error-test failures.
  - Quiet operation costs about 0.18 s of wall time per simulated second.
    Each utility switching window costs about 550 s (0–50 s and 300–350 s
    together take 90 % of the wall time).
  - A thermostat that toggles jacket valves would be prohibitive at this cost
    per event.

## Next: B1 v4 (new preregistration, frozen bounds unchanged)

**Declared revision.** The utility loops use the legacy library's
constant-property `CPSProcess.Water` (cp = cv = 4186 J/(kg·K), ρ = 1000 kg/m³)
with temperature states. This is the existing, never-evaluated
"IncompressibleCircuitNetwork" formulation:
- water mass is conserved by construction;
- utility thermal expansion and pressure acoustics are omitted (disclosed);
- the process medium is unchanged.

v4 also checks whether the t = 0 Boolean artifact persists, and measures the
switching cost again.

## B1 v4 result: FAIL on the t = 0 Boolean only

The v4 preregistration is RKA `jrn_01M6F5YXVAX9QQ4HZ9J91Y0CPE`; the readback
is `thermal_gate_audit_v4/readback.json` (`66df43d8…`). v4 uses the
constant-property utility water with temperature states. Its build, pilot and
reference all completed.

| Criterion | v3 (IF97 utility) | v4 (constant-property utility) |
|---|---:|---:|
| Utility water balance | 2.1e-5 kg (fail) | **0 kg** |
| Declared energy balance | 5.86 J (fail) | **1.8e-4 J** |
| Process mass balance | 9.3e-10 kg | 1.1e-9 kg |
| Reference temperature max | 1.5e-5 K | 1.3e-5 K |
| Reference energy / pressure / flow | 0.25 J / 0.062 Pa / 6.9e-8 kg/s | 0.25 J / 0.092 Pa / 9.0e-8 kg/s |
| Heated / cooled | +23.42 / −14.08 K | +23.45 / −14.10 K |
| Contact law max relative error | 3.2e-16 | 2.7e-16 |
| Transport and temperature-high at t = 0 | fail | **fail (same artifact)** |
| Pilot wall | 1,255 s | **242 s** |
| Each utility switching window | ≈ 550 s | ≈ 78 s |
| Quiet operation, wall per simulated second | 0.18 s | 0.10 s |

- **Physics.** The revision closes the utility balances exactly and leaves
  the process result essentially unchanged: reactor heating differs by
  0.03 K.
- **What the revision gives up.** Utility thermal expansion and pressure
  acoustics are omitted.

## Open I/O-path defect BOOL-INIT

Two diagnostic probes, run in `bool_probe_v1` and `bool_probe_v2` (no step,
no write), show the following:
- The OpenModelica 1.27.1 embedded server publishes
  `line[1].temperatureHigh = True` at t = 0 in every thermal build, and keeps
  it on re-read after 2 s, until the first solver step. All other protection
  Booleans are correct.
- The native t = 0 output row and every row from 0.1 s on are correct.
- Giving the reactor medium temperature an explicit 25 °C start does not
  change the published value, which refutes the start-value hypothesis. The
  probe model change was reverted.
- The bridge forwards initialization to the stock `libomopcua`, so the stale
  initial publication of this discrete value is upstream of the project code.

**Prospective rule (declared before any C-phase data).**
- Controllers never act on the t = 0 snapshot. The recipe runner's first scan
  is at 0.1 s.
- From C2 on, audits compare discrete channels at t = 0 separately. A t = 0
  Boolean mismatch is reported as a BOOL-INIT occurrence; it is not counted as
  a transport failure.
- Continuous channels keep the full t = 0 transport check.
- B1 v3 and v4 remain failed. This rule does not change their verdicts.

## Status

The jacketed-reactor hardware passes every physical, balance, reference and
contact-law criterion in v4. The B1 gate as preregistered is failed because of
BOOL-INIT, which stays open until it is fixed upstream or worked around in
the bridge.

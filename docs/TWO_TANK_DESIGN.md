# Two-tank thermal station: design

**2026-10-17 status:** this is the historical initial design, not the current parameter registry. Actual
`sim/twotank/station.py` uses A1/A2 = 0.15/0.05 m², H1 = 9 kW, HOLD circulation = 2–5 Hz, make-up water
and 20 telemetry channels. The older values below are retained as design history. The two-tank remains a
working integration/regression scene; its suitability as the main research benchmark is not established.
The new process/equipment proposal and qualification plan are in [CPS_SCENARIO_DESIGN.md](CPS_SCENARIO_DESIGN.md).

2026-10-15. Chosen by the user as the richer testbed, with **GDN** (Deng & Hooi, AAAI 2021,
https://github.com/d-ailin/GDN, MIT) as the first anomaly detector. It is the PLC-domain counterpart of the
CAREER draft's "two-vessel software mirror" and close to the SWaT/WADI setting GDN was built for: a few dozen
coupled continuous sensors and actuators, sampled at 1 Hz.

## Why a continuous process, and what each tier is for

- GDN learns a graph of which sensors predict which, then flags deviations from the forecast. With
  conveyor_demo's six booleans there is nothing to learn. Here, levels, flows, temperatures and actuator
  commands are physically coupled.
- **The physics is a numpy ODE model** (`TwoTankPlant`). It is the single source of truth: batched N worlds,
  exact replays, far faster than real time. It serves as the search tier and the GDN data generator. No
  MuJoCo or Isaac is needed for fluids.
- **PLC-Lab 3D adds no physical fidelity here**, which is a measured fact, not a guess. Its
  `{LiquidContainer}` integrates `level += FlowRate * Factor` per supply or drain slot, with no mass coupling
  between tanks. Its temperature is scripted: in MHJ's Fluid-Pid-Control example, a Tools calculator adds
  +0.05 per cycle while the heater is on.
  - PLC-Lab therefore serves as the visual and HMI tier with real MQTT I/O (INT/FLOAT).
  - It can mirror the ODE's equations in its Tools calculators, as an independent re-implementation and
    cross-check.
- **Real fidelity comes later from the lab**: Factory I/O tanks + S7-1200, and the plant parameters below
  should then be fitted to it.

## Process

```
            ┌──────────── return (P2) ────────────┐
            v                                      │
   T1 supply/return tank ──(P1, variable speed)──> T2 process tank ── heater H1, PT100 TT2
     cooler C1, TT1, LT1, LSL1                      LT2, LSH2 (high-high), LSL2 (heater low)
            ^                                      │
            └────── V3 gravity drain (emergency) ──┘
```

| Item | Value (lab scale, tunable) |
|---|---|
| T1 | A1 = 0.20 m², height 0.60 m, low switch LSL1 at 0.08 m, pump suction lost below 0.05 m |
| T2 | A2 = 0.08 m², height 0.50 m, overflow at 0.48 m, high-high switch LSH2 at 0.46 m, heater covered above 0.12 m (LSL2) |
| P1 (T1 -> T2), P2 (T2 -> T1) | q = k * f, f in 0..50 Hz from the inverter, k = 8e-6 m³/s per Hz (24 L/min at 50 Hz), +-5 % per-pump wear |
| V3 | gravity drain T2 -> T1, q3 = Cv * sqrt(2 g L2), Cv = 1.5e-4 m² |
| H1 | 0..6 kW (analog 0-100 %) |
| C1 | on/off cooler on T1, 3 kW when T1 > its hysteresis band |
| Ambient | Ta drifts slowly between 18 and 28 °C |

**Dynamics** (state L1, L2, T1, T2 plus sensor and actuator lags; integration step 0.1 s):

- Levels:
  - `A1 dL1/dt = q2 + q3 - q1`
  - `A2 dL2/dt = q1 - q2 - q3`
  - A pump runs dry when its source is below the suction level: then q = 0 and dry-run time accrues.
- Temperatures (V = A * L):
  - `rho c V2 dT2/dt = rho c q1 (T1 - T2) + P_H1 - UA2 (T2 - Ta)`
  - `rho c V1 dT1/dt = rho c (q2 + q3) (T2 - T1) - P_C1 - UA1 (T1 - Ta)`
- Sensor models:
  - ultrasonic levels: 1 mm noise, 1 mm quantization, 0.2 s lag;
  - PT100: 0.05 °C noise and a 2 s thermowell lag;
  - flow meters: 2 % noise.

## Control program (soft-PLC, same code in every tier)

The batch recipe repeats, so clean data covers several operating modes:

1. FILL: fill T2 to `SP_L2` (random per batch, 0.30-0.40 m).
2. HEAT: heat to `SP_T2` (50-70 °C).
3. HOLD: hold for 3-6 min while circulating (P1 and P2 balanced around 20-35 Hz).
4. DRAIN: drain to 0.15 m, then IDLE.

- A PI loop controls the T2 level through the P1 speed, a PI loop controls the temperature through the H1
  power, and C1 is an on/off loop on T1.
- Interlocks:
  - P1 off on LSL1 or LSH2;
  - H1 off on LSL2 or TT2 > 85 °C;
  - V3 opens on LSH2.
- Operator inputs: S1 start, S2 stop (NC), setpoints `SP_L2` and `SP_T2`.

## Signals (GDN `list.txt`, 19 channels, logged at 1 Hz)

| Group | Signals |
|---|---|
| Sensors (9) | LT1, LT2 (mm), TT1, TT2 (°C), FT1, FT2 (L/min), LSH2, LSL1, LSL2 |
| Actuators (7) | P1_EN, P1_SPD, P2_EN, P2_SPD (Hz), H1_PWR (%), V3, C1 |
| Setpoints and mode (3) | SP_L2, SP_T2, MODE |

The detector sees these as the operator sees them, so values the attacker spoofed appear spoofed. The
oracle sees the true state.

## Attack interface (declared capabilities)

Every scan, per signal:

- Booleans: force 0 or 1 (the existing tri-state format).
- Analog sensor side: bias, scale, freeze (hold the last value), replay a recorded window, ramp.
- Analog command side: override the value, clamped to declared limits.

The sequence format extends `sim/hybrid/schedules.py` with an analog override plane. Capabilities are
declared per attack: which signals, the magnitude bounds, timing and duration, and (CAREER) A = may revise
after the midpoint observation.

## Damage oracle (graded, separate from alarms)

| Channel | Meaning |
|---|---|
| overflow_l | litres spilled from T2 (L2 > 0.48 m) or T1 |
| dry_run_s | pump seconds without suction |
| heater_uncovered_s | H1 power > 0 with L2 < 0.12 m (equipment damage) |
| overtemp_Ks | °C·s above 85 °C in T2; boiling (>= 95 °C) is reported separately |
| thermal_shock | max dT2/dt above a limit |
| product_off_spec_s | HOLD time with T2 outside SP_T2 +- 2 °C (quality loss) |

## Data for GDN

- Clean training data: N hours of seeded batch cycles from the ODE tier (cheap: hours per second of compute),
  with varied setpoints, ambient drift, pump wear and sensor noise.
- Test sets: the same generator with labelled attacks (`attack` column = 1 while any override is active).
- Files follow GDN's layout: `data/<name>/{list.txt, train.csv, test.csv}`, first column the timestamp.

## Build plan

Status 2026-10-15:

- steps 1-3 are done: see [GDN_TWOTANK_BASELINE.md](GDN_TWOTANK_BASELINE.md);
- added since the draft: make-up water (V_MU, 20 channels), and the episode test protocol with a separate
  clean set.

1. **GDN port**: modern PyTorch 2.x + torch-geometric 2.x on the RTX 3090. The upstream repo pins torch 1.5.1,
   CUDA 10.2 and PyG 1.5.0, and CUDA 10.2 does not support Ampere. Reproduce the MSL demo before using it.
2. **ODE tier**: `TwoTankPlant`, PLC, attack overrides, oracle, `get_state`/`reset_to`, the batched data
   generator, and a sanity check of every loop and interlock.
3. **GDN baseline**: train on clean data, evaluate on scripted attacks (detection delay, false-alarm rate,
   damage before alarm).
4. **Attacker in the loop**: alarm-constrained search against GDN, with consequence and alarm reported
   separately, and the capability-A comparison.
5. **PLC-Lab model**: tanks, pumps, heater and HMI in Blender, temperature via Tools calculators that mirror
   the ODE, and the same soft-PLC over MQTT. Do this before the trial ends on 2026-10-30, or decide on a
   licence.

## Open questions for the PI

- Are the plant sizes and recipe fine, or should they mirror a specific lab rig (Factory I/O scene, real
  tanks)?
- Is a 1 Hz logging rate fine (SWaT uses 1 s), or should it be faster?
- Which damage channels matter most for the paper: equipment (dry run, heater uncovered), safety (overflow,
  overtemp), or quality (off-spec)?

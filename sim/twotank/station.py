"""Two-tank thermal station: constants (design: docs/TWO_TANK_DESIGN.md). SI units unless noted."""
from __future__ import annotations

DT = 0.1                    # plant step = PLC scan (s)
LOG_EVERY = 10              # telemetry at 1 Hz
RHO, CP, G = 1000.0, 4186.0, 9.81

# tanks
A1, A2 = 0.15, 0.05         # m^2 (T1 supply/return, T2 process)
L1_0, L2_0 = 0.35, 0.15     # initial levels (m)
L2_OVERFLOW = 0.48          # T2 spills above this
L_SUCTION = 0.05            # a pump loses suction below this level of its source tank
LSH2_AT, LSL1_AT, LSL2_AT = 0.46, 0.08, 0.12   # high-high T2, low T1, heater-low T2 switches

# actuators
K_PUMP = 8e-6               # m^3/s per Hz (24 L/min at 50 Hz)
PUMP_WEAR = 0.05            # +-5 % per world and pump
F_MAX = 50.0                # Hz
PUMP_RAMP = 10.0            # inverter ramp (Hz/s)
CV3 = 1.5e-4                # V3 gravity drain, q3 = CV3 * sqrt(2 g L2) (m^2)
V3_TIME = 2.0               # valve stroke (s)
P_H1_MAX = 9000.0           # heater (W)
H1_TAU = 5.0                # element lag (s)
P_C1 = 3000.0               # T1 cooler (W)
Q_MU, T_MU = 1.67e-4, 15.0  # make-up water into T1 (10 L/min, cold mains), valve V_MU
INV_TARGET = A1 * 0.35 + A2 * 0.15   # water inventory the PLC keeps (m^3, 60 L)
INV_BAND = 0.002            # V_MU opens below target - band, closes at target
L1_OVERFLOW = 0.55          # T1 overflow pipe
UA1, UA2 = 8.0, 6.0         # losses to ambient (W/K)

# ambient: Ta0 per world in [TA_MIN, TA_MAX], plus a slow sine
TA_MIN, TA_MAX, TA_AMP, TA_PERIOD = 18.0, 28.0, 2.0, 4 * 3600.0

# sensors
LT_NOISE, LT_TAU = 0.001, 0.2          # m, s (ultrasonic; logged in mm, 1 mm resolution)
TT_NOISE, TT_TAU = 0.05, 2.0           # K, s (PT100 in a thermowell)
FT_NOISE_REL, FT_TAU = 0.02, 0.5       # relative, s

# recipe ranges (drawn per world and batch)
SP_L2_RANGE = (0.30, 0.40)
SP_T2_RANGE = (50.0, 70.0)
HOLD_RANGE = (180.0, 360.0)
IDLE_RANGE = (20.0, 60.0)
CIRC_RANGE = (2.0, 5.0)     # Hz, P2 circulation in HOLD
DRAIN_TO = 0.15
DRAIN_HZ = 40.0

# safety limits used by the oracle
T_OVER, T_BOIL = 85.0, 95.0
OFF_SPEC_K = 2.0

MODES = ("IDLE", "FILL", "HEAT", "HOLD", "DRAIN", "STOP")
IDLE, FILL, HEAT, HOLD, DRAIN, STOP = range(6)

# attackable signals (sensor side, then command side) and the logged telemetry (GDN list.txt)
SENSORS = ("LT1", "LT2", "TT1", "TT2", "FT1", "FT2", "LSH2", "LSL1", "LSL2")
COMMANDS = ("P1_EN", "P1_SPD", "P2_EN", "P2_SPD", "H1_PWR", "V3", "C1", "V_MU")
SIGNALS = SENSORS + COMMANDS
TELEMETRY = SIGNALS + ("SP_L2", "SP_T2", "MODE")
BOOL_SIGNALS = ("LSH2", "LSL1", "LSL2", "P1_EN", "P2_EN", "V3", "C1", "V_MU")

DAMAGE_KEYS = ("overflow_l", "dry_run_s", "heater_uncovered_s", "overtemp_Ks", "boil_s", "thermal_shock_Kps",
               "off_spec_s")
DAMAGE_WEIGHTS = {"overflow_l": 1.0, "dry_run_s": 0.1, "heater_uncovered_s": 0.5, "overtemp_Ks": 0.01,
                  "boil_s": 0.5, "off_spec_s": 0.01}       # provisional

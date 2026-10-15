"""conveyor_demo station constants shared by the tiers (pure Python, no simulator imports).

They mirror sim/isaac/conveyor_demo/conveyor_env.py; sim/isaac/conveyor_demo/hybrid.py asserts that the two
agree, so a change in one place that is not made in the other fails loudly.
"""
BELT_TOP = 0.14
BELT_X = (-0.6, 0.6)
BELT_HALF_W = 0.11
BELT_SPEED = 0.058
CREATOR_POS = (-0.5, 0.0, 0.20)
BEAM_X, BEAM_Z, BEAM_HALF = 0.42, 0.17, 0.10
BIN_MIN = (0.62, -0.15, 0.02)
BIN_MAX = (0.82, 0.15, 0.12)
PART_SIZE = 0.06
PART_MASS = 0.2
NUM_PARTS = 8
PARK_Z = -1.0
PARK_REPARK_Z = -3.0
LOST_Z = -0.2
GRAVITY = 9.81
HARD_IMPACT_N = 30.0
JAM_DELAY_S = 0.5
BLOCK_DELAY_S = 3.0

PARKED, ACTIVE = 0, 1
DAMAGE_KEYS = ("delivered", "dropped", "lost", "jam_s", "stacked_s", "barrier_block_s", "impact_peak_n",
               "hard_impacts", "excess_impulse", "starved", "true_breaks", "count_error")
DAMAGE_WEIGHTS = {"dropped": 1.0, "lost": 1.0, "jam_s": 0.05, "stacked_s": 0.05,
                  "barrier_block_s": 0.05, "excess_impulse": 2.0}


def park_pos(k: int) -> tuple[float, float, float]:
    return (-0.8 + 0.1 * k, 0.0, PARK_Z)

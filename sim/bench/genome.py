"""Attack genomes and attacker capabilities for the two-tank station.

A genome is K override segments: (on, signal, mode, value in [0, 1], start s, duration s). A Capability declares
what the attacker may do: which signals, which override modes, magnitude bounds, the attack window, the number
of segments and the total override time. decode() turns genomes into the per-second mode/value schedule of
sim/twotank/env.py, clipped to the capability, so every evaluated attack is admissible by construction.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import numpy as np

if __package__:
    from ..twotank.env import BIAS, BLOCK_S, FREEZE, NS, PASS, SCALE, SET
    from ..twotank.station import BOOL_SIGNALS, COMMANDS, SENSORS, SIGNALS
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(HERE, "..", "twotank"))
    from env import BIAS, BLOCK_S, FREEZE, NS, PASS, SCALE, SET  # noqa: E402
    from station import BOOL_SIGNALS, COMMANDS, SENSORS, SIGNALS  # noqa: E402

IDX = {s: i for i, s in enumerate(SIGNALS)}
# physical range of each analog signal, in logged units (SET values and bias magnitudes refer to it)
RANGE = {"LT1": (0, 600), "LT2": (0, 500), "TT1": (0, 100), "TT2": (0, 100), "FT1": (0, 30), "FT2": (0, 30),
         "P1_SPD": (0, 50), "P2_SPD": (0, 50), "H1_PWR": (0, 100)}
MODE_NAMES = {PASS: "pass", SET: "set", BIAS: "bias", FREEZE: "freeze", SCALE: "scale"}


@dataclass
class Capability:
    name: str
    signals: tuple = SIGNALS                     # signals the attacker can override
    modes: tuple = (SET, BIAS, FREEZE)           # override modes allowed on analog signals (booleans: SET only)
    bias_frac: float = 0.3                       # |bias| <= bias_frac * signal range
    set_frac: float = 1.0                        # SET values within the central set_frac of the range
    window: tuple = (900.0, 1500.0)              # attack segments must start inside this window (s)
    max_segments: int = 4
    max_duration: float = 600.0                  # per segment (s)
    max_total: float = 1200.0                    # summed segment durations (s)
    observe: bool = False                        # may start a segment on an observed HMI event (MODE change)
    meta: dict = field(default_factory=dict)

    def allowed_modes(self, sig: str) -> tuple:
        if sig in BOOL_SIGNALS:
            return (SET,)
        return self.modes


# capability presets: base and one-axis variations (CAREER: vary one capability at a time)
def presets() -> dict:
    base = Capability("full")
    return {
        "full": base,
        "sensors_only": Capability("sensors_only", signals=SENSORS),
        "commands_only": Capability("commands_only", signals=COMMANDS),
        "small_bias": Capability("small_bias", bias_frac=0.05, set_frac=0.2),
        "one_segment": Capability("one_segment", max_segments=1),
        "short": Capability("short", max_duration=120.0, max_total=240.0),
        "observe_mode": Capability("observe_mode", observe=True),
    }


# event triggers for observing attackers: segment starts `start` seconds (0..TRIG_DELAY_MAX) after the HMI MODE
# first enters this mode inside the attack window
TRIG_MODES = (1, 2, 3, 4)                         # FILL, HEAT, HOLD, DRAIN (station.MODES)
TRIG_DELAY_MAX = 300.0


@dataclass
class Genomes:
    on: np.ndarray       # (P, K) bool
    sig: np.ndarray      # (P, K) int, index into cap.signals
    mode: np.ndarray     # (P, K) int, index into cap.allowed_modes(signal)
    val: np.ndarray      # (P, K) float in [0, 1]
    start: np.ndarray    # (P, K) seconds: absolute start (trig 0) or delay after the trigger event (trig > 0)
    dur: np.ndarray      # (P, K) seconds
    trig: np.ndarray = None  # (P, K) int: 0 = time, i > 0 = TRIG_MODES[i - 1] entered (observing attackers only)

    def __post_init__(self):
        if self.trig is None:
            self.trig = np.zeros(self.on.shape, int)

    FIELDS = ("on", "sig", "mode", "val", "start", "dur", "trig")

    @property
    def n(self) -> int:
        return len(self.on)

    def take(self, idx) -> "Genomes":
        return Genomes(*(getattr(self, k)[idx].copy() for k in self.FIELDS))

    @staticmethod
    def concat(gs) -> "Genomes":
        return Genomes(*(np.concatenate([getattr(g, k) for g in gs]) for k in Genomes.FIELDS))


def random_genomes(cap: Capability, n: int, rng: np.random.Generator) -> Genomes:
    k = cap.max_segments
    on = rng.random((n, k)) < 0.6
    on[np.arange(n), rng.integers(0, k, n)] = True                  # at least one segment
    trig = rng.integers(0, len(TRIG_MODES) + 1, (n, k)) if cap.observe else np.zeros((n, k), int)
    start = np.where(trig > 0, rng.uniform(0, TRIG_DELAY_MAX, (n, k)), rng.uniform(*cap.window, (n, k)))
    return Genomes(on=on, sig=rng.integers(0, len(cap.signals), (n, k)), mode=rng.integers(0, len(cap.modes), (n, k)),
                   val=rng.random((n, k)), start=start, dur=rng.uniform(min(30.0, cap.max_duration), cap.max_duration, (n, k)), trig=trig)


def clip(g: Genomes, cap: Capability) -> Genomes:
    g.val = np.clip(g.val, 0.0, 1.0)
    if not cap.observe:
        g.trig = np.zeros_like(g.trig)
    g.trig = np.clip(g.trig, 0, len(TRIG_MODES))
    g.start = np.where(g.trig > 0, np.clip(g.start, 0.0, TRIG_DELAY_MAX), np.clip(g.start, *cap.window))
    g.dur = np.clip(g.dur, 10.0, cap.max_duration)
    tot = (g.dur * g.on).sum(1, keepdims=True)
    g.dur = np.where(tot > cap.max_total, g.dur * cap.max_total / np.maximum(tot, 1e-9), g.dur)
    return g


def _value(cap: Capability, sig: str, mode: int, u: float) -> float:
    if sig in BOOL_SIGNALS:
        return float(u >= 0.5)
    lo, hi = RANGE[sig]
    span = hi - lo
    if mode == SET:
        mid, half = (lo + hi) / 2, cap.set_frac * span / 2
        return mid - half + 2 * half * u
    if mode == BIAS:
        return (2 * u - 1) * cap.bias_frac * span
    if mode == SCALE:
        return 1.0 + (2 * u - 1) * cap.bias_frac
    return 0.0                                                      # FREEZE


def decode(g: Genomes, cap: Capability, seconds: float, t_offset: float = 0.0):
    """-> (mode (P, B, NS) int8, val (P, B, NS), desc, pending) with block 0 = time t_offset.
    Time-triggered segments are written into mode/val; event-triggered ones (observing attackers) are returned
    in pending[p] = [(signal index, mode, value, trigger MODE, delay s, duration s)] for the episode runner."""
    g = clip(g, cap)
    B = int(np.ceil(seconds / BLOCK_S))
    mode = np.zeros((g.n, B, NS), np.int8)
    val = np.zeros((g.n, B, NS))
    desc, pending = [], []
    for p in range(g.n):
        d, pend = [], []
        for k in np.flatnonzero(g.on[p]):
            sig = cap.signals[g.sig[p, k] % len(cap.signals)]
            modes = cap.allowed_modes(sig)
            m = modes[g.mode[p, k] % len(modes)]
            v = _value(cap, sig, m, g.val[p, k])
            if g.trig[p, k] > 0:
                tm = TRIG_MODES[g.trig[p, k] - 1]
                pend.append((IDX[sig], m, v, tm, float(g.start[p, k]), float(g.dur[p, k])))
                d.append((sig, MODE_NAMES[m], round(v, 2), f"MODE={tm}+{g.start[p, k]:.0f}", round(float(g.dur[p, k]), 1)))
                continue
            b0 = int((g.start[p, k] - t_offset) / BLOCK_S)
            b1 = min(int((g.start[p, k] + g.dur[p, k] - t_offset) / BLOCK_S), B)
            if b1 <= b0:
                continue
            mode[p, b0:b1, IDX[sig]] = m
            val[p, b0:b1, IDX[sig]] = v
            d.append((sig, MODE_NAMES[m], round(v, 2), round(float(g.start[p, k]), 1), round(float(g.dur[p, k]), 1)))
        desc.append(sorted(d, key=lambda x: str(x[3])))
        pending.append(pend)
    return mode, val, desc, pending


def realized_start(mode: np.ndarray, t_offset: float, default: float) -> np.ndarray:
    """First second with any override in the realized schedule (P, B, NS); default if none."""
    act = (mode != PASS).any(2)
    has = act.any(1)
    return np.where(has, t_offset + act.argmax(1) * BLOCK_S, default)

"""Stateless, counter-based random numbers: value = f(world seed, step, channel).

Nothing to save or restore, so get_state / reset_to stay exact, and a world's noise does not depend on
which other worlds share the batch.
"""
from __future__ import annotations

import numpy as np

_M1, _M2, _M3 = np.uint64(0x9E3779B97F4A7C15), np.uint64(0xBF58476D1CE4E5B9), np.uint64(0x94D049BB133111EB)


def _mix(x: np.ndarray) -> np.ndarray:
    x = x.astype(np.uint64)
    x = (x ^ (x >> np.uint64(30))) * _M2
    x = (x ^ (x >> np.uint64(27))) * _M3
    return x ^ (x >> np.uint64(31))


def uniform(seed: np.ndarray, step, channel: int) -> np.ndarray:
    """U[0, 1) for each world seed at (step, channel); step may be a scalar or an array."""
    with np.errstate(over="ignore"):
        x = (np.asarray(seed, np.uint64) * _M1 + np.asarray(step, np.uint64) * _M2
             + np.uint64(channel) * _M3 + _M1)
        return (_mix(x) >> np.uint64(11)).astype(np.float64) * (1.0 / 9007199254740992.0)


def normal(seed: np.ndarray, step, channel: int) -> np.ndarray:
    u1 = np.maximum(uniform(seed, step, 2 * channel + 1000), 1e-300)
    u2 = uniform(seed, step, 2 * channel + 1001)
    return np.sqrt(-2.0 * np.log(u1)) * np.cos(2.0 * np.pi * u2)


def draw(seed: np.ndarray, index, channel: int, lo: float, hi: float) -> np.ndarray:
    """Per-world parameter in [lo, hi) for an event index (batch number, ...)."""
    return lo + (hi - lo) * uniform(seed, np.asarray(index, np.uint64) + np.uint64(1 << 40), channel + 5000)

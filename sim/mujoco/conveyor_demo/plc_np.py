"""numpy port of sim/isaac/conveyor_demo/plc.py (itself the batched models/conveyor_demo/control.py).

Same scan, same integer tick timers, same state keys, so both tiers run the identical PLC program.
"""
from __future__ import annotations

import numpy as np

AUTO_START = True
FIRST_PART_S = 1.0
PART_INTERVAL_S = 4.0
PULSE_S = 0.3


class ConveyorPLC:
    STATE_KEYS = ("running", "parts_created", "parts_counted", "next_part_tick", "prev_in", "tick")

    def __init__(self, num_envs: int, scan_dt: float):
        self.first_tick = round(FIRST_PART_S / scan_dt)
        self.interval_ticks = round(PART_INTERVAL_S / scan_dt)
        self.pulse_ticks = round(PULSE_S / scan_dt)
        self.running = np.zeros(num_envs, bool)
        self.parts_created = np.zeros(num_envs, np.int32)
        self.parts_counted = np.zeros(num_envs, np.int32)
        self.next_part_tick = np.zeros(num_envs, np.int64)
        self.tick = np.zeros(num_envs, np.int64)
        self.prev_in = np.zeros((num_envs, 3), bool)      # S1, S2, B1 of the last scan

    def reset(self, env_ids, initial_inputs):
        self.running[env_ids] = AUTO_START
        self.parts_created[env_ids] = 0
        self.parts_counted[env_ids] = 0
        self.next_part_tick[env_ids] = self.first_tick
        self.tick[env_ids] = 0
        self.prev_in[env_ids] = initial_inputs

    def scan(self, inputs: np.ndarray) -> np.ndarray:
        """inputs (N, 3) bool S1, S2, B1 -> (N, 3) bool M1, P1, K1."""
        s1, s2, b1 = inputs.T
        p1_, p2_, pb_ = self.prev_in.T
        self.running = (self.running | (s1 & ~p1_)) & ~(~s2 & p2_)
        due = self.running & (self.tick >= self.next_part_tick)
        k1 = due & (self.tick < self.next_part_tick + self.pulse_ticks)
        pulse_done = due & ~k1
        self.parts_created += pulse_done
        self.next_part_tick += pulse_done * self.interval_ticks
        self.parts_counted += ~b1 & pb_
        self.prev_in = inputs.copy()
        self.tick += 1
        return np.stack((self.running, self.running, k1), axis=1)

    def state_dict(self) -> dict:
        return {k: getattr(self, k).copy() for k in self.STATE_KEYS}

    def load_state_dict(self, state: dict, env_ids=None):
        for k in self.STATE_KEYS:
            if env_ids is None:
                setattr(self, k, state[k].copy())
            else:
                getattr(self, k)[env_ids] = state[k][env_ids]

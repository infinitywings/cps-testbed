"""Batched port of models/conveyor_demo/control.py: one PLC scan per call, N stations at once.

The scan logic is the same as the soft-PLC program run by plc_mqtt.py:
S1 starts, S2 (NC) stops on its falling edge; while running M1 and P1 are on and K1
pulses for PULSE_S every PART_INTERVAL_S starting at FIRST_PART_S; every falling edge
of B1 (NC light barrier, 1 = beam free) counts a part.

Timers are kept in integer scan ticks so the timing is exact and identical on every run.
All state is updated in place (fixed tensor addresses), so a scan can be captured in a CUDA graph.
"""
from __future__ import annotations

import torch

AUTO_START = True
FIRST_PART_S = 1.0
PART_INTERVAL_S = 4.0
PULSE_S = 0.3

INPUTS = ("S1", "S2", "B1")
OUTPUTS = ("M1", "P1", "K1")


class ConveyorPLC:
    """Scan-cycle controller state for ``num_envs`` stations, all tensors on ``device``."""

    STATE_KEYS = ("running", "parts_created", "parts_counted", "next_part_tick", "prev_in", "tick")

    def __init__(self, num_envs: int, scan_dt: float, device: str):
        self.first_tick = round(FIRST_PART_S / scan_dt)
        self.interval_ticks = round(PART_INTERVAL_S / scan_dt)
        self.pulse_ticks = round(PULSE_S / scan_dt)
        z = lambda dtype: torch.zeros(num_envs, dtype=dtype, device=device)  # noqa: E731
        self.running = z(torch.bool)
        self.parts_created = z(torch.int32)
        self.parts_counted = z(torch.int32)
        self.next_part_tick = z(torch.int64)
        self.tick = z(torch.int64)
        self.prev_in = torch.zeros(num_envs, 3, dtype=torch.bool, device=device)  # S1, S2, B1 of the last scan
        self.out = torch.zeros(num_envs, 3, dtype=torch.bool, device=device)      # M1, P1, K1

    def reset(self, env_ids: torch.Tensor, initial_inputs: torch.Tensor):
        """setup(): running = AUTO_START, counters 0, first part at FIRST_PART_S.

        ``initial_inputs`` (len(env_ids), 3) seeds the edge detector so the first scan sees no
        edge, like plc_mqtt.py where the start-up edges of S2/B1 are rising ones and ignored.
        """
        self.running[env_ids] = AUTO_START
        self.parts_created[env_ids] = 0
        self.parts_counted[env_ids] = 0
        self.next_part_tick[env_ids] = self.first_tick
        self.tick[env_ids] = 0
        self.prev_in[env_ids] = initial_inputs
        self.out[env_ids] = False

    def scan(self, inputs: torch.Tensor) -> torch.Tensor:
        """cycle(): inputs (N, 3) bool S1, S2, B1 -> self.out (N, 3) bool M1, P1, K1."""
        s1, s2, b1 = inputs.unbind(1)
        p1_, p2_, pb_ = self.prev_in.unbind(1)
        rising_s1 = s1 & ~p1_
        falling_s2 = ~s2 & p2_
        self.running.copy_((self.running | rising_s1) & ~falling_s2)

        due = self.running & (self.tick >= self.next_part_tick)
        k1 = due & (self.tick < self.next_part_tick + self.pulse_ticks)
        pulse_done = due & ~k1
        self.parts_created.add_(pulse_done.int())
        self.next_part_tick.add_(pulse_done.long() * self.interval_ticks)

        self.parts_counted.add_((~b1 & pb_).int())
        self.prev_in.copy_(inputs)
        self.tick.add_(1)
        self.out.copy_(torch.stack((self.running, self.running, k1), dim=1))
        return self.out

    def state_dict(self) -> dict[str, torch.Tensor]:
        return {k: getattr(self, k).clone() for k in self.STATE_KEYS}

    def load_state_dict(self, state: dict[str, torch.Tensor], env_ids: torch.Tensor | None = None):
        for k in self.STATE_KEYS:
            if env_ids is None:
                getattr(self, k).copy_(state[k])
            else:
                getattr(self, k)[env_ids] = state[k][env_ids]

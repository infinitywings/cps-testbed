"""Extensive-state fluid accounting. All units SI except temperatures in degC.

Energy is relative to liquid at 0 degC; no latent heat or reaction energy.
"""
from __future__ import annotations

import math
import numpy as np

A, B, MA, MB, R, BUF, D, U, CAN = range(9)
NAMES = ("T101", "T102", "M201a", "M201b", "R301", "B401", "D402", "U501", "container")


class Inventory:
    def __init__(self, p, ambient=25.0):
        self.p, self.ambient = p, ambient
        self.x = np.zeros((9, 4), dtype=np.float64)
        for i, mass, fraction, temp in ((A, p["feed_initial"], 0, ambient), (B, p["feed_initial"], 1, ambient),
                                       (U, p["coolant_mass"], 0, p["coolant_target"])):
            self.x[i] = self.packet(mass, fraction, temp)
        self.initial = self.x.sum(axis=0).copy()
        self.incoming = np.zeros(4)
        self.outgoing = {k: np.zeros(4) for k in ("product", "waste", "spill")}
        self.heat_in = self.heat_out = self.ambient_heat = 0.0
        self.heat_absolute = 0.0
        self.cumulative_throughput = 0.0

    def packet(self, mass, fraction, temperature, qualified=0.0):
        return np.array((mass, mass * fraction, mass * self.p["cp"] * temperature, mass * qualified))

    def temperature(self, i):
        return self.x[i, 2] / (self.x[i, 0] * self.p["cp"]) if self.x[i, 0] > 1e-10 else self.ambient

    def fraction(self, i):
        return self.x[i, 1] / self.x[i, 0] if self.x[i, 0] > 1e-10 else 0.0

    def move(self, source, destination, mass):
        available = self.x[source, 0]
        mass = min(max(float(mass), 0.0), available)
        if mass <= 0 or available <= 0:
            return np.zeros(4)
        packet = self.x[source] * (mass / available)
        self.x[source] -= packet
        if isinstance(destination, str):
            self.outgoing[destination] += packet
        else:
            self.x[destination] += packet
        self.cumulative_throughput += mass
        return packet

    def refill(self, destination, mass, fraction, temperature):
        packet = self.packet(mass, fraction, temperature)
        self.x[destination] += packet
        self.incoming += packet

    def equalize_mixer(self):
        # Two equal-volume zones: displacement carries composition and energy.
        delta = (self.x[MA, 0] - self.x[MB, 0]) / 2
        if delta > 0:
            self.move(MA, MB, delta)
        elif delta < 0:
            self.move(MB, MA, -delta)

    def mix(self, exchange_rate, dt):
        ma, mb = self.x[MA, 0], self.x[MB, 0]
        if min(ma, mb) < 1e-10:
            return
        factor = ma * mb / (ma + mb) * (-math.expm1(-exchange_rate * (1 / ma + 1 / mb) * dt))
        delta = factor * (self.x[MB, 1:] / mb - self.x[MA, 1:] / ma)
        self.x[MA, 1:] += delta
        self.x[MB, 1:] -= delta

    def heat(self, dt, heater_w, jacket_duty, chiller_duty, ambient):
        p = self.p
        qh = heater_w * dt if self.x[R, 0] > 1e-10 else 0.0
        self.x[R, 2] += qh
        self.heat_in += qh
        if self.x[R, 0] > 1e-10:
            delta = self.temperature(R) - self.temperature(U)
            conductance = jacket_duty * p["jacket_ua"]
            # Bound by equilibrium heat, ensuring passive transfer at very small inventory.
            equilibrium = delta * p["cp"] / (1 / self.x[R, 0] + 1 / self.x[U, 0])
            qj = math.copysign(min(abs(delta * conductance * dt), p["jacket_limit_w"] * dt, abs(equilibrium)), delta)
            self.x[R, 2] -= qj
            self.x[U, 2] += qj
        qc = min(chiller_duty * p["chiller_w"] * dt,
                 max(0.0, self.x[U, 2] - self.x[U, 0] * p["cp"] * p["coolant_target"]))
        self.x[U, 2] -= qc
        self.heat_out += qc
        ambient_total = 0.0
        for i in range(9):
            if self.x[i, 0] <= 1e-10:
                continue
            ua = p["ambient_ua"] * (0.5 if i in (MA, MB) else 1.0)
            # Exact homogeneous ambient relaxation, no negative-energy clipping.
            q = (self.x[i, 0] * p["cp"] * ambient - self.x[i, 2]) * (-math.expm1(-ua * dt / (self.x[i, 0] * p["cp"])))
            self.x[i, 2] += q
            ambient_total += q
            self.heat_absolute += abs(q)
        self.ambient_heat += ambient_total
        self.heat_absolute += qh + qc

    def residual(self):
        expected = self.initial + self.incoming - sum(self.outgoing.values())
        expected[2] += self.heat_in - self.heat_out + self.ambient_heat
        return (self.x.sum(axis=0) - expected)[:3]

    def summary(self):
        residual = self.residual()
        scale_mass = max(1.0, self.initial[0] + self.incoming[0])
        scale_energy = max(1.0, self.initial[2] + self.incoming[2] + self.heat_absolute)
        return {"residual_mass_kg": float(residual[0]), "residual_tracer_kg": float(residual[1]),
                "residual_energy_j": float(residual[2]), "relative_mass": float(abs(residual[0]) / scale_mass),
                "relative_tracer": float(abs(residual[1]) / scale_mass), "relative_energy": float(abs(residual[2]) / scale_energy),
                "initial": self.initial[:3].tolist(), "incoming": self.incoming[:3].tolist(),
                "outgoing": {k: v[:3].tolist() for k, v in self.outgoing.items()},
                "final_inventory": self.x[:, :3].sum(axis=0).tolist(), "heater_j": self.heat_in,
                "chiller_j": self.heat_out, "ambient_j": self.ambient_heat}

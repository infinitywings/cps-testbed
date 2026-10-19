"""Batchline components coupled through simultaneous thermal ports and finite custody.

Product packets retain the component convention: mass, B tracer mass, sensible J,
thermally qualified mass. The fourth component is a quality-history label, not a
conserved species. Only the first three enter the physical conservation residual.
"""
from __future__ import annotations
import copy
import json
import math
from pathlib import Path
import numpy as np

from sim.batchline.plant import BatchLine
from sim.batchline.physics import Inventory, A, B, MA, MB, R, U
from .downstream import Downstream

ROOT = Path(__file__).resolve().parents[2]


class CoupledInventory(Inventory):
    def __init__(self, line):
        super().__init__(line.p, line.options["ambient_c"])
        self.line = line
        # The shared utility replaces both private U501 inventories.
        self.x[U] = 0
        self.initial = self.x.sum(axis=0).copy()
        self.lineage = [dict() for _ in range(9)]
        self.last_product_lineage = {}

    def move(self, source, destination, mass):
        before = self.x[source, 0]
        packet = super().move(source, destination, mass)
        if packet[0] <= 0:
            return packet
        if source in (A, B) and destination in (MA, MB):
            moved = {f"{self.line.name}-{self.line.controller.batch_index:06d}": float(packet[0])}
        else:
            moved = {key: value * packet[0] / before for key, value in self.lineage[source].items()}
            for key, value in moved.items():
                self.lineage[source][key] -= value
            self.lineage[source] = {k: v for k, v in self.lineage[source].items() if v > 1e-12}
        if isinstance(destination, str):
            if destination == "product":
                self.last_product_lineage = moved
        else:
            for key, value in moved.items():
                self.lineage[destination][key] = self.lineage[destination].get(key, 0.0) + value
        return packet

    def refill(self, destination, mass, fraction, temperature):
        if mass > 0:
            self.line.owner.supply_requests.append((self.line, destination, mass, fraction, temperature))

    def heat(self, dt, heater_w, jacket_duty, chiller_duty, ambient):
        self.line.owner.heat_requests.append((self.line, heater_w, jacket_duty))
        # Physical ports are settled after every line has advanced the same interval.
        for i in range(9):
            if self.x[i, 0] <= 1e-10:
                continue
            ua = self.p["ambient_ua"] * (0.5 if i in (MA, MB) else 1.0)
            q = (self.x[i, 0] * self.p["cp"] * ambient - self.x[i, 2]) * (-math.expm1(-ua * dt / (self.x[i, 0] * self.p["cp"])))
            self.x[i, 2] += q
            self.ambient_heat += q
            self.heat_absolute += abs(q)


class CoupledLine(BatchLine):
    def __init__(self, owner, name, seed, options, overrides):
        self.owner, self.name = owner, name
        super().__init__(stage="S2", seed=seed, options=options, overrides=overrides)
        self.inv = CoupledInventory(self)
        self.measured = self._truth_sensors()
        self.filtered = self.measured.copy()

    def _truth_sensors(self):
        y = super()._truth_sensors()
        y["TIT501"] = self.owner.cold_temperature
        return y

    def _window(self, name):
        if name == "blocks":
            return self.owner.downstream.full or super()._window(name)
        if name == "stops":
            return self.name in self.owner.disabled_lines or super()._window(name)
        return super()._window(name)

    def _transport(self, u, dt):
        # A receiver can become full between PLC scans. This is a physical stop,
        # not permission to remove the item or overflow an invisible queue.
        if self.owner.downstream.full and self.transport == "leaving":
            return
        super()._transport(u, dt)

    def _product(self, packet, recipe, due=None, stream=False):
        if stream:
            raise ValueError("Whole-plant custody requires discrete S2 products")
        super()._product(packet, recipe, due, stream)
        record = {**self.products[-1], "line": self.name,
                  "batch_lineage_kg": self.inv.last_product_lineage.copy(), "due_s": due}
        self.owner.downstream.accept(packet, record, self.time + self.p["plant_dt"])

    def _log(self):
        # The coordinator records only after all physical ports are settled.
        pass


class WholePlant:
    def __init__(self, seed=0, config=None, overrides=None, options=None):
        self.spec = json.loads((ROOT / "configs/scenarios/plantwide_runtime_v1.json").read_text()) if config is None else copy.deepcopy(config)
        for group, values in (overrides or {}).items():
            if group not in self.spec or not isinstance(self.spec[group], dict):
                raise ValueError(f"Unknown override group {group}")
            for key, value in values.items():
                if key not in self.spec[group]:
                    raise ValueError(f"Unknown override {group}.{key}")
                self.spec[group][key] = value
        self.options = {"robot_stops": [], "disabled_lines": [], "saturation": False, "backend": "event-service", "noise_scale": 1.0, **(options or {})}
        if set(self.options) - {"robot_stops", "disabled_lines", "saturation", "backend", "noise_scale", "recipe_ids", "line_start_delays"}:
            raise ValueError("Unknown whole-plant options")
        if self.options["backend"] not in ("event-service", "external-robot"):
            raise ValueError("Unknown downstream backend")
        self.dt = float(self.spec["plant_dt_s"])
        self.tick = 0
        self.seed = int(seed)
        self.cp = 4186.0
        self.events, self.trace = [], []
        self.heat_requests, self.supply_requests = [], []
        self.disabled_lines = self.options["disabled_lines"]
        utility = self.spec["utilities"]
        self.hot_energy = utility["hot_mass_kg"] * self.cp * utility["hot_initial_c"]
        self.cold_energy = utility["cold_mass_kg"] * self.cp * utility["cold_initial_c"]
        self.water_mass = self.spec["water"]["initial_kg"]
        self.water_refilling = False
        self.incoming = np.zeros(4)
        self.heater_j = self.chiller_electric_j = self.rejected_heat_j = self.utility_ambient_j = 0.0
        self.downstream = Downstream(self.spec["downstream"], self.event)
        line_options = {"order_interval_s": self.spec["line_order_interval_s"], "saturation": self.options["saturation"], "noise_scale": self.options["noise_scale"]}
        if "recipe_ids" in self.options:
            line_options["recipe_ids"] = self.options["recipe_ids"]
        line_overrides = {**self.spec["line_overrides"], "plant_dt": self.dt}
        self.lines = [CoupledLine(self, name, seed * 10 + i, line_options, line_overrides) for i, name in enumerate(("A", "B"))]
        for line, delay in zip(self.lines, self.options.get("line_start_delays", [0, 0])):
            if delay:
                line.options["stops"] = [[0, delay]]
        self.initial = self.inventory().copy()
        self.maximum_residual = np.zeros(3)
        self.minimum_mass = 0.0
        self.last_states = {}
        self.branch_powers = {}
        self._log()

    @property
    def time(self):
        return self.tick * self.dt

    @property
    def hot_temperature(self):
        return self.hot_energy / (self.spec["utilities"]["hot_mass_kg"] * self.cp)

    @property
    def cold_temperature(self):
        return self.cold_energy / (self.spec["utilities"]["cold_mass_kg"] * self.cp)

    def event(self, kind, now, **fields):
        self.events.append({"event": kind, "time_s": now, **fields})

    def packet(self, mass, fraction, temperature):
        return np.array([mass, mass * fraction, mass * self.cp * temperature, 0.0])

    def _supply(self):
        cfg = self.spec["water"]
        if self.water_mass < cfg["refill_low_kg"]:
            self.water_refilling = True
        if self.water_mass >= cfg["refill_high_kg"]:
            self.water_refilling = False
        incoming = min(cfg["raw_supply_kg_s"] * self.dt, cfg["capacity_kg"] - self.water_mass) if self.water_refilling else 0.0
        self.water_mass += incoming
        self.incoming += self.packet(incoming, 0.0, cfg["temperature_c"])
        for destination in (A, B):
            requests = [r for r in self.supply_requests if r[1] == destination]
            total = sum(r[2] for r in requests)
            limit = min(self.water_mass, cfg["header_capacity_kg_s"] * self.dt) if destination == A else cfg["concentrate_capacity_kg_s"] * self.dt
            factor = min(1.0, limit / total) if total > 0 else 0.0
            for line, dest, requested, fraction, temperature in requests:
                packet = self.packet(requested * factor, fraction, temperature)
                line.inv.x[dest] += packet
                line.inv.incoming += packet
                if destination == A:
                    self.water_mass -= packet[0]
                else:
                    self.incoming += packet

    def _utilities(self):
        cfg, dt = self.spec["utilities"], self.dt
        hot, cold = self.hot_temperature, self.cold_temperature
        hot_requests, cold_requests = [], []
        for line, heating, cooling in self.heat_requests:
            mass = line.inv.x[R, 0]
            if mass < 1e-10:
                continue
            temperature = line.inv.temperature(R)
            qh = min(max(0.0, heating), cfg["hot_branch_limit_w"], max(0.0, hot - temperature) * cfg["hot_branch_ua_w_k"]) * dt
            qc = min(max(0.0, temperature - cold) * cfg["cold_branch_ua_w_k"] * cooling, cfg["cold_branch_limit_w"]) * dt
            qh = min(qh, max(0.0, hot - temperature) * self.cp / (1 / mass + 1 / cfg["hot_mass_kg"]))
            qc = min(qc, max(0.0, temperature - cold) * self.cp / (1 / mass + 1 / cfg["cold_mass_kg"]))
            hot_requests.append((line, qh, temperature))
            cold_requests.append((line, qc, temperature))
        qh_total, qc_total = sum(r[1] for r in hot_requests), sum(r[1] for r in cold_requests)
        hot_floor = max((r[2] for r in hot_requests if r[1] > 0), default=hot)
        cold_ceiling = min((r[2] for r in cold_requests if r[1] > 0), default=cold)
        hot_available = max(0.0, hot - hot_floor) * self.cp * cfg["hot_mass_kg"]
        cold_available = max(0.0, cold_ceiling - cold) * self.cp * cfg["cold_mass_kg"]
        hot_factor = (1.0 if qh_total <= hot_available else hot_available / qh_total) if qh_total else 0.0
        cold_factor = (1.0 if qc_total <= cold_available else cold_available / qc_total) if qc_total else 0.0
        for line, q, _ in hot_requests:
            q *= hot_factor
            line.inv.x[R, 2] += q
            line.inv.heat_in += q
            line.inv.heat_absolute += q
            self.hot_energy -= q
            self.branch_powers[line.name + "_heat_w"] = q / dt
        for line, q, _ in cold_requests:
            q *= cold_factor
            line.inv.x[R, 2] -= q
            line.inv.heat_out += q
            line.inv.heat_absolute += q
            self.cold_energy += q
            self.branch_powers[line.name + "_cool_w"] = q / dt
        heater = min(cfg["heater_w"] * dt, max(0.0, cfg["hot_mass_kg"] * self.cp * cfg["hot_target_c"] - self.hot_energy))
        removed = min(cfg["chiller_w"] * dt, max(0.0, self.cold_energy - cfg["cold_mass_kg"] * self.cp * cfg["cold_target_c"]))
        self.hot_energy += heater
        self.cold_energy -= removed
        self.heater_j += heater
        self.chiller_electric_j += removed / cfg["chiller_cop"]
        self.rejected_heat_j += removed + removed / cfg["chiller_cop"]
        for field, mass in (("hot_energy", cfg["hot_mass_kg"]), ("cold_energy", cfg["cold_mass_kg"])):
            energy = getattr(self, field)
            q = (mass * self.cp * 25.0 - energy) * (-math.expm1(-cfg["ambient_ua_w_k"] * dt / (mass * self.cp)))
            setattr(self, field, energy + q)
            self.utility_ambient_j += q

    def inventory(self):
        utility = self.spec["utilities"]
        water = self.packet(self.water_mass, 0.0, self.spec["water"]["temperature_c"])
        reservoirs = np.array([utility["hot_mass_kg"] + utility["cold_mass_kg"], 0.0, self.hot_energy + self.cold_energy, 0.0])
        return sum((line.inv.x.sum(axis=0) for line in self.lines), start=water + reservoirs + self.downstream.inventory())

    def balance(self):
        waste = sum((line.inv.outgoing["waste"] + line.inv.outgoing["spill"] for line in self.lines), start=np.zeros(4))
        output = waste + self.downstream.shipped + self.downstream.rejected
        ambient = self.utility_ambient_j + sum(line.inv.ambient_heat for line in self.lines)
        expected = self.initial + self.incoming - output
        expected[2] += self.heater_j + self.chiller_electric_j - self.rejected_heat_j + ambient
        residual = (self.inventory() - expected)[:3]
        scale = np.array([max(1.0, self.initial[0] + self.incoming[0]), max(1.0, self.initial[0] + self.incoming[0]), max(1.0, self.initial[2] + self.incoming[2] + self.heater_j + self.chiller_electric_j + self.rejected_heat_j + abs(ambient))])
        return {"residual": residual.tolist(), "relative": (abs(residual) / scale).tolist(), "initial": self.initial[:3].tolist(), "incoming": self.incoming[:3].tolist(), "outgoing": output[:3].tolist(), "inventory": self.inventory()[:3].tolist(), "heater_j": self.heater_j, "chiller_electric_j": self.chiller_electric_j, "rejected_heat_j": self.rejected_heat_j, "ambient_j": ambient}

    def step(self):
        self.heat_requests, self.supply_requests = [], []
        self.branch_powers = {line.name + suffix: 0.0 for line in self.lines for suffix in ("_heat_w", "_cool_w")}
        for line in self.lines:
            line.step()
        self._supply()
        self._utilities()
        stopped = any(start <= self.time < end for start, end in self.options["robot_stops"])
        if self.options["backend"] == "event-service":
            self.downstream.step_service(self.time, self.dt, stopped)
        self.tick += 1
        for line in self.lines:
            if abs(line.time - self.time) > 1e-9:
                raise RuntimeError("Clock divergence")
            self.minimum_mass = min(self.minimum_mass, float(line.inv.x[:, 0].min()))
        states = {"queue_full": self.downstream.full, "robot_stopped": stopped}
        for line in self.lines:
            states[line.name + "_buffer_wait"] = line.controller.b == "READY"
            states[line.name + "_mixer_wait"] = line.controller.a == "READY"
        for name, value in states.items():
            if value != self.last_states.get(name, False):
                self.event("state_change", self.time, signal=name, value=bool(value))
        self.last_states = states
        if self.tick % round(self.spec["logging"]["period_s"] / self.dt) == 0:
            self._log()

    def _log(self):
        balance = self.balance()
        self.maximum_residual = np.maximum(self.maximum_residual, abs(np.array(balance["residual"])))
        row = {"time_s": self.time, "hot_c": self.hot_temperature, "cold_c": self.cold_temperature,
               "water_kg": self.water_mass, "queue": len(self.downstream.queue), "active_job": self.downstream.active["id"] if self.downstream.active else None,
               "shipped_kg": float(self.downstream.shipped[0]), "rejected_kg": float(self.downstream.rejected[0]),
               "wip_kg": float(self.downstream.inventory()[0]), "relative_balance": balance["relative"], **self.branch_powers}
        for line in self.lines:
            c = line.controller
            row[line.name] = {"phases": [c.a, c.b, c.c], "reactor_c": line.inv.temperature(R), "inventory_kg": line.inv.x[:, 0].tolist(),
                              "orders": len(c.orders), "buffer_wait_scans": c.coverage["buffer_wait"], "blocked_scans": c.coverage["downstream_block"],
                              "produced_kg": line.stats["product_kg"], "measured": line.measured.copy(), "commands": c.commands.copy()}
        self.trace.append(row)

    def run(self, seconds):
        count = seconds / self.dt
        if abs(count - round(count)) > 1e-7 or count < 0:
            raise ValueError("Duration does not align to plant clock")
        for _ in range(round(count)):
            self.step()
        return self.summary()

    def summary(self):
        balance = self.balance()
        return {"seconds": self.time, "seed": self.seed, "backend": self.options["backend"], "shipped_kg": float(self.downstream.shipped[0]),
                "requested_containers": sum(line.stats["orders"] for line in self.lines),
                "nominal_demand_kg_h": len(self.lines) * .5 * 3600 / self.spec["line_order_interval_s"],
                "rejected_kg": float(self.downstream.rejected[0]), "queued_items": len(self.downstream.queue), "active_job": self.downstream.job_view(),
                "jobs_completed": len(self.downstream.completed), "custody_valid": self.downstream.custody_valid(), "balance": balance,
                "maximum_residual_sampled": self.maximum_residual.tolist(), "minimum_mass_kg": self.minimum_mass,
                "line_coverage": {line.name: dict(line.controller.coverage) for line in self.lines},
                "qualified_scope": "Coupled low-order thermal/material model; event-service output is not physical robot evidence."}

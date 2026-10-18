"""S1/S2 nominal hybrid simulation with independent clocks and physical accounting."""
from __future__ import annotations

import copy
import math
from collections import Counter

import numpy as np

from .control import Controller
from .physics import A, B, MA, MB, R, BUF, D, U, CAN, Inventory
from .spec import SENSORS, load_spec

PROFILES = {
    "nominal": {"ambient_c": 25.0, "order_interval_s": 60.0},
    "cool": {"ambient_c": 18.0, "order_interval_s": 60.0},
    "warm": {"ambient_c": 30.0, "order_interval_s": 60.0},
    "stop_resume": {"ambient_c": 25.0, "order_interval_s": 60.0, "stops": [[900.0, 1080.0], [4500.0, 4620.0]]},
    "downstream_block": {"ambient_c": 25.0, "order_interval_s": 60.0, "blocks": [[3600.0, 4800.0]]},
    "capacity": {"ambient_c": 25.0, "order_interval_s": 60.0, "saturation": True},
}


class BatchLine:
    def __init__(self, stage="S2", seed=0, profile="nominal", overrides=None, options=None):
        if stage not in ("S1", "S2") or profile not in PROFILES:
            raise ValueError("Unknown stage or profile")
        self.spec, self.p = load_spec(overrides=overrides)
        self.stage, self.seed, self.profile = stage, int(seed), profile
        self.options = {"noise_scale": 1.0, "ambient_amplitude_c": 1.0, **PROFILES[profile], **(options or {})}
        allowed = {"noise_scale", "ambient_amplitude_c", "ambient_c", "order_interval_s", "stops", "blocks", "saturation", "recipe_ids", "campaign_batches"}
        if set(self.options) - allowed:
            raise ValueError(f"Unknown options {set(self.options) - allowed}")
        if self.options["order_interval_s"] <= 0 or self.options["noise_scale"] < 0:
            raise ValueError("Invalid demand/noise")
        self.rng = np.random.default_rng(seed)
        self.wear = self.rng.uniform(0.95, 1.05, size=5)
        self.ambient_phase = float(self.rng.uniform(0, 2 * math.pi))
        recipes = [r for r in self.spec["recipes"] if r["id"] in self.options.get("recipe_ids", [r["id"] for r in self.spec["recipes"]])]
        if not recipes:
            raise ValueError("No selected recipes")
        self.inv = Inventory(self.p, self.options["ambient_c"])
        self.controller = Controller(self.p, recipes, self.options.get("campaign_batches", self.spec["campaign_batches"]))
        self.tick = 0
        self.scan_ticks = round(self.p["scan_dt"] / self.p["plant_dt"])
        self.log_ticks = round(self.p["log_dt"] / self.p["plant_dt"])
        self.actual = {f"FIT{k}": 0.0 for k in (101, 102, 201, 301, 401, 402)}
        self.heater_actual = self.true_hold = 0.0
        self.transport = "empty"
        self.transport_timer = 0.0
        self.products, self.events, self.trace, self.accounting = [], [], [], []
        self.stats = Counter()
        self.boundary_events = Counter()
        self.last_refill = [False, False]
        self.measured = self._truth_sensors()
        self.filtered = self.measured.copy()
        self.stream = np.zeros(4)
        self.stream_good = 0.0
        self.stream_recipe = None
        self.next_order = 0.0
        self.next_stream_log = 60.0
        self.max_residual = np.zeros(3)
        self.minimum_mass = 0.0
        self.completed_recipe_ids = Counter()
        self._log()

    @property
    def time(self):
        return self.tick * self.p["plant_dt"]

    def _truth_sensors(self):
        inv = self.inv
        y = {f"LIT{k}": float(m * 1000 / self.p["rho"]) for k, m in
             ((101, inv.x[A, 0]), (102, inv.x[B, 0]), (201, inv.x[MA, 0] + inv.x[MB, 0]),
              (301, inv.x[R, 0]), (401, inv.x[BUF, 0]), (402, inv.x[D, 0]))}
        y.update({"TIT301": inv.temperature(R), "TIT401": inv.temperature(BUF), "TIT501": inv.temperature(U)})
        y.update(self.actual)
        y.update(PE403=float(self.transport in ("present", "leaving")), WIT403=float(inv.x[CAN, 0]))
        return y

    def _sample(self):
        truth = self._truth_sensors()
        for tag, (_, _, lag) in SENSORS.items():
            alpha = 1.0 if lag == "instant" else -math.expm1(-self.p["scan_dt"] / self.p[lag])
            self.filtered[tag] += alpha * (truth[tag] - self.filtered[tag])
            noise = 0.0
            if tag.startswith("LIT"):
                noise = float(self.rng.normal(0, self.p["level_noise"]))
            elif tag.startswith("TIT"):
                noise = float(self.rng.normal(0, self.p["temp_noise"]))
            elif tag.startswith("FIT"):
                noise = float(self.rng.normal(0, self.p["flow_noise_rel"] * abs(truth[tag])))
            value = self.filtered[tag] + noise * self.options["noise_scale"]
            self.measured[tag] = max(0.0, value) if tag.startswith(("LIT", "FIT", "WIT")) else value

    def _window(self, name):
        return any(start <= self.time < end for start, end in self.options.get(name, []))

    def _quality(self, packet, recipe, container=False):
        mass = packet[0]
        if mass <= 1e-12 or recipe is None:
            return False
        ratio_ok = abs(packet[1] / mass - recipe["b_fraction"]) <= self.p["ratio_tolerance"]
        temp_ok = packet[2] / (mass * self.p["cp"]) <= self.p["ship_max_c"]
        treated = packet[3] >= mass * (1 - 1e-6)
        fill_ok = not container or abs(mass - recipe["bottle_kg"]) <= self.p["mass_tolerance"]
        return bool(ratio_ok and temp_ok and treated and fill_ok)

    def _product(self, packet, recipe, due=None, stream=False):
        mass = float(packet[0])
        if mass <= 0:
            return
        good = self._quality(packet, recipe, container=not stream)
        self.stats["product_kg"] += mass
        self.stats["good_kg" if good else "bad_kg"] += mass
        if stream:
            if self.stream_recipe != recipe["id"]:
                self._flush_stream()
            self.stream_recipe = recipe["id"]
            self.stream += packet
            self.stream_good += mass if good else 0.0
        else:
            self.stats["bottles"] += 1
            self.stats["good_bottles" if good else "bad_bottles"] += 1
            self.completed_recipe_ids[recipe["id"]] += 1
            completed_at = self.time + self.p["plant_dt"]
            self.products.append({"time_s": completed_at, "recipe": recipe["id"], "mass_kg": mass,
                                  "b_fraction": float(packet[1] / mass), "temperature_c": float(packet[2] / (mass * self.p["cp"])),
                                  "treated_fraction": float(packet[3] / mass), "good": good, "good_kg": mass if good else 0.0,
                                  "delay_s": max(0.0, completed_at - due) if due is not None else None})

    def _flush_stream(self):
        if self.stream[0] > 0:
            packet, mass = self.stream, float(self.stream[0])
            self.products.append({"time_s": self.time, "recipe": self.stream_recipe, "mass_kg": mass,
                                  "b_fraction": float(packet[1] / mass), "temperature_c": float(packet[2] / (mass * self.p["cp"])),
                                  "treated_fraction": float(packet[3] / mass), "good_kg": self.stream_good, "stream": True})
            self.completed_recipe_ids[self.stream_recipe] += 1
        self.stream = np.zeros(4)
        self.stream_good = 0.0

    def _transport(self, u, dt):
        if self.transport == "empty" and u["M403"] and u["STOP403"]:
            self.transport = "entering"
            self.transport_timer = 0.0
        if self.transport == "present" and u["M403"] and not u["STOP403"]:
            self.transport = "leaving"
            self.transport_timer = 0.0
        if self.transport in ("entering", "leaving") and u["M403"]:
            self.transport_timer += dt
            if self.transport_timer >= self.p["transport_s"] - 1e-9:
                if self.transport == "entering":
                    self.transport = "present"
                    self.events.append({"time_s": self.time + dt, "event": "container_arrived"})
                else:
                    packet = self.inv.move(CAN, "product", self.inv.x[CAN, 0])
                    self._product(packet, self.controller.recipe_container, self.controller.active_due)
                    self.transport = "empty"
                    self.events.append({"time_s": self.time + dt, "event": "container_released"})

    def step(self):
        p, inv, c = self.p, self.inv, self.controller
        dt = p["plant_dt"]
        stopped, blocked = self._window("stops"), self._window("blocks")
        saturation = self.options.get("saturation", False)
        if self.tick % self.scan_ticks == 0:
            self._sample()
            if self.stage == "S2" and not saturation:
                while self.time + 1e-9 >= self.next_order:
                    c.orders.append(self.next_order)
                    self.stats["orders"] += 1
                    self.next_order += self.options["order_interval_s"]
            c.scan(self.measured, self.time, self.stage, stopped, blocked, saturation)
        u = c.commands
        for j, destination in enumerate((A, B)):
            active = u[f"XV10{j+1}"] > 0
            if active and not self.last_refill[j]:
                self.boundary_events[f"refill_{j}"] += 1
                self.events.append({"time_s": self.time, "event": "refill_started", "feed": j})
            self.last_refill[j] = active
            inv.refill(destination, p["refill_rate"] * dt * active, j, self.options["ambient_c"])
        for j, source, dest in ((0, A, MA), (1, B, MB)):
            packet = inv.move(source, dest, u[f"P10{j+1}"] * p["feed_max_rate"] * self.wear[j] * dt)
            self.actual[f"FIT10{j+1}"] = float(packet[0] / dt)
        inv.equalize_mixer()
        inv.mix(u["AG201"] * p["mix_exchange"], dt)
        packet = inv.move(MB, R, u["P201"] * p["transfer_rate"] * self.wear[2] * dt)
        inv.equalize_mixer()
        self.actual["FIT201"] = float(packet[0] / dt)
        if packet[0] > 0:
            inv.x[R, 3] = 0.0
            self.true_hold = 0.0
        packet = inv.move(R, BUF, u["P301"] * p["transfer_rate"] * self.wear[3] * dt)
        self.actual["FIT301"] = float(packet[0] / dt)
        if self.stage == "S2":
            packet = inv.move(BUF, D, u["P401"] * p["dose_supply_rate"] * self.wear[4] * dt)
            self.actual["FIT401"] = float(packet[0] / dt)
            nozzle = u["XV402"] * p["nozzle_rate"] * math.sqrt(max(0.0, inv.x[D, 0] / p["dose_target"]))
            packet = inv.move(D, CAN if self.transport == "present" else "spill", nozzle * dt)
            self.actual["FIT402"] = float(packet[0] / dt)
            self._transport(u, dt)
        else:
            recipe = c.recipe_buffer or c.recipes[0]
            requested = (p["transfer_rate"] if saturation else recipe["bottle_kg"] / self.options["order_interval_s"]) * dt
            served = requested if not stopped and not blocked and c.recipe_buffer else 0.0
            packet = inv.move(BUF, "product", served)
            self._product(packet, recipe, stream=True)
            self.stats["unserved_demand_kg"] += max(0, requested - packet[0]) if not saturation else 0
        for valve, indices in (("DV201", (MA, MB)), ("DV301", (R,)), ("DV401", (BUF,)), ("DV402", (D,))):
            for i in indices:
                inv.move(i, "waste", u[valve] * p["drain_rate"] * dt)
        self.heater_actual += (u["H301"] * p["heater_w"] - self.heater_actual) * (-math.expm1(-dt / p["heater_tau"]))
        unsafe_heater = inv.x[R, 0] < p["heater_low"] or inv.temperature(R) >= p["heater_high_c"]
        if unsafe_heater or stopped:
            if u["H301"] > 1e-9:
                self.stats["heater_protection_s"] += dt
            self.heater_actual = 0.0
        ambient = self.options["ambient_c"] + self.options["ambient_amplitude_c"] * math.sin(self.ambient_phase + 2 * math.pi * self.time / 14400)
        inv.heat(dt, self.heater_actual, u["P501"], u["C501"], ambient)
        if c.recipe_b and c.b in ("HEAT", "HOLD") and not stopped:
            eligible = abs(inv.temperature(R) - c.recipe_b["heat_c"]) <= p["thermal_band"]
            self.true_hold = self.true_hold + dt if eligible else 0.0
            if self.true_hold >= c.recipe_b["hold_s"]:
                inv.x[R, 3] = inv.x[R, 0]
        elif stopped:
            self.true_hold = 0.0
        for i, capacity in ((A, p["feed_capacity"]), (B, p["feed_capacity"]), (R, p["reactor_capacity"]),
                            (BUF, p["buffer_capacity"]), (D, p["dose_capacity"]), (CAN, p["container_capacity"]),
                            (MA, p["mix_capacity"] / 2), (MB, p["mix_capacity"] / 2)):
            inv.move(i, "spill", max(0.0, inv.x[i, 0] - capacity))
        self.minimum_mass = min(self.minimum_mass, float(inv.x[:, 0].min()))
        self.tick += 1
        if self.tick % self.log_ticks == 0:
            self.max_residual = np.maximum(self.max_residual, np.abs(inv.residual()))
            self._log()
        if self.stage == "S1" and self.time >= self.next_stream_log:
            self._flush_stream()
            self.next_stream_log += 60.0

    def _log(self):
        inv, c = self.inv, self.controller
        row = {"time_s": self.time, "command_issued_s": c.time, **{k: float(v) for k, v in self.measured.items()},
               "phase_a": c.a, "phase_b": c.b, "phase_c": c.c,
               "recipe_a": c.recipe_a["id"] if c.recipe_a else "", "recipe_b": c.recipe_b["id"] if c.recipe_b else "",
               "buffer_recipe": c.recipe_buffer["id"] if c.recipe_buffer else "",
               "actual_heater_w": self.heater_actual, "true_r_mass": float(inv.x[R, 0]), "true_r_temperature": inv.temperature(R),
               "true_u_temperature": inv.temperature(U), "true_m_spread": abs(inv.fraction(MA) - inv.fraction(MB)),
               "good_kg": float(self.stats["good_kg"]), "product_kg": float(self.stats["product_kg"]),
               "queue": len(c.orders), **{f"request_{k}": float(v) for k, v in c.commands.items()},
               **{f"actual_{k}": float(v) for k, v in self.actual.items()}}
        self.trace.append(row)
        if abs(self.time / 60 - round(self.time / 60)) < 1e-8:
            totals = inv.x.sum(axis=0)
            ledger = {"time_s": self.time, "heater_j": inv.heat_in, "chiller_j": inv.heat_out, "ambient_j": inv.ambient_heat}
            for label, values in (("inventory", totals), ("incoming", inv.incoming), *inv.outgoing.items()):
                for component, value in zip(("mass_kg", "tracer_kg", "energy_j"), values[:3]):
                    ledger[f"{label}_{component}"] = float(value)
            self.accounting.append(ledger)

    def run(self, seconds):
        ticks = seconds / self.p["plant_dt"]
        if abs(ticks - round(ticks)) > 1e-7 or seconds < 0:
            raise ValueError("Duration must align to plant clock")
        for _ in range(round(ticks)):
            self.step()
        return self.summary()

    def snapshot(self):
        """Trusted in-process state; includes PLC, noise RNG, queues and ledgers."""
        return copy.deepcopy(self.__dict__)

    def restore(self, state):
        self.__dict__ = copy.deepcopy(state)

    def summary(self):
        balance = self.inv.summary()
        first = next((r["time_s"] for r in self.trace if r["good_kg"] > 0), None)
        result = {"stage": self.stage, "seed": self.seed, "profile": self.profile, "seconds": self.time,
                  "stats": dict(self.stats), "balance": balance, "max_residual_absolute": self.max_residual.tolist(),
                  "minimum_mass_kg": self.minimum_mass, "coverage": dict(self.controller.coverage),
                  "boundary_events": dict(self.boundary_events), "delivered_recipes": dict(self.completed_recipe_ids),
                  "queued_orders": len(self.controller.orders), "active_order": self.controller.active_due if self.controller.c != "WAIT" else None,
                  "first_good_output_s": first, "good_kg_per_hour_including_startup": self.stats["good_kg"] / max(self.time / 3600, 1e-12),
                  "final_phases": [self.controller.a, self.controller.b, self.controller.c],
                  "final_inventory_kg": self.inv.x[:, 0].tolist()}
        result["checks"] = {"conservation": balance["relative_mass"] <= 1e-6 and balance["relative_tracer"] <= 1e-6 and balance["relative_energy"] <= 1e-3,
                            "nonnegative": self.minimum_mass >= -1e-10,
                            "no_spill": bool(self.inv.outgoing["spill"][0] < 1e-9),
                            "no_heater_protection": self.stats["heater_protection_s"] == 0,
                            "produced_good": self.stats["good_kg"] > 0,
                            "all_product_good": self.stats["bad_kg"] < 1e-8}
        return result

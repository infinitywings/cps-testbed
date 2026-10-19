"""Finite CIP water/heat/waste, persistent film and guarded equipment leases."""
from __future__ import annotations
from collections import deque
import copy
import json
import math
import numpy as np

from sim.batchline.control import Controller
from sim.batchline.physics import A, B, MA, MB, R
from .plant import WholePlant, CoupledInventory, ROOT


class CIPInventory(CoupledInventory):
    def move(self, source, destination, mass):
        cip = self.line.owner.cip
        if destination == "waste":
            mass = min(mass, cip.free_waste_capacity())
        packet = super().move(source, destination, mass)
        if destination == "waste":
            cip.waste += packet
        return packet


class CIPController(Controller):
    def __init__(self, old, line):
        self.__dict__ = copy.deepcopy(old.__dict__)
        self.line = line

    def clean_key(self, machine):
        return f"{self.line.name}:{machine}:{self.batch_index if machine == 'a' else self.transfer_batch}"

    def change(self, machine, state):
        manager = self.line.owner.cip
        key = self.clean_key(machine) if machine in ("a", "b") else None
        if machine in ("a", "b") and getattr(self, machine) == "CLEAN" and state == "IDLE" and key not in manager.done:
            manager.request(self.line, machine, key)
            return
        super().change(machine, state)
        if machine in ("a", "b") and state == "CLEAN":
            manager.request(self.line, machine, key)

    def scan(self, *args, **kwargs):
        commands = super().scan(*args, **kwargs)
        for machine, drain in (("a", "DV201"), ("b", "DV301")):
            if getattr(self, machine) == "CLEAN" and self.clean_key(machine) not in self.line.owner.cip.done:
                commands[drain] = 0.0
        active = self.line.owner.cip.active
        if active and active["line"] is self.line and active["machine"] == "a" and active["phase"] in ("CIRCULATE", "RINSE"):
            commands["AG201"] = 1.0
        self.commands = commands
        return commands


class CIPManager:
    def __init__(self, plant, spec, options):
        self.plant, self.spec, self.options = plant, spec, options
        self.queue, self.known, self.done, self.failed = deque(), set(), set(), set()
        self.active = None
        self.cycles = []
        self.waste = np.zeros(4)
        self.external_waste = np.zeros(4)
        self.water_in_kg = self.recovered_kg = self.replacement_fresh_kg = 0.0
        self.heat_j = self.waste_full_s = 0.0
        self.films, self.film_lineage = {}, {}
        for line in plant.lines:
            line.inv.outgoing["film_exchange"] = np.zeros(4)
            for machine in ("a", "b"):
                target = (line.name, machine)
                self.films[target] = plant.packet(spec["film_mass_kg"], 0, 25)
                self.film_lineage[target] = {"boundary:initial-film-water": spec["film_mass_kg"]}

    def indices(self, machine):
        return (MA, MB) if machine == "a" else (R,)

    def request(self, line, machine, key):
        if key in self.known:
            return
        self.known.add(key)
        task = {"id": key, "line": line, "machine": machine, "phase": "FILL", "requested_at": self.plant.time, "timer": 0.0}
        self.queue.append(task)
        self.plant.event("cip_requested", self.plant.time, cycle_id=key, line=line.name, machine=machine)

    def start_next(self):
        if self.active is None and self.queue:
            self.active = self.queue.popleft()
            self.active["started_at"] = self.plant.time
            self.plant.event("cip_started", self.plant.time, cycle_id=self.active["id"], line=self.active["line"].name, machine=self.active["machine"])

    def free_waste_capacity(self):
        return max(0.0, self.spec["waste_capacity_kg"] - self.waste[0])

    def liquid(self, task):
        return task["line"].inv.x[list(self.indices(task["machine"]))].sum(axis=0)

    def measurement(self, task):
        x = self.liquid(task)
        return {"mass_kg": float(x[0]), "temperature_c": float(x[2] / (x[0] * self.plant.cp)) if x[0] > 1e-10 else 25.0,
                "outlet_B_fraction": float(x[1] / x[0]) if x[0] > 1e-10 else 0.0}

    def water_requests(self):
        self.start_next()
        task = self.active
        if task is None or task["phase"] not in ("FILL", "RINSE_FILL"):
            return []
        amount = min(self.spec["fill_rate_kg_s"] * self.plant.dt, max(0.0, self.spec["charge_kg"] - self.liquid(task)[0]))
        indices = self.indices(task["machine"])
        return [(task["line"], i, amount / len(indices), 0.0, self.plant.spec["water"]["temperature_c"]) for i in indices]

    def heat_port(self):
        task = self.active
        if task is None or task["phase"] not in ("HEAT", "CIRCULATE"):
            return None
        error = self.spec["heat_target_c"] - self.measurement(task)["temperature_c"]
        requested = min(self.spec["heater_limit_w"], max(0.0, 500.0 * error))
        return (task["line"], self.indices(task["machine"]), requested, 0.0, "CIP", self.spec["heat_ua_w_k"])

    def _phase(self, phase):
        task = self.active
        self.plant.event("cip_phase", self.plant.time, cycle_id=task["id"], old=task["phase"], new=phase)
        task["phase"], task["timer"] = phase, 0.0

    def _finish(self, success):
        task = self.active
        film = self.films[(task["line"].name, task["machine"])]
        result = {k: v for k, v in task.items() if k != "line"}
        result.update(line=task["line"].name, completed_at=self.plant.time, control_success=success,
                      true_film_B_fraction=float(film[1] / film[0]),
                      true_clean=bool(film[1] / film[0] <= self.spec["film_clean_fraction_limit"]))
        self.cycles.append(result)
        (self.done if success else self.failed).add(task["id"])
        self.plant.event("cip_complete" if success else "cip_failed", self.plant.time, **result)
        self.active = None

    def _exchange(self, line, machine, rate, dt=None):
        dt = self.plant.dt if dt is None else dt
        indices = self.indices(machine)
        fluid = line.inv.x[list(indices)].sum(axis=0)
        film = self.films[(line.name, machine)]
        mass, film_mass = fluid[0], film[0]
        if mass <= 1e-10:
            return
        amount = mass * film_mass / (mass + film_mass) * (-math.expm1(-rate * (1 / mass + 1 / film_mass) * dt))
        incoming = film * (amount / film_mass)
        outgoing = fluid * (amount / mass)
        tags = self.film_lineage[(line.name, machine)]
        imported_tags = {key: value * amount / film_mass for key, value in tags.items()}
        for key, value in imported_tags.items(): tags[key] -= value
        for i in indices:
            fraction = line.inv.x[i, 0] / mass
            exported_tags = {key: value * amount / mass for key, value in line.inv.lineage[i].items()}
            for key, value in exported_tags.items():
                line.inv.lineage[i][key] -= value
                tags[key] = tags.get(key, 0.0) + value
            for key, value in imported_tags.items(): line.inv.lineage[i][key] = line.inv.lineage[i].get(key, 0.0) + value * fraction
            line.inv.x[i] += incoming * fraction - line.inv.x[i] * (amount / mass)
        film += outgoing - incoming
        line.inv.incoming += incoming
        line.inv.outgoing["film_exchange"] += outgoing
        # Thin-film heat conduction is distinct from material exchange/removal.
        liquid_energy = sum(line.inv.x[i,2] for i in indices)
        cm, cf = mass * self.plant.cp, film_mass * self.plant.cp
        q = (liquid_energy/cm - film[2]/cf) * cm*cf/(cm+cf) * (-math.expm1(-self.spec["film_thermal_ua_w_k"]*(1/cm+1/cf)*dt))
        film[2] += q
        for i in indices: line.inv.x[i,2] -= q * line.inv.x[i,0]/mass
        if q >= 0: line.inv.heat_out += q
        else: line.inv.heat_in -= q
        line.inv.heat_absolute += abs(q)
        self.film_lineage[(line.name,machine)] = {k:v for k,v in tags.items() if v > 1e-14}
        for i in indices: line.inv.lineage[i] = {k:v for k,v in line.inv.lineage[i].items() if v > 1e-14}

    def after_step(self, dt=None):
        p, cfg, dt = self.plant, self.spec, self.plant.dt if dt is None else dt
        for line in p.lines:
            for machine in ("a", "b"):
                cleaning = self.active and self.active["line"] is line and self.active["machine"] == machine and self.active["phase"] in ("CIRCULATE", "RINSE")
                self._exchange(line, machine, cfg["cleaning_exchange_kg_s"] if cleaning else cfg["production_exchange_kg_s"], dt=dt)
            film = self.films[(line.name, "b")]
            recipe = line.controller.recipe_b
            if recipe and line.controller.b in ("HEAT", "HOLD") and line.true_hold >= recipe["hold_s"]:
                if abs(film[2] / (film[0] * p.cp) - recipe["heat_c"]) <= line.p["thermal_band"]:
                    film[3] = film[0]
        task = self.active
        if task:
            measured = self.measurement(task)
            if p.time - task["started_at"] >= cfg["cycle_timeout_s"]:
                self._finish(False)
            elif task["phase"] in ("FILL", "RINSE_FILL"):
                if measured["mass_kg"] >= cfg["charge_kg"] - 1e-8:
                    self._phase("HEAT" if task["phase"] == "FILL" else "RINSE")
            elif task["phase"] == "HEAT":
                if abs(measured["temperature_c"] - cfg["heat_target_c"]) <= cfg["heat_band_k"]:
                    self._phase("CIRCULATE")
            elif task["phase"] == "CIRCULATE":
                task["timer"] = task["timer"] + dt if abs(measured["temperature_c"] - cfg["heat_target_c"]) <= cfg["heat_band_k"] else 0.0
                if task["timer"] >= cfg["circulation_s"]:
                    self._phase("DRAIN")
            elif task["phase"] == "RINSE":
                task["timer"] += dt
                if task["timer"] >= cfg["rinse_s"] and measured["outlet_B_fraction"] <= cfg["outlet_fraction_limit"]:
                    self._phase("FINAL_DRAIN")
            elif task["phase"] in ("DRAIN", "FINAL_DRAIN"):
                for i in self.indices(task["machine"]):
                    task["line"].inv.move(i, "waste", cfg["drain_rate_kg_s"] * dt / len(self.indices(task["machine"])))
                if self.liquid(task)[0] < 1e-10:
                    if task["phase"] == "DRAIN": self._phase("RINSE_FILL")
                    else: self._finish(True)
        if self.free_waste_capacity() < 1e-8: self.waste_full_s += dt
        closed = any(start <= p.time < end for start, end in self.options.get("waste_closed", []))
        if self.waste[0] > 0 and not closed:
            fraction = min(1.0, cfg["waste_discharge_kg_s"] * dt / self.waste[0])
            packet = self.waste * fraction
            self.waste -= packet
            self.external_waste += packet

    def inventory(self):
        return self.waste + sum(self.films.values(), start=np.zeros(4))

    def physical_state(self):
        return {"waste": self.waste.tolist(), "external_waste": self.external_waste.tolist(),
                "films": {":".join(key): value.tolist() for key, value in self.films.items()},
                "hot_tracer_kg": self.plant.hot_tracer, "cold_tracer_kg": self.plant.cold_tracer}

    def telemetry(self):
        active = self.active
        return {"active_cycle": active["id"] if active else None, "phase": active["phase"] if active else "IDLE",
                "waiting": len(self.queue), "completed": len(self.done), "failed": len(self.failed), "water_in_kg": self.water_in_kg,
                "waste_kg": float(self.waste[0]), "heat_j": self.heat_j, "recovered_kg": self.recovered_kg,
                "measurement": self.measurement(active) if active else None}


class CIPPlant(WholePlant):
    def __init__(self, *args, cip_overrides=None, cip_options=None, **kwargs):
        self.cip = None
        self.hot_tracer = self.cold_tracer = 0.0
        super().__init__(*args, **kwargs)
        spec = json.loads((ROOT / "configs/scenarios/plantwide_cip_v1.json").read_text())
        for key, value in (cip_overrides or {}).items():
            if key not in spec or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError("Invalid CIP override")
            spec[key] = value
        self.cip = CIPManager(self, spec, cip_options or {})
        for line in self.lines:
            line.inv = CIPInventory(line)
            line.inv.outgoing["film_exchange"] = np.zeros(4)
            line.controller = CIPController(line.controller, line)
        self.initial = self.inventory().copy()
        self.trace.clear()
        self._record()

    def _log(self):
        if self.cip is None:
            super()._log()

    def _record(self):
        super()._log()
        self.trace[-1]["cip"] = self.cip.telemetry()

    def _replace_utility(self, kind, packet, from_waste):
        mass = self.spec["utilities"][kind + "_mass_kg"]
        amount = packet[0]
        old = np.array([amount, getattr(self, kind + "_tracer") * amount / mass,
                        getattr(self, kind + "_energy") * amount / mass, 0.0])
        if from_waste:
            self.cip.waste -= packet
            self.cip.recovered_kg += amount
        else:
            self.water_mass -= amount
            self.cip.replacement_fresh_kg += amount
        self.cip.waste += old
        setattr(self, kind + "_energy", getattr(self, kind + "_energy") + packet[2] - old[2])
        setattr(self, kind + "_tracer", getattr(self, kind + "_tracer") + packet[1] - old[1])

    def _supply(self):
        cfg, dt = self.spec["water"], self.dt
        if self.water_mass < cfg["refill_low_kg"]: self.water_refilling = True
        if self.water_mass >= cfg["refill_high_kg"]: self.water_refilling = False
        amount = min(cfg["raw_supply_kg_s"] * dt, cfg["capacity_kg"] - self.water_mass) if self.water_refilling else 0.0
        self.water_mass += amount
        self.incoming += self.packet(amount, 0, cfg["temperature_c"])
        requests = self.supply_requests + self.cip.water_requests()
        utility_requests = []
        for kind in ("hot", "cold"):
            requested = self.cip.spec["utility_replacement_kg_s_each"] * dt
            if self.cip.waste[0] >= requested > 0 and self.cip.waste[1] / self.cip.waste[0] <= self.cip.spec["recovery_fraction_limit"]:
                self._replace_utility(kind, self.cip.waste * (requested / self.cip.waste[0]), True)
            else:
                utility_requests.append((kind, min(requested, self.cip.free_waste_capacity() / 2)))
        water_requests = [r for r in requests if r[1] != B]
        total = sum(r[2] for r in water_requests) + sum(r[1] for r in utility_requests)
        factor = min(1, min(self.water_mass, cfg["header_capacity_kg_s"] * dt) / total) if total else 0
        concentrate = sum(r[2] for r in requests if r[1] == B)
        b_factor = min(1, cfg["concentrate_capacity_kg_s"] * dt / concentrate) if concentrate else 0
        for line, dest, requested, fraction, temperature in requests:
            packet = self.packet(requested * (b_factor if dest == B else factor), fraction, temperature)
            line.inv.x[dest] += packet
            line.inv.incoming += packet
            if dest == B: self.incoming += packet
            else: self.water_mass -= packet[0]
            if dest not in (A, B):
                key = "cip-water:" + self.cip.active["id"]
                line.inv.lineage[dest][key] = line.inv.lineage[dest].get(key, 0) + packet[0]
                self.cip.water_in_kg += packet[0]
        for kind, requested in utility_requests:
            self._replace_utility(kind, self.packet(requested * factor, 0, cfg["temperature_c"]), False)

    def _utilities(self):
        cfg, dt = self.spec["utilities"], self.dt
        ports = [(line, (R,), heating, cooling, line.name, cfg["hot_branch_ua_w_k"]) for line, heating, cooling in self.heat_requests]
        extra = self.cip.heat_port()
        if extra: ports.append(extra)
        hot, cold = self.hot_temperature, self.cold_temperature
        requests = []
        for line, indices, heat, cool, label, ua in ports:
            total = line.inv.x[list(indices)].sum(axis=0)
            mass = total[0]
            if mass <= 1e-10: continue
            temperature = total[2] / (mass * self.cp)
            qh = min(heat, cfg["hot_branch_limit_w"], max(0, hot - temperature) * ua) * dt
            qc = min(max(0, temperature - cold) * cfg["cold_branch_ua_w_k"] * cool, cfg["cold_branch_limit_w"]) * dt
            qh = min(qh, max(0, hot - temperature) * self.cp / (1/mass + 1/cfg["hot_mass_kg"]))
            qc = min(qc, max(0, temperature - cold) * self.cp / (1/mass + 1/cfg["cold_mass_kg"]))
            requests.append((line, indices, mass, temperature, qh, qc, label))
        hsum, csum = sum(r[4] for r in requests), sum(r[5] for r in requests)
        havail = max(0, hot - max((r[3] for r in requests if r[4] > 0), default=hot)) * self.cp * cfg["hot_mass_kg"]
        cavail = max(0, min((r[3] for r in requests if r[5] > 0), default=cold) - cold) * self.cp * cfg["cold_mass_kg"]
        hf = (1 if hsum <= havail else havail / hsum) if hsum else 0
        cf = (1 if csum <= cavail else cavail / csum) if csum else 0
        for line, indices, mass, _, qh, qc, label in requests:
            qh *= hf; qc *= cf
            for i in indices: line.inv.x[i,2] += (qh - qc) * line.inv.x[i,0] / mass
            line.inv.heat_in += qh; line.inv.heat_out += qc; line.inv.heat_absolute += qh + qc
            self.hot_energy -= qh; self.cold_energy += qc
            self.branch_powers[label + "_heat_w"] = qh / dt
            self.branch_powers[label + "_cool_w"] = qc / dt
            if label == "CIP": self.cip.heat_j += qh
        heat = min(cfg["heater_w"] * dt, max(0, cfg["hot_mass_kg"] * self.cp * cfg["hot_target_c"] - self.hot_energy))
        removed = min(cfg["chiller_w"] * dt, max(0, self.cold_energy - cfg["cold_mass_kg"] * self.cp * cfg["cold_target_c"]))
        self.hot_energy += heat; self.cold_energy -= removed
        self.heater_j += heat; self.chiller_electric_j += removed / cfg["chiller_cop"]; self.rejected_heat_j += removed * (1 + 1/cfg["chiller_cop"])
        for kind in ("hot", "cold"):
            mass = cfg[kind + "_mass_kg"]; energy = getattr(self, kind + "_energy")
            q = (mass * self.cp * 25 - energy) * (-math.expm1(-cfg["ambient_ua_w_k"] * dt / (mass * self.cp)))
            setattr(self, kind + "_energy", energy + q); self.utility_ambient_j += q

    def inventory(self):
        base = super().inventory()
        if self.cip:
            base += self.cip.inventory()
            base[1] += self.hot_tracer + self.cold_tracer
        return base

    def balance(self):
        if self.cip is None: return super().balance()
        output = sum((line.inv.outgoing["spill"] for line in self.lines), start=self.cip.external_waste.copy()) + self.downstream.shipped + self.downstream.rejected
        ambient = self.utility_ambient_j + sum(line.inv.ambient_heat for line in self.lines)
        expected = self.initial + self.incoming - output
        expected[2] += self.heater_j + self.chiller_electric_j - self.rejected_heat_j + ambient
        residual = (self.inventory() - expected)[:3]
        scale = np.array([max(1, self.initial[0]+self.incoming[0]), max(1,self.initial[0]+self.incoming[0]), max(1,self.initial[2]+self.incoming[2]+self.heater_j+self.chiller_electric_j+self.rejected_heat_j+abs(ambient))])
        return {"residual":residual.tolist(),"relative":(abs(residual)/scale).tolist(),"initial":self.initial[:3].tolist(),"incoming":self.incoming[:3].tolist(),"outgoing":output[:3].tolist(),"inventory":self.inventory()[:3].tolist(),"heater_j":self.heater_j,"chiller_electric_j":self.chiller_electric_j,"rejected_heat_j":self.rejected_heat_j,"ambient_j":ambient}

    def step(self):
        super().step()
        self.cip.after_step()
        if self.tick % round(self.spec["logging"]["period_s"] / self.dt) == 0: self._record()

    def summary(self):
        result = super().summary()
        result["cip"] = {**self.cip.telemetry(), "false_clean_completions":sum(c["control_success"] and not c["true_clean"] for c in self.cip.cycles),
                         "waste_full_s":self.cip.waste_full_s,"fresh_utility_replacement_kg":self.cip.replacement_fresh_kg}
        result["qualified_scope"] = "Finite-water/heat/waste CIP and persistent liquid-film proxy; event service is not physical robot evidence."
        return result

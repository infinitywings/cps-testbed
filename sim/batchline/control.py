"""Virtual scan PLCs. This module cannot access plant truth or evaluator state."""
from __future__ import annotations

from collections import Counter, deque
from .spec import COMMANDS


def clip(x, low=0.0, high=1.0):
    return max(low, min(high, x))


class Controller:
    def __init__(self, p, recipes, campaign_batches=2):
        self.p, self.recipes, self.campaign_batches = p, recipes, campaign_batches
        self.a = self.b = "IDLE"
        self.c = "WAIT"
        self.recipe_a = self.recipe_b = self.recipe_buffer = None
        self.recipe_container = None
        self.batch_index = 0
        self.dosed = [0.0, 0.0]
        self.flow_i = [0.0, 0.0]
        self.heat_i = self.level_i = 0.0
        self.mix_timer = self.hold_timer = self.fill_timer = 0.0
        self.refilling = [False, False]
        self.orders = deque()
        self.active_due = None
        self.transitions = []
        self.coverage = Counter()
        self.commands = {k: 0.0 for k in COMMANDS}
        self.time = 0.0
        self.transfer_batch = 0

    def change(self, machine, state):
        old = getattr(self, machine)
        if old != state:
            self.transitions.append({"time_s": self.time, "machine": machine, "from": old, "to": state})
            setattr(self, machine, state)

    def scan(self, y, time, stage, stopped=False, blocked=False, saturation=False):
        self.time = time
        p, dt = self.p, self.p["scan_dt"]
        y = {tag: value * p["rho"] / 1000 if tag.startswith("LIT") else value for tag, value in y.items()}
        u = {k: 0.0 for k in COMMANDS}
        u["C501"] = clip((y["TIT501"] - p["coolant_target"]) * 0.5)
        for j, key in enumerate(("LIT101", "LIT102")):
            if y[key] < p["refill_low"]:
                self.refilling[j] = True
            if y[key] >= p["refill_high"]:
                self.refilling[j] = False
            u[f"XV10{j+1}"] = float(self.refilling[j])
        for j, tag in enumerate(("FIT101", "FIT102")):
            self.dosed[j] += max(0.0, y[tag]) * dt
        if stopped:
            self.hold_timer = 0.0
            self.coverage["operator_stop"] += 1
            self.commands = u
            return u
        self.coverage[f"A:{self.a}"] += 1
        self.coverage[f"B:{self.b}"] += 1
        self.coverage[f"C:{self.c}"] += 1
        if blocked:
            self.coverage["downstream_block"] += 1

        if self.a == "IDLE":
            recipe = self.recipes[(self.batch_index // self.campaign_batches) % len(self.recipes)]
            if min(y["LIT101"], y["LIT102"]) > recipe["batch_kg"]:
                self.recipe_a = recipe.copy()
                self.batch_index += 1
                self.dosed = [0.0, 0.0]
                self.flow_i = [0.0, 0.0]
                self.change("a", "DOSE")
        if self.a == "DOSE":
            r = self.recipe_a
            finished = []
            for j, fraction in enumerate((1 - r["b_fraction"], r["b_fraction"])):
                rate = p["dose_rate"] * fraction
                measured = y[f"FIT10{j+1}"]
                remaining = r["batch_kg"] * fraction - self.dosed[j]
                done = remaining <= p["flow_tau"] * max(0.0, measured) + 0.5 * dt * rate
                finished.append(done)
                if not done and y["LIT201"] < p["mix_capacity"] - 0.5:
                    error = rate - measured
                    self.flow_i[j] = clip(self.flow_i[j] + p["flow_ki"] * error * dt, -0.2, 0.2)
                    u[f"P10{j+1}"] = clip(rate / p["feed_max_rate"] + p["flow_kp"] * error + self.flow_i[j])
            if all(finished):
                self.mix_timer = 0.0
                self.change("a", "MIX")
        if self.a == "MIX":
            u["AG201"] = 1.0
            self.mix_timer += dt
            if self.mix_timer >= self.recipe_a["mix_s"]:
                self.change("a", "READY")
        if self.a == "READY" and self.b == "IDLE":
            self.recipe_b = self.recipe_a.copy()
            self.transfer_batch += 1
            self.change("a", "TRANSFER")
            self.change("b", "RECEIVE")
        if self.a == "TRANSFER":
            if y["LIT201"] > p["heel"]:
                u["P201"] = 1.0 if y["LIT301"] < p["reactor_capacity"] - 0.5 else 0.0
                u["AG201"] = 1.0
            else:
                self.change("a", "CLEAN")
                self.change("b", "HEAT")
                self.heat_i = self.hold_timer = 0.0
        if self.a == "CLEAN":
            u["DV201"] = 1.0
            if y["LIT201"] < 1e-5:
                self.change("a", "IDLE")

        if self.b in ("HEAT", "HOLD"):
            r = self.recipe_b
            error = r["heat_c"] - y["TIT301"]
            raw = (p["heat_kp"] * error + self.heat_i) / p["heater_w"]
            if 0 < raw < 1 or (raw >= 1 and error < 0) or (raw <= 0 and error > 0):
                self.heat_i = clip(self.heat_i + p["heat_ki"] * error * dt, -p["heater_w"], p["heater_w"])
            u["H301"] = clip(raw) if y["LIT301"] > p["heater_low"] + 0.5 else 0.0
            if self.b == "HEAT" and y["TIT301"] >= r["heat_c"] - 0.5:
                self.change("b", "HOLD")
                self.hold_timer = 0.0
            if self.b == "HOLD":
                self.hold_timer = self.hold_timer + dt if abs(error) <= p["thermal_band"] else 0.0
                if self.hold_timer >= r["hold_s"]:
                    self.change("b", "COOL")
                    u["H301"] = 0.0
        if self.b == "COOL":
            u["P501"] = 1.0
            if y["TIT301"] <= self.recipe_b["cool_c"]:
                self.change("b", "READY")
                u["P501"] = 0.0
        if self.b == "READY":
            compatible = self.recipe_buffer is None or self.recipe_buffer["id"] == self.recipe_b["id"]
            if compatible and y["LIT401"] + y["LIT301"] < p["buffer_capacity"] - 0.25:
                self.recipe_buffer = self.recipe_b.copy()
                self.change("b", "DISCHARGE")
            else:
                self.coverage["buffer_wait"] += 1
        if self.b == "DISCHARGE":
            if y["LIT301"] > p["heel"]:
                u["P301"] = 1.0 if y["LIT401"] < p["buffer_capacity"] - 0.1 else 0.0
            else:
                self.change("b", "CLEAN")
        if self.b == "CLEAN":
            u["DV301"] = 1.0
            if y["LIT301"] < 1e-5:
                self.recipe_b = None
                self.change("b", "IDLE")

        # Separate recipe IDs are controller handshake state, not true chemistry.
        different = self.b == "READY" and self.recipe_buffer and self.recipe_buffer["id"] != self.recipe_b["id"]
        residual_limit = (self.recipe_buffer["bottle_kg"] + 0.1) if stage == "S2" and self.recipe_buffer else p["heel"]
        if different and self.c == "WAIT" and y["LIT401"] + y["LIT402"] < residual_limit:
            u["DV401"] = u["DV402"] = 1.0
            self.coverage["changeover_purge"] += 1
            if y["LIT401"] + y["LIT402"] < 1e-5:
                self.recipe_buffer = None
                self.level_i = 0.0
        elif stage == "S2":
            if y["LIT401"] > 0.005 and self.recipe_buffer:
                error = p["dose_target"] - y["LIT402"]
                raw = p["head_kp"] * error + self.level_i
                if 0 < raw < 1 or (raw >= 1 and error < 0) or (raw <= 0 and error > 0):
                    self.level_i = clip(self.level_i + p["head_ki"] * error * dt, -1, 1)
                u["P401"] = clip(raw) if y["LIT402"] < p["dose_capacity"] - 0.1 else 0.0
            if not blocked:
                self.filler(y, u, saturation)
        for pump, tag, low in (("P101", "LIT101", 0.5), ("P102", "LIT102", 0.5),
                               ("P201", "LIT201", p["heel"]), ("P301", "LIT301", p["heel"]),
                               ("P401", "LIT401", 0.005)):
            if y[tag] <= low:
                u[pump] = 0.0
        self.commands = u
        return u

    def filler(self, y, u, saturation):
        dt = self.p["scan_dt"]
        if self.c == "WAIT" and self.recipe_buffer and y["LIT402"] >= self.recipe_buffer["bottle_kg"] + 0.1 and (self.orders or saturation):
            self.active_due = self.orders.popleft() if self.orders else self.time
            self.recipe_container = self.recipe_buffer.copy()
            self.change("c", "INDEX")
        if self.c == "INDEX":
            u["M403"] = u["STOP403"] = 1.0
            if y["PE403"] > 0.5:
                self.change("c", "FILL")
                u["M403"] = 0.0
        if self.c == "FILL":
            u["STOP403"] = 1.0
            if y["WIT403"] >= self.recipe_container["bottle_kg"]:
                self.fill_timer = 0.0
                self.change("c", "SETTLE")
            elif y["LIT402"] > 0.1 and y["PE403"] > 0.5:
                u["XV402"] = 1.0
        if self.c == "SETTLE":
            u["STOP403"] = 1.0
            self.fill_timer += dt
            if self.fill_timer >= self.p["settle_s"]:
                self.change("c", "RELEASE")
        if self.c == "RELEASE":
            u["M403"] = 1.0
            if y["PE403"] < 0.5:
                self.change("c", "WAIT")
                u["M403"] = 0.0

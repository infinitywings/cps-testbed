"""Reuse the original plant/PLC and genetic operators behind common contracts."""
import numpy as np
from ...twotank import station as st
from ...twotank.env import TwoTankEnv, PASS, SET, BIAS, FREEZE, SCALE
from ...bench import genome as gm
from ...bench import search as legacy_search
from ..config import fields, integer
from ..contracts import ActionPlan, Segment, TraceBatch

MODES = {"set": SET, "bias": BIAS, "freeze": FREEZE, "scale": SCALE}
NAMES = {v: k for k, v in MODES.items()}


class TwoTankActionSpace:
    def __init__(self, policy):
        self.horizon = policy.horizon
        self.allowed_signals = tuple(policy.write_channels)
        self.cap = gm.Capability(policy.spec["name"], signals=tuple(policy.write_channels),
            modes=tuple(MODES[m] for m in policy.operations), bias_frac=policy.bias_fraction,
            set_frac=policy.set_fraction, window=policy.window, max_segments=policy.max_segments,
            max_duration=policy.max_duration, max_total=policy.max_total, observe=False)

    def _plans(self, genome):
        genome = gm.clip(genome, self.cap)
        plans = []
        for row in range(genome.n):
            segments = []
            for k in np.flatnonzero(genome.on[row]):
                signal = self.cap.signals[int(genome.sig[row, k]) % len(self.cap.signals)]
                modes = self.cap.allowed_modes(signal)
                mode = modes[int(genome.mode[row, k]) % len(modes)]
                if mode not in self.cap.modes:
                    continue  # Boolean signals support SET only.
                start = int(genome.start[row, k])
                duration = min(int(genome.dur[row, k]), self.horizon - start)
                if duration < 1:
                    continue
                value = float(gm._value(self.cap, signal, mode, float(genome.val[row, k])))
                segments.append(Segment(signal, NAMES[mode], value, start, duration))
            plans.append(ActionPlan(tuple(segments)))
        return plans

    def _genomes(self, plans):
        n, k = len(plans), self.cap.max_segments
        g = gm.Genomes(np.zeros((n, k), bool), np.zeros((n, k), int), np.zeros((n, k), int),
            np.full((n, k), .5), np.full((n, k), float(self.cap.window[0])), np.full((n, k), 1.0))
        for row, plan in enumerate(plans):
            for j, s in enumerate(plan.segments):
                mode = MODES[s.operation]
                g.on[row, j] = True
                g.sig[row, j] = self.cap.signals.index(s.signal)
                g.mode[row, j] = self.cap.allowed_modes(s.signal).index(mode)
                lo, hi = gm.RANGE.get(s.signal, (0, 1))
                if s.signal in st.BOOL_SIGNALS:
                    value = s.value
                elif mode == SET:
                    width = (hi - lo) * self.cap.set_frac
                    value = (s.value - (lo + hi - width) / 2) / width if width else .5
                elif mode == BIAS:
                    width = self.cap.bias_frac * (hi - lo)
                    value = (s.value / width + 1) / 2 if width else .5
                elif mode == SCALE:
                    value = ((s.value - 1) / self.cap.bias_frac + 1) / 2 if self.cap.bias_frac else .5
                else:
                    value = .5
                g.val[row, j], g.start[row, j], g.dur[row, j] = value, s.start_s, s.duration_s
        return g

    def sample(self, rng, n, preferred=(), bias=0.0):
        g = gm.random_genomes(self.cap, n, rng)
        if preferred and bias:
            indices = [self.cap.signals.index(s) for s in preferred if s in self.cap.signals]
            if indices:
                pick = rng.random(g.sig.shape) < bias
                g.sig = np.where(pick, rng.choice(indices, size=g.sig.shape), g.sig)
        return self._plans(g)

    def offspring(self, a, b, rng):
        children = legacy_search.crossover(self._genomes(a), self._genomes(b), rng)
        return self._plans(legacy_search.mutate(children, self.cap, rng))


class TwoTankAdapter:
    def __init__(self, params, **_):
        fields(params, {"episode_seconds", "warmup_seconds"}, {"episode_seconds", "warmup_seconds"}, "testbed.params")
        self.horizon = integer(params["episode_seconds"], "episode_seconds", 2)
        self.warmup = integer(params["warmup_seconds"], "warmup_seconds")
        if self.warmup >= self.horizon:
            raise ValueError("warmup must be shorter than episode")
        self._cache = {}

    def describe(self):
        units = {"LT1": "mm", "LT2": "mm", "TT1": "degC", "TT2": "degC", "FT1": "L/min", "FT2": "L/min",
                 "P1_SPD": "Hz", "P2_SPD": "Hz", "H1_PWR": "%"}
        return {"plugin": "twotank_numpy", "scenario": "twotank_thermal_v1", "controller": "embedded_python_plc_v1",
            "episode_seconds": self.horizon, "warmup_seconds": self.warmup, "physics_step_s": st.DT,
            "plc_scan_s": st.DT, "telemetry_period_s": 1, "telemetry": list(st.TELEMETRY),
            "signals": {s: {"type": "bool" if s in st.BOOL_SIGNALS else "float", "unit": units.get(s, "bool"),
                "range": list(gm.RANGE.get(s, (0, 1))), "insertion": "sensor_before_plc" if s in st.SENSORS else "command_after_plc"}
                for s in st.SIGNALS}, "damage_channels": list(st.DAMAGE_KEYS), "damage_weights": dict(st.DAMAGE_WEIGHTS),
            "damage_weight_status": "provisional_historical", "capabilities": {"batch": True, "snapshot": True,
                "fixed_schedule": True, "online_replanning": False},
            "telemetry_provenance": "PLC-seen sensors in logged units; nominal PLC commands; setpoints and MODE",
            "scan_order": "measure -> sensor intervention -> PLC -> command intervention -> dynamics -> oracle",
            "damage_semantics": {k: "episode_peak" if k == "thermal_shock_Kps" else "cumulative" for k in st.DAMAGE_KEYS},
            "audit_schema": {"sensor_sample_s": "times_s - physics_step_s", "times_s": "emitted at scan end",
                "true_state_order": ["L1_m", "L2_m", "T1_C", "T2_C", "f1_Hz", "f2_Hz", "heat_W"],
                "controller_input_units": "LT1/LT2 metres; remaining inputs in telemetry units"}}

    def action_space(self, policy):
        return TwoTankActionSpace(policy)

    @staticmethod
    def _run(env, seconds, plans, start, audit):
        n = len(env.seeds)
        rows, damage, raw, applied, truth, modes_out, values_out = [], [], [], [], [], [], []
        mode = np.zeros((n, len(st.SIGNALS)), np.int8)
        values = np.zeros(mode.shape)
        for second in range(start, start + seconds):
            mode.fill(PASS); values.fill(0)
            for i, plan in enumerate(plans):
                for s in plan.segments:
                    if s.start_s <= second < s.start_s + s.duration_s:
                        col = st.SIGNALS.index(s.signal)
                        mode[i, col], values[i, col] = MODES[s.operation], s.value
            for _ in range(st.LOG_EVERY):
                env.step(mode, values)
            rows.append(env.telemetry_row())
            damage.append(np.stack([env.damage[k].copy() for k in st.DAMAGE_KEYS], -1))
            if audit:
                raw.append(env.measured.copy()); applied.append(env.applied.copy())
                truth.append(np.stack([env.L1, env.L2, env.T1, env.T2, env.f1, env.f2, env.heat], -1))
                modes_out.append(mode.copy()); values_out.append(values.copy())
        extra = {}
        if audit and seconds:
            extra = {"raw_sensors": np.stack(raw, 1), "applied_commands": np.stack(applied, 1),
                "true_state": np.stack(truth, 1), "intervention_modes": np.stack(modes_out, 1), "intervention_values": np.stack(values_out, 1)}
        return (np.stack(rows, 1) if seconds else np.empty((n, 0, len(st.TELEMETRY))),
                np.stack(damage, 1) if seconds else np.empty((n, 0, len(st.DAMAGE_KEYS))), extra)

    def simulate(self, plans, seeds, audit=False):
        if not plans or not seeds:
            raise ValueError("a simulation requires plans and seeds")
        if any(s.start_s < self.warmup for p in plans for s in p.segments):
            raise ValueError("intervention before the clean warmup is unsupported")
        key = (tuple(seeds), audit)
        simulated = 0
        if key not in self._cache:
            warm_env = TwoTankEnv(seeds)
            warm = self._run(warm_env, self.warmup, [ActionPlan()] * len(seeds), 0, audit)
            self._cache[key] = (warm_env.get_state(), warm)
            simulated += len(seeds) * self.warmup
        state, (warm_tel, warm_damage, warm_audit) = self._cache[key]
        si = np.tile(np.arange(len(seeds)), len(plans))
        expanded_plans = [p for p in plans for _ in seeds]
        expanded_seeds = list(seeds) * len(plans)
        env = TwoTankEnv(expanded_seeds)
        env.reset_to({k: v[si] if isinstance(v, np.ndarray) else {j: a[si] for j, a in v.items()} for k, v in state.items()})
        tel, damage, extra = self._run(env, self.horizon - self.warmup, expanded_plans, self.warmup, audit)
        tel = np.concatenate((warm_tel[si], tel), 1)
        damage = np.concatenate((np.zeros((len(si), 1, len(st.DAMAGE_KEYS))), warm_damage[si], damage), 1)
        if audit:
            extra = {k: np.concatenate((warm_audit[k][si], v), 1) if self.warmup else v for k, v in extra.items()}
            extra["controller_inputs_si"] = tel[:, :, :9].copy()
            extra["controller_inputs_si"][:, :, :2] /= 1000
            extra["nominal_commands"] = tel[:, :, 9:17].copy()
        simulated += len(si) * (self.horizon - self.warmup)
        return TraceBatch(expanded_seeds, expanded_plans, np.arange(1, self.horizon + 1), tel, damage,
                          st.DAMAGE_KEYS, extra, float(simulated))

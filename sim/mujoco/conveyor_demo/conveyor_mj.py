"""conveyor_demo on MuJoCo C: the exact (bitwise reproducible) CPU tier, N stations stepped in threads.

Same model and semantics as the Isaac tier (sim/isaac/conveyor_demo/conveyor_env.py):
  - scene: conveyor_demo.xml, the MJCF Newton generates for MuJoCo Warp from the Isaac scene;
  - belt: geom surface velocity; M1 picks per world between two compiled models (belt on / belt off);
  - creator / destroyer: pool of NUM_PARTS parts parked in free fall below the floor, teleported in and out;
  - light barrier: exact segment / oriented-box test (NC, 1 = beam free);
  - PLC: plc_np.py, one scan per 10 ms physics step; scan order destroyer -> sensors -> sensor-side tamper
    -> scan -> command-side tamper -> belt + creator -> physics -> damage oracle;
  - attack: tri-state actions (S1 S2 B1 M1 P1 K1), or the override mask / value arrays directly;
  - damage oracle: the same channels and weights (sim/hybrid/station.py).
All worlds step with mujoco.rollout (one scan per call, zero warm start), which makes a world's trajectory
independent of thread count, chunking and the other worlds.
"""
from __future__ import annotations

import copy
import os
import sys

import mujoco
import numpy as np
from mujoco import rollout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "hybrid"))
from station import (ACTIVE, BEAM_HALF, BEAM_X, BEAM_Z, BELT_HALF_W, BELT_SPEED, BELT_TOP, BELT_X,  # noqa: E402
                     BIN_MAX, BIN_MIN, BLOCK_DELAY_S, CREATOR_POS, DAMAGE_KEYS, DAMAGE_WEIGHTS, GRAVITY,
                     HARD_IMPACT_N, JAM_DELAY_S, LOST_Z, NUM_PARTS, PARK_REPARK_Z, PARKED, PART_MASS, PART_SIZE,
                     park_pos)

from plc_np import ConveyorPLC  # noqa: E402

MJCF = os.path.join(HERE, "conveyor_demo.xml")
STATE_SPEC = mujoco.mjtState.mjSTATE_FULLPHYSICS
CREATOR_MODES = ("edge", "level_pause")


def mjcf_with_parts(path: str, num_parts: int) -> str:
    """The MJCF with its part pool resized to num_parts (copies of Part0 at park_pos(k))."""
    import re
    import xml.etree.ElementTree as ET
    with open(path, encoding="utf-8") as f:            # the header comment holds "--", which is not valid XML
        root = ET.fromstring(re.sub(r"<!--.*?-->", "", f.read(), flags=re.S))
    world = root.find("worldbody")
    parts = [b for b in world.findall("body") if "Part" in b.get("name", "")]
    template = copy.deepcopy(parts[0])
    for b in parts:
        world.remove(b)
    for k in range(num_parts):
        b = copy.deepcopy(template)
        b.set("name", f"Part{k}")
        b.set("pos", " ".join(f"{v:g}" for v in park_pos(k)))
        b.find("joint").set("name", f"Part{k}_free_joint")
        b.find("geom").set("name", f"Part{k}_geom")
        world.append(b)
    return ET.tostring(root, encoding="unicode")


def _rot_inv(q, v):
    """Rotate v by the inverse of quaternion q (w, x, y, z)."""
    u = -q[..., 1:]
    w = q[..., :1]
    t = 2.0 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def _abs_extent(q, h):
    """Half extents of the world AABB of a cube of half size h with orientation q (w, x, y, z)."""
    w, x, y, z = np.moveaxis(q, -1, 0)
    r = np.stack((
        1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
        2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
        2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y),
    ), axis=-1).reshape(*q.shape[:-1], 3, 3)
    return h * np.abs(r).sum(-1)


class ConveyorMJ:
    def __init__(self, num_envs: int, num_parts: int = NUM_PARTS, nthread: int | None = None,
                 belt_speed: float = BELT_SPEED, mjcf: str = MJCF, warmstart: str = "zero",
                 creator: str = "edge", creator_pause_s: float = 1.0):
        """warmstart "zero": threaded rollout, zero warm start every scan (default, exact and fast);
        "carry": one MjData per world stepped serially, warm start carried like Isaac (diagnostics only).
        creator "edge": a part per rising edge of K1 (the Isaac tier's model);
        "level_pause": PLC-Lab's CreatorMulti, a part whenever K1 is TRUE and creator_pause_s has passed since
        the last one (PauseInSecondsAfterCreate; measured in sim/calib/stacking)."""
        assert creator in CREATOR_MODES, creator
        self.n, self.K = num_envs, num_parts
        if num_parts == NUM_PARTS:
            self.m_on = mujoco.MjModel.from_xml_path(mjcf)
        else:
            self.m_on = mujoco.MjModel.from_xml_string(mjcf_with_parts(mjcf, num_parts))
        belt = [i for i in range(self.m_on.ngeom) if "Belt" in self.m_on.geom(i).name]
        assert len(belt) == 1
        self.m_on.geom_surfacevel[belt[0]] = (belt_speed, 0, 0, 0, 0, 0)
        self.m_off = copy.deepcopy(self.m_on)
        self.m_off.geom_surfacevel[belt[0]] = 0.0
        self.belt_speed = belt_speed
        m = self.m_on
        self.dt = m.opt.timestep
        adr = [int(m.jnt_qposadr[m.body_jntadr[b]]) for b in range(1, m.nbody)]
        assert m.nq == 7 * num_parts and adr == list(range(0, m.nq, 7)), "free bodies Part0..K-1 expected"
        self.nstate = mujoco.mj_stateSize(m, STATE_SPEC)
        assert self.nstate == 1 + m.nq + m.nv + m.na, "unexpected state layout"
        self.nthread = os.cpu_count() if nthread is None else nthread
        self._pool = rollout.Rollout(nthread=self.nthread)
        self._datas = [mujoco.MjData(m) for _ in range(max(1, self.nthread))]
        self._warm = np.zeros((num_envs, m.nv))
        self._out = np.zeros((num_envs, 1, self.nstate))
        self.state = np.zeros((num_envs, self.nstate))
        self._models = None
        self._models_key = None
        self.warmstart = warmstart
        if warmstart == "carry":
            self._wdatas = [mujoco.MjData(m) for _ in range(num_envs)]

        n, k = num_envs, num_parts
        self.park = np.array([park_pos(i) for i in range(k)])
        self.creator = np.array(CREATOR_POS)
        self.beam_p0 = np.array([BEAM_X, -BEAM_HALF, BEAM_Z])
        self.beam_d = np.array([0.0, 2 * BEAM_HALF, 0.0])
        self.bin_min, self.bin_max = np.array(BIN_MIN), np.array(BIN_MAX)
        self.gravity_dv = np.array([0.0, 0.0, -GRAVITY * self.dt])
        self.plc = ConveyorPLC(n, self.dt)
        self.status = np.zeros((n, k), np.int8)
        self.part_dropped = np.zeros((n, k), bool)
        self.teleported = np.zeros((n, k), bool)
        self.prev_vel = np.zeros((n, k, 3))
        self.slow_ticks = np.zeros((n, k), np.int32)
        self.prev_k1 = np.zeros(n, bool)
        self.creator_mode = creator
        self.creator_pause_ticks = round(creator_pause_s / self.dt)
        self.creator_cool = np.zeros(n, np.int32)
        self.belt_on = np.zeros(n, bool)
        self.b1_true = np.ones(n, bool)
        self.block_ticks = np.zeros(n, np.int32)
        self.damage = {key: np.zeros(n) for key in DAMAGE_KEYS}
        self.damage_score = np.zeros(n)
        self.reward_step = np.zeros(n)
        self.op_in = np.zeros((n, 3), bool)
        self.op_in[:, 1] = True                    # S2 is NC: 1 = not pressed
        self.in_true = np.zeros((n, 3), bool)
        self.in_seen = np.zeros((n, 3), bool)
        self.out_plc = np.zeros((n, 3), bool)
        self.out_applied = np.zeros((n, 3), bool)
        self.atk_in_mask = np.zeros((n, 3), bool)
        self.atk_in_val = np.zeros((n, 3), bool)
        self.atk_out_mask = np.zeros((n, 3), bool)
        self.atk_out_val = np.zeros((n, 3), bool)
        self.episode_tick = np.zeros(n, np.int64)
        self._all = np.arange(n)
        assert np.shares_memory(self._qpos(), self.state) and np.shares_memory(self._qvel(), self.state)

    def close(self):
        self._pool.close()

    # ------------------------------------------------------------------ state views
    def _qpos(self):
        return self.state[:, 1:1 + 7 * self.K].reshape(self.n, self.K, 7)     # pos + quat (w x y z)

    def _qvel(self):
        o = 1 + 7 * self.K
        return self.state[:, o:o + 6 * self.K].reshape(self.n, self.K, 6)     # lin (world) + ang (body)

    # ------------------------------------------------------------------ geometry
    def _beam_hits(self, pos, quat):
        h = PART_SIZE / 2
        p = _rot_inv(quat, self.beam_p0 - pos)
        d = _rot_inv(quat, np.broadcast_to(self.beam_d, pos.shape))
        small = np.abs(d) < 1e-9
        d_safe = np.where(small, 1.0, d)
        t1 = (-h - p) / d_safe
        t2 = (h - p) / d_safe
        tlo = np.where(small, -np.inf, np.minimum(t1, t2))
        thi = np.where(small, np.inf, np.maximum(t1, t2))
        inside = ~small | (np.abs(p) <= h)
        tmin = np.maximum(tlo.max(-1), 0.0)
        tmax = np.minimum(thi.min(-1), 1.0)
        return inside.all(-1) & (tmax >= tmin)

    def _in_bin(self, pos, quat):
        ext = _abs_extent(quat, PART_SIZE / 2)
        return ((pos + ext > self.bin_min) & (pos - ext < self.bin_max)).all(-1)

    # ------------------------------------------------------------------ attack interface
    def set_attack(self, actions):
        a = np.asarray(actions, dtype=np.float64)
        force = np.abs(a) > (1.0 / 3.0)
        val = a > 0
        self.atk_in_mask, self.atk_out_mask = force[:, :3], force[:, 3:]
        self.atk_in_val, self.atk_out_val = val[:, :3], val[:, 3:]

    # ------------------------------------------------------------------ episode
    def reset(self, env_ids=None):
        ids = self._all if env_ids is None else np.asarray(env_ids)
        self.status[ids] = PARKED
        self.part_dropped[ids] = False
        self.prev_vel[ids] = 0.0
        self.slow_ticks[ids] = 0
        self.prev_k1[ids] = False
        self.creator_cool[ids] = 0
        self.block_ticks[ids] = 0
        self.b1_true[ids] = True
        for v in self.damage.values():
            v[ids] = 0.0
        self.damage_score[ids] = 0.0
        self.belt_on[ids] = False
        self.plc.reset(ids, np.stack((self.op_in[ids, 0], self.op_in[ids, 1], self.b1_true[ids]), 1))
        self.state[ids] = 0.0
        q = self._qpos()
        q[ids, :, :3] = self.park
        q[ids, :, 3] = 1.0
        self.teleported[ids] = True
        self.episode_tick[ids] = 0

    def step(self, actions=None):
        if actions is not None:
            self.set_attack(actions)
        self._pre_logic()
        key = self.belt_on.tobytes()
        if key != self._models_key:
            self._models = [self.m_on if b else self.m_off for b in self.belt_on]
            self._models_key = key
        if self.warmstart == "carry":
            for w, d in enumerate(self._wdatas):          # mj_setState leaves qacc_warmstart untouched
                mujoco.mj_setState(self._models[w], d, self.state[w], STATE_SPEC)
                mujoco.mj_step(self._models[w], d)
                mujoco.mj_getState(self._models[w], d, self.state[w], STATE_SPEC)
        else:
            self._pool.rollout(self._models, self._datas, self.state, nstep=1, initial_warmstart=self._warm,
                               state=self._out, skip_checks=True, control_spec=mujoco.mjtState.mjSTATE_CTRL.value)
            self.state[:] = self._out[:, 0]
        self._post_logic()
        self.episode_tick += 1

    def _pre_logic(self):
        q = self._qpos()
        pos, quat = q[..., :3], q[..., 3:]
        vel = self._qvel()
        active = self.status == ACTIVE

        in_bin = active & self._in_bin(pos, quat)
        lost = active & ~in_bin & (pos[..., 2] < LOST_Z)
        self.damage["delivered"] += in_bin.sum(1)
        self.damage["lost"] += lost.sum(1)
        park_now = in_bin | lost
        active = active & ~park_now

        b1 = ~(active & self._beam_hits(pos, quat)).any(1)
        self.b1_true = b1
        self.in_true = np.stack((self.op_in[:, 0], self.op_in[:, 1], b1), 1)
        self.in_seen = np.where(self.atk_in_mask, self.atk_in_val, self.in_true)
        self.out_plc = self.plc.scan(self.in_seen)
        self.out_applied = np.where(self.atk_out_mask, self.atk_out_val, self.out_plc)
        m1, k1 = self.out_applied[:, 0], self.out_applied[:, 2]
        self.belt_on = m1.copy()

        rising = k1 & ~self.prev_k1
        self.prev_k1 = k1.copy()
        if self.creator_mode == "edge":
            trigger = rising
        else:
            trigger = k1 & (self.creator_cool <= 0)
            self.creator_cool = np.where(trigger, self.creator_pause_ticks,
                                         np.maximum(self.creator_cool - 1, 0)).astype(np.int32)
        parked = ~active
        has_free = parked.any(1)
        first = np.argmax(parked, axis=1)
        spawn = np.zeros_like(parked)
        spawn[self._all, first] = trigger & has_free
        self.damage["starved"] += trigger & ~has_free

        repark = parked & ~spawn & (pos[..., 2] < PARK_REPARK_Z)
        self.status = np.where(active | spawn, ACTIVE, PARKED).astype(np.int8)
        self.part_dropped &= ~(park_now | spawn)
        tp = park_now | spawn | repark
        self.teleported = tp
        if tp.any():
            target = np.where(spawn[..., None], self.creator, self.park)
            q[..., :3] = np.where(tp[..., None], target, pos)
            q[..., 3:] = np.where(tp[..., None], (1.0, 0.0, 0.0, 0.0), quat)
            vel[...] = np.where(tp[..., None], 0.0, vel)

    def _post_logic(self):
        dt = self.dt
        q = self._qpos()
        pos, quat = q[..., :3], q[..., 3:]
        vel = self._qvel()[..., :3]
        active = self.status == ACTIVE
        j = PART_MASS * (vel - self.prev_vel - self.gravity_dv)
        f = np.linalg.norm(j, axis=-1) / dt
        f = np.where(active & ~self.teleported, f, 0.0)
        self.prev_vel = vel.copy()
        self.damage["impact_peak_n"] = np.maximum(self.damage["impact_peak_n"], f.max(1))
        hard = f > HARD_IMPACT_N
        self.damage["hard_impacts"] += hard.sum(1)
        self.damage["excess_impulse"] += ((f - PART_MASS * GRAVITY) * dt * hard).sum(1)

        x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
        over_belt = (x > BELT_X[0]) & (x < BELT_X[1]) & (np.abs(y) < BELT_HALF_W)
        on_belt = active & over_belt & (z > BELT_TOP) & (z < BELT_TOP + PART_SIZE / 2 + 0.005)
        stacked = active & over_belt & (z > BELT_TOP + 1.25 * PART_SIZE)
        slow_now = on_belt & (vel[..., 0] < 0.3 * self.belt_speed) & self.belt_on[:, None]
        self.slow_ticks = np.where(slow_now, self.slow_ticks + 1, 0).astype(np.int32)
        self.damage["jam_s"] += (self.slow_ticks > round(JAM_DELAY_S / dt)).sum(1) * dt
        self.damage["stacked_s"] += stacked.sum(1) * dt
        resting_off = active & ~self._in_bin(pos, quat) & (z < BELT_TOP - 0.01) & (np.linalg.norm(vel, axis=-1) < 0.05)
        self.damage["dropped"] += (resting_off & ~self.part_dropped).sum(1)
        self.part_dropped |= resting_off

        b1_after = ~(active & self._beam_hits(pos, quat)).any(1)
        self.damage["true_breaks"] += ~b1_after & self.b1_true
        self.block_ticks = np.where(b1_after, 0, self.block_ticks + 1).astype(np.int32)
        self.damage["barrier_block_s"] += (self.block_ticks > round(BLOCK_DELAY_S / dt)) * dt
        self.damage["count_error"] = np.abs(self.damage["true_breaks"] - self.plc.parts_counted)

        score = sum(w * self.damage[k] for k, w in DAMAGE_WEIGHTS.items())
        self.reward_step = score - self.damage_score
        self.damage_score = score

    # ------------------------------------------------------------------ exact state save / restore
    STATE_KEYS = ("state", "status", "part_dropped", "teleported", "prev_vel", "slow_ticks", "prev_k1", "belt_on",
                  "b1_true", "block_ticks", "damage_score", "episode_tick", "in_seen", "out_plc", "creator_cool")

    def get_state(self) -> dict:
        return {"plc": self.plc.state_dict(), "damage": {k: v.copy() for k, v in self.damage.items()},
                **{k: getattr(self, k).copy() for k in self.STATE_KEYS}}

    def reset_to(self, snap: dict, env_ids=None):
        ids = self._all if env_ids is None else np.asarray(env_ids)
        self.plc.load_state_dict(snap["plc"], ids)
        for k, v in snap["damage"].items():
            self.damage[k][ids] = v[ids]
        for k in self.STATE_KEYS:
            getattr(self, k)[ids] = snap[k][ids]

    # ------------------------------------------------------------------ batch episodes
    def run_sequences(self, seqs: np.ndarray, hold: int, scans: int, on_step=None) -> dict:
        """Run one canonical episode per sequence (len(seqs) == num_envs); return the final damage."""
        assert len(seqs) == self.n
        self.reset()
        a = seqs.astype(np.float64)
        for i in range(scans):
            self.step(a[:, i // hold])
            if on_step is not None:
                on_step(i)
        return self.result()

    def result(self) -> dict:
        return {"damage_score": self.damage_score.copy(), "parts_counted": self.plc.parts_counted.copy(),
                **{k: v.copy() for k, v in self.damage.items()}}

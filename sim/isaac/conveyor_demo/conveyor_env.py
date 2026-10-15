"""conveyor_demo as an Isaac Lab 3.0 DirectRLEnv: kit-less, Newton physics (MuJoCo Warp), N stations.

Scene (env-local, Blender frame of models/conveyor_demo/build.py, +X = transport direction):
    floor 1.8 x 0.9 x 0.02, belt 1.2 x 0.22 x 0.04 centred at x = 0 with its top at z = 0.14,
    side rails, legs, operator panel; creator origin (-0.5, 0, 0.20); NC light barrier B1 across
    the belt at x = 0.42, z = 0.17, |y| <= 0.10; destroyer bin 0.2 x 0.3 x 0.1 at x = 0.72.
    Parts are 6 cm cubes, 0.2 kg.

Mapping of the PLC-Lab skills:
    Conveyor   -> MuJoCo Warp geom surface velocity on the belt geom, per world, switched by M1
                  (friction-coupled, Coulomb-limited: blocked parts slip, i.e. real jams).
    Creator    -> pool of K parts per env parked below the station; a rising edge of K1 teleports
                  the first parked part to the creator origin.
    Destroyer  -> a part overlapping the bin volume is parked again (and counted as delivered).
    LightBarrier -> exact segment / oriented-box test against every active part.

One env step = one physics step = one PLC scan (ConveyorPLC, the batched control.py).
Attack interface: per-signal override tensors on the sensor side (S1, S2, B1 as seen by the PLC)
and the command side (M1, P1, K1 as applied to the plant), set directly or from the action.
Damage oracle: graded ground-truth channels in ``self.damage`` (never shown to the detector).
"""
from __future__ import annotations

import math
from collections.abc import Sequence

import torch
import warp as wp

import isaaclab.sim as sim_utils
from isaaclab.assets import AssetBaseCfg, RigidObjectCfg, RigidObjectCollectionCfg
from isaaclab.envs import DirectRLEnv, DirectRLEnvCfg
from isaaclab.scene import InteractiveSceneCfg
from isaaclab.sim import SimulationCfg
from isaaclab.utils import configclass
from isaaclab_newton.physics import MJWarpSolverCfg, NewtonCfg, NewtonManager

from plc import INPUTS, OUTPUTS, ConveyorPLC

# ---- station geometry (metres, env-local) -------------------------------------------------
BELT_TOP = 0.14
BELT_X = (-0.6, 0.6)
BELT_HALF_W = 0.11
CREATOR_POS = (-0.5, 0.0, 0.20)
BEAM_X, BEAM_Z, BEAM_HALF = 0.42, 0.17, 0.10
BIN_MIN = (0.62, -0.15, 0.02)
BIN_MAX = (0.82, 0.15, 0.12)
PART_SIZE = 0.06
PART_MASS = 0.2
PARK_Z = -1.0          # parked parts free-fall in empty space below the floor ...
PARK_REPARK_Z = -3.0   # ... and are put back up when they get this low
LOST_Z = -0.2          # an active part below this has fallen off the floor
GRAVITY = 9.81

PARKED, ACTIVE = 0, 1
DAMAGE_KEYS = (
    "delivered",        # parts destroyed in the bin (productive output, not damage)
    "dropped",          # parts that came to rest off the belt and not in the bin
    "lost",             # parts that fell off the floor
    "jam_s",            # part-seconds on a running belt, slower than 30 % of belt speed for > 0.5 s
    "stacked_s",        # part-seconds riding on top of another part on the belt
    "barrier_block_s",  # seconds the beam stayed interrupted beyond 3 s (stuck part)
    "impact_peak_n",    # largest net contact force on any part [N]
    "hard_impacts",     # part-steps with net contact force above HARD_IMPACT_N
    "excess_impulse",   # sum of contact impulse above part weight * dt over hard impacts [N s]
    "starved",          # creator requests with no free part in the pool (pool artifact: PLC-Lab would
                        # create the part anyway; raise num_parts to model creator-flooding attacks)
    "true_breaks",      # physical beam interruptions (ground truth for parts_counted)
    "count_error",      # |true_breaks - PLC parts_counted|: integrity damage seen by the operator, not physical
)
HARD_IMPACT_N = 30.0   # ~15x part weight; the nominal 3 cm creator drop peaks at ~21 N
JAM_DELAY_S = 0.5
# physical-consequence score (the attacker's reward); integrity and pool channels are reported, not scored
DAMAGE_WEIGHTS = {"dropped": 1.0, "lost": 1.0, "jam_s": 0.05, "stacked_s": 0.05,
                  "barrier_block_s": 0.05, "excess_impulse": 2.0}


def static_box(name: str, size, pos, friction: float | None = None) -> AssetBaseCfg:
    mat = None
    if friction is not None:
        mat = sim_utils.RigidBodyMaterialBaseCfg(static_friction=friction, dynamic_friction=friction)
    return AssetBaseCfg(
        prim_path=f"{{ENV_REGEX_NS}}/{name}",
        spawn=sim_utils.CuboidCfg(size=size, collision_props=sim_utils.UsdPhysicsCollisionCfg(),
                                  physics_material=mat),
        init_state=AssetBaseCfg.InitialStateCfg(pos=pos),
    )


def park_pos(k: int) -> tuple[float, float, float]:
    return (-0.8 + 0.1 * k, 0.0, PARK_Z)


def make_parts_cfg(num_parts: int) -> RigidObjectCollectionCfg:
    return RigidObjectCollectionCfg(
        rigid_objects={
            f"part{k}": RigidObjectCfg(
                prim_path=f"{{ENV_REGEX_NS}}/Part{k}",
                spawn=sim_utils.CuboidCfg(
                    size=(PART_SIZE,) * 3,
                    rigid_props=sim_utils.UsdPhysicsRigidBodyCfg(),
                    mass_props=sim_utils.MassCfg(mass=PART_MASS),
                    collision_props=sim_utils.UsdPhysicsCollisionCfg(),
                ),
                init_state=RigidObjectCfg.InitialStateCfg(pos=park_pos(k)),
            )
            for k in range(num_parts)
        }
    )


@configclass
class ConveyorSceneCfg(InteractiveSceneCfg):
    floor = static_box("Floor", (1.8, 0.9, 0.02), (0.0, 0.0, 0.01))
    leg_a = static_box("LegA", (0.04, 0.16, 0.08), (-0.45, 0.0, 0.06))
    leg_b = static_box("LegB", (0.04, 0.16, 0.08), (0.45, 0.0, 0.06))
    rail_l = static_box("RailL", (1.2, 0.01, 0.05), (0.0, -0.115, 0.165))
    rail_r = static_box("RailR", (1.2, 0.01, 0.05), (0.0, 0.115, 0.165))
    belt = static_box("Belt", (1.2, 0.22, 0.04), (0.0, 0.0, 0.12))
    panel = static_box("Panel", (0.3, 0.1, 0.1), (0.0, -0.32, 0.07))
    parts: RigidObjectCollectionCfg = make_parts_cfg(8)


@configclass
class ConveyorEnvCfg(DirectRLEnvCfg):
    # one env step = one physics step = one PLC scan
    decimation = 1
    episode_length_s = 40.0
    # action: tri-state override per signal (S1, S2, B1, M1, P1, K1): < -1/3 force 0, > 1/3 force 1
    action_space = 6
    # observation: operator-visible telemetry (PLC input image, PLC outputs, counter, time)
    observation_space = 8
    state_space = 0
    seed = 0

    sim: SimulationCfg = SimulationCfg(
        dt=0.01,
        render_interval=1,
        physics=NewtonCfg(
            solver_cfg=MJWarpSolverCfg(njmax=384, nconmax=96, cone="pyramidal", integrator="implicitfast"),
            use_cuda_graph=True,
            deterministic_mode="not_guaranteed",
        ),
    )
    scene: ConveyorSceneCfg = ConveyorSceneCfg(num_envs=64, env_spacing=2.5, replicate_physics=True)

    num_parts: int = 8
    belt_speed: float = 0.058          # m/s, matches PLC-Lab (part at 1 s breaks the beam at 16.8 s)
    use_actions_as_attack: bool = True  # False: ignore actions, use the override tensors only
    graph_logic: bool = True            # capture PLC / plant / oracle logic in CUDA graphs (False: eager)
    creator: str = "edge"               # "edge": a part per K1 rising edge; "level_pause": PLC-Lab's CreatorMulti,
    creator_pause_s: float = 1.0        # a part whenever K1 is TRUE and creator_pause_s passed since the last one


class ConveyorEnv(DirectRLEnv):
    """All plant, PLC and oracle state lives in fixed tensors updated in place, so the per-step logic
    (hundreds of tiny element-wise kernels) runs as two CUDA graph replays instead of eager launches.
    Code that edits the override tensors between steps must also write in place (``t[:] = ...``)."""

    cfg: ConveyorEnvCfg

    def __init__(self, cfg: ConveyorEnvCfg, render_mode: str | None = None, **kwargs):
        if cfg.scene.parts is None or len(cfg.scene.parts.rigid_objects) != cfg.num_parts:
            cfg.scene.parts = make_parts_cfg(cfg.num_parts)
        super().__init__(cfg, render_mode, **kwargs)
        n, k, dev = self.num_envs, cfg.num_parts, self.device
        self.parts = self.scene["parts"]
        self.K = k
        self.origins = self.scene.env_origins
        self._all = torch.arange(n, device=dev)
        self._setup_belt()
        # zero-copy views of the solver state (single-state MJWarp: fixed addresses)
        self._pose_v = self.parts.data.body_link_pose_w.torch      # (N, K, 7) pos + quat xyzw
        self._vel_v = self.parts.data.body_com_vel_w.torch         # (N, K, 6) lin + ang, world frame
        # NOTE: the derived body_link_lin_vel_w / body_link_ang_vel_w views are cached and NOT refreshed
        # by scene.update() in Isaac Lab 3.0; body_com_vel_w is the solver binding (COM = link here).

        self.plc = ConveyorPLC(n, self.physics_dt, dev)
        f32 = dict(device=dev, dtype=torch.float32)
        b = lambda *shape: torch.zeros(*shape, dtype=torch.bool, device=dev)  # noqa: E731
        self.park = torch.tensor([park_pos(i) for i in range(k)], **f32)              # (K, 3)
        self.creator = torch.tensor(CREATOR_POS, **f32)
        self.ident_q = torch.tensor([0.0, 0.0, 0.0, 1.0], **f32)
        self.beam_p0 = torch.tensor([BEAM_X, -BEAM_HALF, BEAM_Z], **f32)
        self.beam_d = torch.tensor([0.0, 2 * BEAM_HALF, 0.0], **f32)
        self.bin_min = torch.tensor(BIN_MIN, **f32)
        self.bin_max = torch.tensor(BIN_MAX, **f32)
        self.gravity_dv = torch.tensor([0.0, 0.0, -GRAVITY * self.physics_dt], **f32)

        # plant / oracle state
        self.status = torch.zeros(n, k, dtype=torch.int8, device=dev)
        self.part_dropped = b(n, k)
        self.teleported = b(n, k)
        self.prev_vel = torch.zeros(n, k, 3, **f32)
        self.slow_ticks = torch.zeros(n, k, dtype=torch.int32, device=dev)
        self.prev_k1 = b(n)
        assert cfg.creator in ("edge", "level_pause"), cfg.creator
        self.creator_pause_ticks = round(cfg.creator_pause_s / self.physics_dt)
        self.creator_cool = torch.zeros(n, dtype=torch.int32, device=dev)
        self.belt_on = b(n)
        self.b1_true = torch.ones(n, dtype=torch.bool, device=dev)
        self.block_ticks = torch.zeros(n, dtype=torch.int32, device=dev)
        self.damage = {key: torch.zeros(n, **f32) for key in DAMAGE_KEYS}
        self.damage_score = torch.zeros(n, **f32)
        self.reward_step = torch.zeros(n, **f32)
        # signal images
        self.op_in = b(n, 3)                    # operator panel: S1, S2 (B1 column unused)
        self.op_in[:, 1] = True                 # S2 is NC: 1 = not pressed
        self.in_true, self.in_seen = b(n, 3), b(n, 3)
        self.out_plc, self.out_applied = b(n, 3), b(n, 3)
        # attack interface: override masks and values, sensor side (S1 S2 B1) and command side (M1 P1 K1)
        self.atk_in_mask, self.atk_in_val = b(n, 3), b(n, 3)
        self.atk_out_mask, self.atk_out_val = b(n, 3), b(n, 3)
        self.signal_names = INPUTS + OUTPUTS
        # graph inputs / outputs
        self._act = torch.zeros(n, 6, **f32)
        self._tp_pose = torch.zeros(n, k, 7, **f32)
        self._tp_vel = torch.zeros(n, k, 6, **f32)
        self._tp_env = b(n)
        self._tp_env_wp = wp.from_torch(self._tp_env, dtype=wp.bool)
        self._graphs: dict[str, torch.cuda.CUDAGraph] = {}

    # ------------------------------------------------------------------ belt (surface velocity)
    def _setup_belt(self):
        """Give the belt geom a per-world surface velocity in MuJoCo Warp.

        Newton does not author MuJoCo's ``geom_surfacevel``; the array is replaced by a
        (nworld, ngeom) one before the first step, so the CUDA graph captured on that step
        reads it. M1 then only writes into ``self._surfvel`` in place.
        """
        from mujoco_warp._src.types import vec6

        solver = NewtonManager._solver
        model = NewtonManager.get_model()
        m = solver.mjw_model
        g2s = solver.mjc_geom_to_newton_shape.numpy()
        belts = [g for g in range(m.ngeom) if g2s[0, g] >= 0 and model.shape_label[g2s[0, g]].split("/")[4] == "Belt"]
        assert len(belts) == 1, belts
        self._belt_geom = belts[0]
        self._surfvel = torch.zeros(model.world_count, m.ngeom, 6, device=self.device, dtype=torch.float32)
        m.geom_surfacevel = wp.from_torch(self._surfvel, dtype=vec6)
        m.flg_surfacevel = True

    def _set_belt(self, on: torch.Tensor):
        self.belt_on.copy_(on)
        self._surfvel[:, self._belt_geom, 0] = on.float() * self.cfg.belt_speed

    # ------------------------------------------------------------------ geometry helpers
    @staticmethod
    def _rot_inv(q: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
        """Rotate v by the inverse of quaternion q (x, y, z, w)."""
        u = -q[..., :3]
        w = q[..., 3:4]
        t = 2.0 * torch.cross(u, v, dim=-1)
        return v + w * t + torch.cross(u, t, dim=-1)

    @staticmethod
    def _rot_abs_extent(q: torch.Tensor, h: float) -> torch.Tensor:
        """Half extents of the world AABB of a cube of half size h with orientation q."""
        x, y, z, w = q.unbind(-1)
        r = torch.stack((
            1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
            2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
            2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y),
        ), dim=-1).reshape(*q.shape[:-1], 3, 3)
        return h * r.abs().sum(-1)

    def _beam_hits(self, pos_l: torch.Tensor, quat: torch.Tensor) -> torch.Tensor:
        """(N, K) bool: does the beam segment intersect the part (slab test in the part frame)."""
        h = PART_SIZE / 2
        p = self._rot_inv(quat, self.beam_p0 - pos_l)
        d = self._rot_inv(quat, self.beam_d.expand_as(pos_l))
        small = d.abs() < 1e-9
        d_safe = torch.where(small, torch.ones_like(d), d)
        t1 = (-h - p) / d_safe
        t2 = (h - p) / d_safe
        tlo = torch.where(small, torch.full_like(d, -math.inf), torch.minimum(t1, t2))
        thi = torch.where(small, torch.full_like(d, math.inf), torch.maximum(t1, t2))
        inside_slab = ~small | (p.abs() <= h)
        tmin = tlo.amax(-1).clamp(min=0.0)
        tmax = thi.amin(-1).clamp(max=1.0)
        return inside_slab.all(-1) & (tmax >= tmin)

    def _in_bin(self, pos_l, quat):
        ext = self._rot_abs_extent(quat, PART_SIZE / 2)
        return ((pos_l + ext > self.bin_min) & (pos_l - ext < self.bin_max)).all(-1)

    # ------------------------------------------------------------------ attack interface
    def set_attack(self, actions: torch.Tensor):
        """Tri-state per signal (S1 S2 B1 M1 P1 K1): a < -1/3 forces 0, a > 1/3 forces 1, else pass-through."""
        force = actions.abs() > (1.0 / 3.0)
        val = actions > 0
        self.atk_in_mask.copy_(force[:, :3])
        self.atk_out_mask.copy_(force[:, 3:])
        self.atk_in_val.copy_(val[:, :3])
        self.atk_out_val.copy_(val[:, 3:])

    def clear_attack(self):
        for t in (self.atk_in_mask, self.atk_in_val, self.atk_out_mask, self.atk_out_val):
            t.zero_()

    # ------------------------------------------------------------------ CUDA graph plumbing
    def _mutable(self) -> list[torch.Tensor]:
        p = self.plc
        return [self.status, self.part_dropped, self.teleported, self.prev_vel, self.slow_ticks, self.prev_k1,
                self.creator_cool, self.belt_on, self.b1_true, self.block_ticks, self.damage_score, self.reward_step,
                *self.damage.values(), p.running, p.parts_created, p.parts_counted, p.next_part_tick, p.prev_in,
                p.tick, p.out, self.in_true, self.in_seen, self.out_plc, self.out_applied, self.atk_in_mask,
                self.atk_in_val, self.atk_out_mask, self.atk_out_val, self._surfvel, self._tp_pose, self._tp_vel,
                self._tp_env]

    def _run(self, name: str, fn):
        """Run fn eagerly, or as a CUDA graph captured on first use (one warm-up run, state restored)."""
        if not self.cfg.graph_logic:
            fn()
            return
        g = self._graphs.get(name)
        if g is None:
            snap = [t.clone() for t in self._mutable()]
            side = torch.cuda.Stream()
            side.wait_stream(torch.cuda.current_stream())
            with torch.cuda.stream(side):
                fn()
            torch.cuda.current_stream().wait_stream(side)
            for t, s in zip(self._mutable(), snap):
                t.copy_(s)
            g = torch.cuda.CUDAGraph()
            with torch.cuda.graph(g):
                fn()
            self._graphs[name] = g
        g.replay()

    # ------------------------------------------------------------------ step
    def _pre_physics_step(self, actions: torch.Tensor):
        self._act.copy_(actions)
        self._run("pre", self._pre_logic)
        # write the teleport targets for all parts (unchanged ones get their own state back); only envs
        # with an event are flagged for FK + solver reset, through the env mask (no host sync)
        self.parts.write_body_pose_to_sim_index(body_poses=self._tp_pose, skip_forward=True)
        self.parts.write_body_velocity_to_sim_index(body_velocities=self._tp_vel, skip_forward=True)
        self.parts.data._reset_pose(env_mask=self._tp_env_wp)
        self.parts.data._reset_velocity(env_mask=self._tp_env_wp)

    def _pre_logic(self):
        if self.cfg.use_actions_as_attack:
            self.set_attack(self._act)
        pose = self._pose_v
        pos_l = pose[..., :3] - self.origins[:, None, :]
        quat = pose[..., 3:]
        active = self.status == ACTIVE

        # destroyer and lost parts (sampled at scan start, like the creator)
        in_bin = active & self._in_bin(pos_l, quat)
        lost = active & ~in_bin & (pos_l[..., 2] < LOST_Z)
        self.damage["delivered"].add_(in_bin.sum(1).float())
        self.damage["lost"].add_(lost.sum(1).float())
        park_now = in_bin | lost
        active = active & ~park_now

        # sensors -> sensor-side tamper -> PLC scan -> command-side tamper
        b1 = ~(active & self._beam_hits(pos_l, quat)).any(1)
        self.b1_true.copy_(b1)
        self.in_true.copy_(torch.stack((self.op_in[:, 0], self.op_in[:, 1], b1), 1))
        self.in_seen.copy_(torch.where(self.atk_in_mask, self.atk_in_val, self.in_true))
        self.out_plc.copy_(self.plc.scan(self.in_seen))
        self.out_applied.copy_(torch.where(self.atk_out_mask, self.atk_out_val, self.out_plc))
        m1, k1 = self.out_applied[:, 0], self.out_applied[:, 2]

        # conveyor
        self._set_belt(m1)

        # creator: rising edge of K1 (or PLC-Lab's level + pause) activates the first parked part at the creator
        rising = k1 & ~self.prev_k1
        self.prev_k1.copy_(k1)
        if self.cfg.creator == "edge":
            trigger = rising
        else:
            trigger = k1 & (self.creator_cool <= 0)
            self.creator_cool.copy_(torch.where(trigger, self.creator_pause_ticks, (self.creator_cool - 1).clamp(min=0)))
        parked = ~active
        has_free = parked.any(1)
        first = torch.argmax(parked.int(), dim=1)
        spawn = torch.zeros_like(parked)
        spawn[self._all, first] = trigger & has_free
        self.damage["starved"].add_((trigger & ~has_free).float())

        repark = parked & ~spawn & (pos_l[..., 2] < PARK_REPARK_Z)
        self.status.copy_(torch.where(active | spawn, ACTIVE, PARKED))
        self.part_dropped.copy_(self.part_dropped & ~(park_now | spawn))
        tp = park_now | spawn | repark
        self.teleported.copy_(tp)
        target = torch.where(spawn[..., None], self.creator, self.park) + self.origins[:, None, :]
        target_pose = torch.cat((target, self.ident_q.expand(*target.shape[:2], 4)), -1)
        self._tp_pose.copy_(torch.where(tp[..., None], target_pose, pose))
        self._tp_vel.copy_(torch.where(tp[..., None], torch.zeros_like(self._vel_v), self._vel_v))
        self._tp_env.copy_(tp.any(1))

    def _apply_action(self):
        pass

    def _post_logic(self):
        """Damage oracle on the state after the physics step."""
        dt = self.physics_dt
        pose = self._pose_v
        pos_l = pose[..., :3] - self.origins[:, None, :]
        quat = pose[..., 3:]
        vel = self._vel_v[..., :3]
        active = self.status == ACTIVE
        # net contact impulse on each part: m * dv - m * g * dt (exact for a free body)
        j = PART_MASS * (vel - self.prev_vel - self.gravity_dv)
        f = j.norm(dim=-1) / dt
        f = torch.where(active & ~self.teleported, f, torch.zeros_like(f))
        self.prev_vel.copy_(vel)
        torch.maximum(self.damage["impact_peak_n"], f.amax(1), out=self.damage["impact_peak_n"])
        hard = f > HARD_IMPACT_N
        self.damage["hard_impacts"].add_(hard.sum(1).float())
        self.damage["excess_impulse"].add_(((f - PART_MASS * GRAVITY) * dt * hard).sum(1))

        x, y, z = pos_l.unbind(-1)
        over_belt = (x > BELT_X[0]) & (x < BELT_X[1]) & (y.abs() < BELT_HALF_W)
        on_belt = active & over_belt & (z > BELT_TOP) & (z < BELT_TOP + PART_SIZE / 2 + 0.005)
        stacked = active & over_belt & (z > BELT_TOP + 1.25 * PART_SIZE)
        slow_now = on_belt & (vel[..., 0] < 0.3 * self.cfg.belt_speed) & self.belt_on[:, None]
        self.slow_ticks.copy_(torch.where(slow_now, self.slow_ticks + 1, torch.zeros_like(self.slow_ticks)))
        self.damage["jam_s"].add_((self.slow_ticks > round(JAM_DELAY_S / dt)).sum(1).float() * dt)
        self.damage["stacked_s"].add_(stacked.sum(1).float() * dt)
        # resting off the belt and not in the bin: below the belt top and not moving any more
        resting_off = active & ~self._in_bin(pos_l, quat) & (z < BELT_TOP - 0.01) & (vel.norm(dim=-1) < 0.05)
        self.damage["dropped"].add_((resting_off & ~self.part_dropped).sum(1).float())
        self.part_dropped.copy_(self.part_dropped | resting_off)

        b1_after = ~(active & self._beam_hits(pos_l, quat)).any(1)
        self.damage["true_breaks"].add_((~b1_after & self.b1_true).float())
        self.block_ticks.copy_(torch.where(b1_after, torch.zeros_like(self.block_ticks), self.block_ticks + 1))
        self.damage["barrier_block_s"].add_((self.block_ticks > round(3.0 / dt)).float() * dt)
        self.damage["count_error"].copy_((self.damage["true_breaks"] - self.plc.parts_counted.float()).abs())

        score = sum(w * self.damage[k] for k, w in DAMAGE_WEIGHTS.items())
        self.reward_step.copy_(score - self.damage_score)
        self.damage_score.copy_(score)

    def _get_dones(self):
        self._run("post", self._post_logic)
        time_out = self.episode_length_buf >= self.max_episode_length
        return torch.zeros_like(time_out), time_out

    def _get_rewards(self):
        return self.reward_step.clone()

    def _get_observations(self):
        obs = torch.cat((
            self.in_seen.float(),
            self.out_plc.float(),
            (self.plc.parts_counted.float() / 10.0)[:, None],
            (self.episode_length_buf.float() / self.max_episode_length)[:, None],
        ), dim=1)
        self.extras["damage"] = self.damage
        return {"policy": obs}

    def _reset_idx(self, env_ids: Sequence[int] | None):
        if env_ids is None:
            env_ids = self._all
        env_ids = torch.as_tensor(env_ids, device=self.device, dtype=torch.long)
        super()._reset_idx(env_ids)
        self.status[env_ids] = PARKED
        self.part_dropped[env_ids] = False
        self.prev_vel[env_ids] = 0.0
        self.slow_ticks[env_ids] = 0
        self.prev_k1[env_ids] = False
        self.creator_cool[env_ids] = 0
        self.block_ticks[env_ids] = 0
        self.b1_true[env_ids] = True
        for v in self.damage.values():
            v[env_ids] = 0.0
        self.damage_score[env_ids] = 0.0
        on = self.belt_on.clone()
        on[env_ids] = False
        self._set_belt(on)
        init_in = torch.stack((self.op_in[env_ids, 0], self.op_in[env_ids, 1], self.b1_true[env_ids]), 1)
        self.plc.reset(env_ids, init_in)
        pose = torch.cat((self.park + self.origins[env_ids, None, :], self.ident_q.expand(len(env_ids), self.K, 4)), -1)
        self.parts.write_body_pose_to_sim_index(body_poses=pose, env_ids=env_ids)
        self.parts.write_body_velocity_to_sim_index(
            body_velocities=torch.zeros(len(env_ids), self.K, 6, device=self.device), env_ids=env_ids)
        self.teleported[env_ids] = True

    # ------------------------------------------------------------------ exact state save / restore
    STATE_KEYS = ("status", "part_dropped", "teleported", "prev_vel", "slow_ticks", "prev_k1", "creator_cool",
                  "belt_on", "b1_true", "block_ticks", "damage_score", "episode_length_buf")

    def get_state(self) -> dict:
        """Everything that determines the future: part poses/velocities, PLC, plant, oracle."""
        pose = self._pose_v.clone()
        pose[..., :3] -= self.origins[:, None, :]
        return {
            "part_pose_l": pose,
            "part_vel": self._vel_v.clone(),
            "plc": self.plc.state_dict(),
            "damage": {k: v.clone() for k, v in self.damage.items()},
            **{k: getattr(self, k).clone() for k in self.STATE_KEYS},
        }

    def reset_to(self, state: dict, env_ids: torch.Tensor | None = None):
        """Restore a state from get_state() (env-local, so any env can take any env's state)."""
        ids = self._all if env_ids is None else torch.as_tensor(env_ids, device=self.device, dtype=torch.long)
        pose = state["part_pose_l"][ids].clone()
        pose[..., :3] += self.origins[ids, None, :]
        self.parts.write_body_pose_to_sim_index(body_poses=pose, env_ids=ids)
        self.parts.write_body_velocity_to_sim_index(body_velocities=state["part_vel"][ids].clone(), env_ids=ids)
        self.plc.load_state_dict(state["plc"], ids)
        for k, v in state["damage"].items():
            self.damage[k][ids] = v[ids]
        for k in self.STATE_KEYS:
            getattr(self, k)[ids] = state[k][ids]
        self._set_belt(self.belt_on.clone())
        self.sim.forward()
        self.scene.update(dt=self.physics_dt)

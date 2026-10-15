"""Feasibility probe for a lighter headless tier: the same scene on MuJoCo C (CPU), many worlds in threads.

Uses the MJCF that Newton generates for MuJoCo Warp (run.py ... --save_mjcf <path>), sets the belt
surface velocity, puts 5 parts on the belt (the nominal steady state) and measures
  - single-thread mj_step time,
  - bitwise determinism of two rollouts from the same state,
  - multi-thread throughput of mujoco.rollout for N worlds stepped one control period at a time
    (the PLC / oracle would run batched in numpy between calls).
Physics only: no PLC, creator or oracle; it bounds what such a tier could reach.

    C:\\isaac\\IsaacLab\\.venv\\Scripts\\python.exe sim/isaac/conveyor_demo/mujoco_cpu_probe.py <mjcf> [--worlds 4096]
"""
import argparse
import json
import os
import platform
import time

import mujoco
import numpy as np
from mujoco import rollout

ap = argparse.ArgumentParser()
ap.add_argument("mjcf")
ap.add_argument("--worlds", type=int, nargs="+", default=[256, 1024, 4096])
ap.add_argument("--threads", type=int, default=os.cpu_count())
ap.add_argument("--steps", type=int, default=200)
args = ap.parse_args()

# surfacevel must be authored before compilation (setting m.geom_surfacevel afterwards has no effect)
with open(args.mjcf, encoding="utf-8") as f:
    xml = f.read()
xml = xml.replace('Belt/geometry/mesh_5" ', 'Belt/geometry/mesh_5" surfacevel="0.058 0 0 0 0 0" ')
assert "surfacevel" in xml
m = mujoco.MjModel.from_xml_string(xml)
m.opt.timestep = 0.01
d = mujoco.MjData(m)
# 5 parts on the belt, 0.232 m apart (4 s x 0.058 m/s), 3 parked below the floor
for k in range(m.nbody - 1):
    qadr = m.jnt_qposadr[m.body_jntadr[k + 1]]
    d.qpos[qadr:qadr + 7] = [-0.5 + 0.232 * k, 0, 0.17, 1, 0, 0, 0] if k < 5 else [-0.8 + 0.1 * k, 0, -1, 1, 0, 0, 0]
mujoco.mj_forward(m, d)
for _ in range(50):          # settle
    mujoco.mj_step(m, d)
spec = mujoco.mjtState.mjSTATE_FULLPHYSICS
state0 = np.empty(mujoco.mj_stateSize(m, spec))
mujoco.mj_getState(m, d, state0, spec)

# single-thread step time and determinism
def run_single(n):
    dd = mujoco.MjData(m)
    mujoco.mj_setState(m, dd, state0, spec)
    t = time.perf_counter()
    for _ in range(n):
        mujoco.mj_step(m, dd)
    return (time.perf_counter() - t) / n, dd.qpos.copy(), dd.qvel.copy(), int(dd.ncon), int(dd.nefc)

us, q1, v1, ncon, nefc = run_single(1000)
_, q2, v2, _, _ = run_single(1000)
res = {"mjcf": os.path.basename(args.mjcf), "mujoco": mujoco.__version__, "cpu": platform.processor(),
       "threads": args.threads, "single_thread_step_us": round(us * 1e6, 2), "ncon": ncon, "nefc": nefc,
       "bitwise_identical_two_runs": bool(np.array_equal(q1, q2) and np.array_equal(v1, v2)),
       "belt_x_advance_10s": None, "rollout": []}

# multi-thread rollout: N worlds, `steps` calls of nstep=1 (one PLC scan between calls)
datas = [mujoco.MjData(m) for _ in range(args.threads)]
for n in args.worlds:
    states = np.tile(state0, (n, 1))
    out = np.empty((n, 1, states.shape[1]))
    rollout.rollout(m, datas, states, nstep=1, state=out, persistent_pool=True)   # warm up the pool
    t = time.perf_counter()
    for _ in range(args.steps):
        rollout.rollout(m, datas, states, nstep=1, state=out, persistent_pool=True)
        states = out[:, 0, :]
    wall = time.perf_counter() - t
    a = rollout.rollout(m, datas, np.tile(state0, (n, 1)), nstep=args.steps, persistent_pool=True)[0]
    b = rollout.rollout(m, datas, np.tile(state0, (n, 1)), nstep=args.steps, persistent_pool=True)[0]
    sps = n * args.steps / wall
    res["rollout"].append({"worlds": n, "env_steps_per_s": round(sps), "episodes_per_min_40s": round(sps / 4000 * 60, 1),
                           "worlds_identical_two_rollouts": bool(np.array_equal(a, b)),
                           "worlds_equal_each_other": bool(np.all(a == a[0]))})
    print(res["rollout"][-1], flush=True)
rollout.shutdown_persistent_pool()

dd = mujoco.MjData(m)
mujoco.mj_setState(m, dd, state0, spec)
x0 = dd.qpos[m.jnt_qposadr[m.body_jntadr[1]]]
for _ in range(1000):
    mujoco.mj_step(m, dd)
res["belt_x_advance_10s"] = round(float(dd.qpos[m.jnt_qposadr[m.body_jntadr[1]]] - x0), 4)
print("RESULT", json.dumps(res), flush=True)
out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
with open(os.path.join(out_dir, "mujoco_cpu_probe.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({**res, "time": time.strftime("%Y-%m-%d %H:%M:%S")}) + "\n")

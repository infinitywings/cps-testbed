"""Stacking calibration, MuJoCo C tier: the scenarios of scenarios.py, ensemble of attack shifts, per config.

    .venv/Scripts/python.exe sim/calib/stacking/run_mujoco.py [--out <npz>]

Writes per world: V(t) (front-view metric, silhouette.py), the oracle's stacked count per sample, and the
final damage channels.
"""
import argparse
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "mujoco", "conveyor_demo"))
import common  # noqa: E402
import silhouette as sil  # noqa: E402
from conveyor_mj import ConveyorMJ  # noqa: E402
from station import ACTIVE, BELT_HALF_W, BELT_TOP, BELT_X, DAMAGE_KEYS, PART_SIZE  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(common.RESULTS, "mujoco_stacking.npz"))
args = ap.parse_args()

acts, names, shifts = common.ensemble()
scans, n, _ = acts.shape
out = {"names": np.array(names), "shifts": shifts}
for cfg, (mode, k) in common.CONFIGS.items():
    t0 = time.perf_counter()
    env = ConveyorMJ(n, num_parts=k, creator=mode)
    env.reset()
    ts, V, S = [], [], []
    for i in range(scans):
        env.step(acts[i].astype(np.float64))
        if (i + 1) % common.SAMPLE_SCANS == 0:
            q = env._qpos()
            pos, quat = q[..., :3], q[..., 3:]                         # MuJoCo quaternions are (w, x, y, z)
            active = env.status == ACTIVE
            ts.append((i + 1) * env.dt)
            V.append(sil.poses_V(pos, quat, active))
            x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
            over = (x > BELT_X[0]) & (x < BELT_X[1]) & (np.abs(y) < BELT_HALF_W)
            S.append((active & over & (z > BELT_TOP + 1.25 * PART_SIZE)).sum(1))
    res = env.result()
    env.close()
    out[f"{cfg}/t"] = np.array(ts)
    out[f"{cfg}/V"] = np.stack(V, 1)                                   # (n, samples)
    out[f"{cfg}/S"] = np.stack(S, 1)
    for key in ("damage_score", "parts_counted", *DAMAGE_KEYS):
        out[f"{cfg}/{key}"] = res[key]
    print(f"[mujoco] {cfg}: {n} worlds x {scans} scans in {time.perf_counter() - t0:.1f}s", flush=True)

os.makedirs(os.path.dirname(args.out), exist_ok=True)
np.savez_compressed(args.out, **out)
print(f"[mujoco] -> {args.out}")

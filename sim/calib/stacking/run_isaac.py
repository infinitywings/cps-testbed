"""Stacking calibration, Isaac tier (fast mode): same scenarios, shifts and configs as run_mujoco.py.

Run with Isaac Lab's venv from C:\\isaac\\IsaacLab (UV env vars as in sim/isaac/conveyor_demo/README.md):
    .\\.venv\\Scripts\\python.exe <CPS>\\sim\\calib\\stacking\\run_isaac.py --out <npz>
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "isaac", "conveyor_demo"))

from isaaclab.app import add_launcher_args, launch_simulation  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(HERE, "results", "isaac_stacking.npz"))
ap.add_argument("--configs", nargs="+", default=None)
add_launcher_args(ap)
args = ap.parse_args()

import numpy as np  # noqa: E402
import torch  # noqa: E402

import common  # noqa: E402
import silhouette as sil  # noqa: E402
from conveyor_env import ACTIVE, BELT_HALF_W, BELT_TOP, BELT_X, DAMAGE_KEYS, PART_SIZE  # noqa: E402
from conveyor_env import ConveyorEnv, ConveyorEnvCfg  # noqa: E402

acts_np, names, shifts = common.ensemble()
scans, n, _ = acts_np.shape
out = {"names": np.array(names), "shifts": shifts}
configs = args.configs or list(common.CONFIGS)

for cfg_name in configs:
    mode, k = common.CONFIGS[cfg_name]
    cfg = ConveyorEnvCfg()
    cfg.scene.num_envs = n
    cfg.num_parts = k
    cfg.creator = mode
    t0 = time.perf_counter()
    with launch_simulation(cfg, args):
        env = ConveyorEnv(cfg)
        acts = torch.as_tensor(acts_np, device=env.device)
        ts, V, S = [], [], []
        with torch.inference_mode():
            env.reset()
            for i in range(scans):
                env.step(acts[i])
                if (i + 1) % common.SAMPLE_SCANS == 0:
                    st = env.get_state()
                    pose = st["part_pose_l"].cpu().numpy()
                    pos = pose[..., :3]
                    quat = pose[..., [6, 3, 4, 5]]                    # Isaac Lab 3 is (x, y, z, w) -> (w, x, y, z)
                    active = env.status.cpu().numpy() == ACTIVE
                    ts.append((i + 1) * env.physics_dt)
                    V.append(sil.poses_V(pos, quat, active))
                    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
                    over = (x > BELT_X[0]) & (x < BELT_X[1]) & (np.abs(y) < BELT_HALF_W)
                    S.append((active & over & (z > BELT_TOP + 1.25 * PART_SIZE)).sum(1))
            res = {key: env.damage[key].cpu().numpy().copy() for key in DAMAGE_KEYS}
            res["damage_score"] = env.damage_score.cpu().numpy().copy()
            res["parts_counted"] = env.plc.parts_counted.cpu().numpy().copy()
        env.close()
    out[f"{cfg_name}/t"] = np.array(ts)
    out[f"{cfg_name}/V"] = np.stack(V, 1)
    out[f"{cfg_name}/S"] = np.stack(S, 1)
    for key, v in res.items():
        out[f"{cfg_name}/{key}"] = v
    print(f"[isaac] {cfg_name}: {n} envs x {scans} scans in {time.perf_counter() - t0:.1f}s", flush=True)

os.makedirs(os.path.dirname(args.out), exist_ok=True)
np.savez_compressed(args.out, **out)
print(f"[isaac] -> {args.out}", flush=True)

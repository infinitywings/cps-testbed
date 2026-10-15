"""MuJoCo C contact sweep on the pile scenarios (PLC-Lab creator): which damping ratio reproduces PLC-Lab?

    .venv/Scripts/python.exe sim/calib/stacking/sweep_mujoco.py [--dampratio 0.5 0.7 1]

Edits solref="0.02" -> solref="0.02 <dampratio>" on every geom of the tier's MJCF, keeps everything else.
Reports the nominal timing (must stay 16.43 s / 6 counted) next to V_s, dropped and lost.
"""
import argparse
import json
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "mujoco", "conveyor_demo"))
import common  # noqa: E402
import silhouette as sil  # noqa: E402
from conveyor_mj import MJCF, ConveyorMJ  # noqa: E402
from station import ACTIVE  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--dampratio", nargs="+", default=["0.3", "0.5", "0.7", "1"])
ap.add_argument("--out", default=os.path.join(common.RESULTS, "mujoco_damping_sweep.json"))
args = ap.parse_args()

SCN = ["nominal", "belt_stop_M1=0", "stop_belt_and_spam_K1"]
acts, names, _ = common.ensemble()
names = np.array(names)
keep = np.isin(names, SCN)
acts, names = np.ascontiguousarray(acts[:, keep]), names[keep]
src = open(MJCF, encoding="utf-8").read()
rows = []
for dr in args.dampratio:
    fd, path = tempfile.mkstemp(suffix=".xml")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(src.replace('solref="0.02"', f'solref="0.02 {dr}"'))
    env = ConveyorMJ(acts.shape[1], num_parts=32, creator="level_pause", mjcf=path)
    env.reset()
    ts, V, b1 = [], [], []
    for i in range(acts.shape[0]):
        env.step(acts[i].astype(np.float64))
        b1.append(env.b1_true.copy())
        if (i + 1) % common.SAMPLE_SCANS == 0:
            q = env._qpos()
            ts.append((i + 1) * env.dt)
            V.append(sil.poses_V(q[..., :3], q[..., 3:], env.status == ACTIVE))
    res = env.result()
    env.close()
    os.remove(path)
    V, ts, b1 = np.stack(V, 1), np.array(ts), np.array(b1)
    nom = int(np.flatnonzero(names == "nominal")[0])
    row = {"dampratio": float(dr), "nominal_first_break_s": float(np.argmax(~b1[:, nom]) * 0.01) if (~b1[:, nom]).any()
           else None, "nominal_counted": int(res["parts_counted"][nom])}
    for scn in SCN[1:]:
        m = names == scn
        vs = np.array([sil.integrate(ts, v) for v in V[m]])
        row[scn] = {"V_s_mean": float(vs.mean()), "V_s_min": float(vs.min()), "V_s_max": float(vs.max()),
                    "dropped": float(res["dropped"][m].mean()), "lost": float(res["lost"][m].mean())}
    rows.append(row)
    print(json.dumps(row), flush=True)
json.dump(rows, open(args.out, "w"), indent=1)
print("->", args.out)

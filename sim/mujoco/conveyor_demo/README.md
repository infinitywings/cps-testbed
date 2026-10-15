# conveyor_demo on MuJoCo C (exact tier)

The exact, bitwise-reproducible tier for the hybrid search (see [docs/SEARCH_TIER.md](../../../docs/SEARCH_TIER.md)).
Same scene and semantics as the Isaac tier in `sim/isaac/conveyor_demo`, on MuJoCo C 3.12 (the release
that matches Isaac's MuJoCo Warp) with all worlds stepped by `mujoco.rollout` in a thread pool.

| File | Content |
|---|---|
| `conveyor_demo.xml` | MJCF Newton generates for MuJoCo Warp from the Isaac scene, plus `timestep` and belt `surfacevel` |
| `conveyor_mj.py` | `ConveyorMJ`: part pool, light barrier, attack overrides, damage oracle, `get_state` / `reset_to`, `run_sequences` |
| `plc_np.py` | numpy port of `sim/isaac/conveyor_demo/plc.py` |
| `run.py` | `sanity`, `scenarios`, `determinism`, `bench`, `batch` |

Shared with the Isaac tier: `sim/hybrid/station.py` (constants, damage weights) and `sim/hybrid/schedules.py`
(attack-sequence format, scripted scenarios).

```bash
.venv/Scripts/python.exe sim/mujoco/conveyor_demo/run.py sanity
.venv/Scripts/python.exe sim/mujoco/conveyor_demo/run.py determinism --num_envs 64 --repeats 10
.venv/Scripts/python.exe sim/mujoco/conveyor_demo/run.py bench --sizes 1 4 16 64 256 1024 4096
```

Notes:

- MuJoCo C applies a geom surface velocity only if it is non-zero at compile time. M1 therefore selects per
  world between two models (belt on / belt off with the velocity zeroed after compiling); `rollout` takes a
  per-world model list.
- Every scan is one `rollout` call with `nstep=1` and a zero warm start, so a world's trajectory depends only
  on its own state: replays, uninterrupted runs, other thread counts and other processes are bitwise equal.
- Free-joint `qpos` quaternions are (w, x, y, z); `qvel` is linear velocity in the world frame followed by
  angular velocity in the body frame (the oracle uses only the linear part).
- At N = 4096 the numpy logic takes ~27 ms of a 33 ms step (physics ~6 ms on 16 threads); vectorising it
  better is the first lever if the tier needs to be faster.

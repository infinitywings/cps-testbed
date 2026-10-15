# Stacking calibration (PLC-Lab 3D vs MuJoCo C vs Isaac)

Report: [docs/STACKING_CALIBRATION.md](../../../docs/STACKING_CALIBRATION.md).

| File | Content |
|---|---|
| `scenarios.py` | calibration scenarios in the shared sequence format (`sim/hybrid/schedules.py`) |
| `../../plclab/schedule_control.py` | soft-PLC program: `control.py` plus one sequence's overrides, for PLC-Lab |
| `capture.ps1` | screen-region capture at a fixed rate, files named by Unix time (ms) |
| `run_plclab.sh` | one PLC-Lab scenario: capture + soft-PLC (GUI prerequisites in the header) |
| `silhouette.py` | front-view metric V(t): from PLC-Lab frames, and rasterized from simulated part poses |
| `measure_plclab.py` | V(t), V_s and parts below the belt for every captured run |
| `common.py` | ensemble (8 attack shifts per scenario) and the two tier configs |
| `run_mujoco.py`, `run_isaac.py` | the same scenarios in the simulated tiers |
| `sweep_mujoco.py` | MuJoCo C solref damping sweep on the pile scenarios |
| `compare.py` | table across the three tiers -> `results/summary.json` |

## Reproduce

```bash
# PLC-Lab (GUI: one instance, conveyor_demo, front view F; STOP -> RUN before each run; broker running)
sim/calib/stacking/run_plclab.sh belt_stop_M1=0 <runs_dir> [r2]
.venv/Scripts/python.exe sim/calib/stacking/measure_plclab.py <runs_dir>
# simulated tiers
.venv/Scripts/python.exe sim/calib/stacking/run_mujoco.py
.venv/Scripts/python.exe sim/calib/stacking/sweep_mujoco.py
.venv/Scripts/python.exe sim/calib/stacking/compare.py
```

Isaac, with Isaac Lab's venv from `C:\isaac\IsaacLab` (one process per config):

```powershell
.\.venv\Scripts\python.exe <CPS>\sim\calib\stacking\run_isaac.py --configs tier_default --out a.npz
.\.venv\Scripts\python.exe <CPS>\sim\calib\stacking\run_isaac.py --configs plclab_creator --out b.npz
```

`results/isaac_stacking.npz` is the two merged. The captured PLC-Lab frames (~1700 PNGs) are not kept in
git. `results/plclab_stacking.json` holds the V(t) series measured from them, and the two JPGs show sample
frames.

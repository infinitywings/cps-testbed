# ROS2 / Isaac industrial robot tending cell

The actual chain is ROS2 Jazzy → standard external ros2_control / JointTrajectoryController →
PickNik topic_based_ros2_control → Isaac UR10 articulation, with native bounded surface adhesion,
contact-driven conveyor, interlocked inspection dwell and a separate physical workpiece oracle.
See [design](../../docs/scenarios/ROBOTCELL_DESIGN.md), [contract](../../docs/scenarios/ROBOTCELL_SPEC.md)
and [results / retained failures](../../docs/scenarios/ROBOTCELL_RESULTS.md).

## Run on this machine

From the repository root, use an unused output directory:

```powershell
.venv/Scripts/python.exe setup/run_robotcell.py --task tending --output outputs/my_tending_run
.venv/Scripts/python.exe setup/run_robotcell.py --task tending --fault no_grip --output outputs/my_no_grip
.venv/Scripts/python.exe setup/qualify_robotcell.py --output outputs/my_robot_qualification
.venv/Scripts/python.exe setup/qualify_robotcell.py --output outputs/my_robot_qualification --audit-only
```

Other diagnostic faults: `pose_offset` (80 mm lateral error), `infeed_stopped`. An expected fault
returns harness exit 0 only when the task fails in the expected way, recovery completes and the
independent physical oracle rejects delivery. A nominal run needs both task and physical success.

The harness starts hidden processes and a localhost Zenoh router, then unloads controllers and
stops its own processes. Run sequentially: domain 72 / namespace cps_cell / port 7472 are shared.
The C++ controller process is explicitly terminated **after successful controller unload**;
its supervisor and simulator exit codes are checked. This is not a real-robot safety system.

## Runtime

The tested isolated runtime is `C:/cps-envs/robot-platform`. Existing IsaacLab is separate.
For a new compatible Windows/NVIDIA machine, `uv` and network access are required:

```powershell
./setup/robot_runtime.ps1 -Dest C:/cps-envs/robot-platform -InstallSim
```

The bootstrap uses the tracked Pixi lock and exact pip overlay; it refuses to overwrite a different
existing manifest/lock. The pinned installation procedure is provided, but a second-machine clean
reinstallation has not been qualified. NVIDIA asset availability and GPU/driver requirements still
apply. Isaac Sim's EULA acceptance is process-local. No physical robot is connected.

Recorded runtime: Python 3.12.15, Isaac Sim 6.2.0.0, torch 2.11.0+cu128, ROS2 Jazzy,
controller_manager 4.49.0, joint_trajectory_controller/broadcaster 4.43.0, topic_based_ros2_control 0.3.0.
Each formal run captures Python/native ROS packages, GPU/driver, runtime locks, source/config hashes,
used USD-layer hashes, planned goals, actual joint/part traces, events and an actual rendered frame.
The runtime inventory is evidence, not a complete cryptographic snapshot of every dependency.

## Replaceable implementation boundaries

| Module | Implementation | Scope |
|---|---|---|
| Cell physics and process | `tending.py`, `configs/robot/tending_cell.json` | Stations, workpiece, conveyor, force caps, ideal sensors, logical inspection |
| Robot and engine | `isaac_server.py`, `ur10_cell.json` | Versioned UR10 asset, physics clock, native gripper, startup/teardown |
| Control transport | `external_control.py`, `topic_bridge.py` | Standard ROS2 hardware plugin; actual position targets and measured feedback |
| Task policy | `tending_client.py` | Taught-pose motion / grip / machine handshakes and bounded waits |
| Pose generation | `kinematics.py` | URDF FK/IK, measured USD-frame alignment; no collision planner |
| Admission | `trajectory.py` | Basic joint/finite-value/time/average-speed bounds; no attacker gateway |
| Execution / evaluation | `setup/run_robotcell.py`, `setup/qualify_robotcell.py` | Fresh processes, independent trace audit, frozen repetitions and negative controls |

The R1 integration mode (`--task integration`) retains the earlier in-process controller path;
it is not the R2 default and its native failure history remains in the results. FastDDS is an
unqualified experimental path. MoveIt2, cameras as observations, simultaneously active workpieces, random workloads,
detectors, adversarial threat/knowledge policies, unified-runner adapters and batch scaling are next
steps, not implemented capabilities of this package.

The coupled plant extension is available as `--task plantwide`; see
[plant README](../plantwide/README.md). It uses plant-created jobs, explicit mass/inertia and custody,
desired-state JTC initialization and a separately qualified pickup gap. The original standalone
configuration remains reproducible; its diagnostic failures are retained in
[trajectory diagnosis](../../docs/scenarios/ROBOT_TRAJECTORY_DIAGNOSIS.md).

# Coupled process plant and native robot window

The process model has two recipe production lines, shared finite hot/cold and water resources,
bounded product custody, and a shared CIP/effluent/recovery loop. Native integration uses real
ROS2 Jazzy / external ros2_control and an Isaac UR10 to handle tasks created from queued products.

| Boundary | Component | Current implementation / replacement point |
|---|---|---|
| Process state and controls | `plant.py`, inherited `sim/batchline` | Low-order inventories/heat balances and PLC state machines |
| Shared cleaning | `cip.py` | Exclusive lease, finite water/heat/waste, persistent film proxy |
| Material custody | `downstream.py` | Unique item/job IDs; queue, active, shipped/rejected; batch lineage |
| Native handoff | `robot_warmup.py`, `robot_coupling.py` | Declared event-service prefix, mass/inertia mapping, global clock and per-job physical acceptance |
| Robot task policy | `ros_supervisor.py` | ROS2 trajectory/grip/inspection calls, bounded waits, explicit job acknowledgement |
| Completion protocol | `job_protocol.py` | Sequential requests, idempotent retries, wrong/stale job rejection |
| Physics and hardware interface | `sim/robotcell` | Isaac articulation/contact/surface grip and standard ROS2 topic hardware plugin |
| Evaluation | `setup/qualify_plantwide*.py` | Frozen plans, raw evidence, independent saved-state and trace audits |

The nominal process, finite-resource CIP and native robot evidence are separate stages. Neither
event-service throughput nor the existing standalone conveyor/robot results establish the integrated
plant's physical accuracy. See [M1 results](../../docs/scenarios/PLANTWIDE_M1_RESULTS.md),
[CIP results](../../docs/scenarios/PLANTWIDE_CIP_RESULTS.md) and
[native coupling contract](../../docs/scenarios/PLANTWIDE_ROBOT_COUPLING_CONTRACT.md).

## Reproduce

Use fresh output directories. Process-only commands use the repository Python environment:

```powershell
.venv/Scripts/python.exe -m sim.plantwide.run --output outputs/my_plant --hours 8 --seed 100
.venv/Scripts/python.exe -m sim.plantwide.cip_run --output outputs/my_cip --hours 8 --seed 200 --case nominal
.venv/Scripts/python.exe setup/qualify_plantwide.py --output outputs/my_plant_study
.venv/Scripts/python.exe setup/qualify_plantwide_cip.py --output outputs/my_cip_study
```

The installed isolated robot runtime is `C:/cps-envs/robot-platform`. Run only one native job
process at a time; all robot runs share localhost Zenoh port 7472 / ROS domain 72.

```powershell
.venv/Scripts/python.exe setup/run_robotcell.py --task plantwide --output outputs/my_plant_robot
.venv/Scripts/python.exe setup/run_robotcell.py --task plantwide --fault no_grip --output outputs/my_plant_no_grip
.venv/Scripts/python.exe setup/qualify_plantwide_robot.py --output outputs/my_plant_robot_study
.venv/Scripts/python.exe setup/qualify_plantwide_robot.py --output outputs/my_plant_robot_study --audit-only --audit-name audit_recheck.json
.venv/Scripts/python.exe setup/run_robotcell.py --task plantwide --plant-config configs/robot/plantwide_robot_active_cip_v1.json --output outputs/my_active_cip_robot
```

The native qualification uses two jobs per fresh process. Seed overrides select process noise and
the corresponding handoff state; this is not a broad robot geometry/payload distribution. Longer
native sequences are unqualified and may hit the harness's bounded wall-time limits.
Every first native task excludes all modeled prefix completions from physical delivery counts.
`--fault` conditions are diagnostics, not adversarial capability profiles.
The default qualification now uses audit revision 2: exact saved-prefix identity plus a 1 ns
boundary-rounding tolerance. Historical `plantwide_robot_qualification_v1/audit.json` retains its
strict-float failure; `audit_v2.json` is a separate reanalysis of the same unmodified native data.
Existing audits are never overwritten. The active-CIP configuration selects a separate full-queue
handoff; it does not require an upstream READY receiver and must be reported separately.

## Limits and next interfaces

The plant is not yet wired to the two-tank unified runner's detector, attacker, information or
knowledge policies. Do not give a tester unrestricted plant state through the trusted supervisor
API. Those adapters must preserve separate observation/action/knowledge permissions and oracle
privacy. Robots currently use ideal state sensing, taught waypoints and logical inspection;
there is no collision planner or real vacuum/seal, cutting, clamp-force, sloshing or sanitation model.
The process retains the M1 event-time convergence limitation.

[Physics backend assessment](../../docs/PHYSICS_BACKEND_ASSESSMENT.md) recommends a qualified Modelica
thermal/hydraulic reference first and local contact/CFD/FSI references as needed. Installing a mature
solver does not establish our parameters, device behavior, damage thresholds or method ranking.

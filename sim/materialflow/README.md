# Continuous material-flow backend under qualification

This is the current implementation direction for the
[whole-testbed goal](../../docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md). G0–G7 are
incomplete. See the [English coupled-loading report](../../docs/scenarios/ORIGINAL_BODY_ROBOT_LOADING_EN.md)
for the original loading evidence and retained failures. Latest work is described
in the [cycle diagnosis](../../docs/scenarios/ROBOT_SETTLING_DIAGNOSIS_EN.md) and
[separate upstream-port report](../../docs/scenarios/UPSTREAM_ENTHALPY_PORTS_EN.md).

The required path is finite ingredients → dual preparation/treatment/cooling
→ actual empty-container filling → finite physical lid feed/closure →
checkweigh → accumulation → body-gripping robot → mechanical retention
fixture → good/reject receiving → supported external export. Shared utilities,
recovered stock, CIP/waste and repeated production are part of the goal.
The executable commissioning segment uses finite **prepared** liquid at its
inlet. Original-body Q502 loading and subsequent contact proof have separate
scoped positive evidence. The first full cyclic episode remains failed; complete
export, full upstream/CIP operation and repeated campaigns are unqualified.

| Component | Responsibility and authority |
|---|---|
| `wet_bridge.py`, `wet_worker.py` | Fixed-interval OpenModelica/FMI execution and cumulative conservative liquid/species/declared-energy transfers. The current finite-buffer dosing model is not the executed upstream recipe. |
| `filling.py` | Typed sensor-driven filler control, liquid receiving/accounts and mass-property calculation. Actual nozzle/opening geometry determines where a packet is received. |
| `dry_chain.py` | Online transport controller and acceleration-limited drives using declared instruments, encoders and station permits. |
| `transfers.py` | Receiver reservations and sequenced messages; separate immutable-body physical custody based on actual observer witnesses. A reported receipt cannot move a body or repair the physical ledger. |
| `capping.py` | `CapControl` consumes instrument images; `ReferenceRetainer` separately consumes actual geometry/compression history. The controller cannot inspect/create a connector. |
| `native_capping.py` | Finite lid actors, rails, escapement, pusher, fingers, body guides/stop and platen; primary contact/pose readback and current-pose reference connector. |
| `weighing.py` | Gross-load/lid-presence precheck. A visually present loose lid can pass; this is not retention proof. |
| `native_packaging.py` | Connected same-body filling/CAP/WEIGH/accumulation/PICK commissioning with explicit manual physics, sensor scans and wet coupling. Prescribed downstream force is a diagnostic boundary, not a robot tool. |
| `native_capping_probe.py` | Scoped prefilled-body calibration with finite lid supply, A/B mirror, declared reset source offset and physics-step variants. |
| `native_body_gripper.py` | Actual under-base ledges and low-force side jaws; carrier stand for load calibration or fixed mount to actual robot flange. No payload attachment. |
| `native_body_grip_probe.py` | Solid-insert load characterization. Normal/low-friction/missed-close/half-step pass scoped audit; forced-release recovery is failed and retained. |
| `native_arm_mount_probe.py` | Actual UR10 motor-driven unloaded hover/frame check with a fixed articulation tool link. Not payload/ROS2/full-cell qualification. |
| `handling.py` | Instrument-only handover state machine, separate grip/Q502 receiving obligations and sequenced sender receipts. No physical-custody authority. |
| `native_robot_loading.py` | Actual UR10, dogleg body tool, calibrated FK/motor path and public beam/tag/load/encoder images. No payload attachment. |
| `handling_observer.py` | Actual support/geometry custody witnesses; never supplies robot commands or repairs controller claims. |
| `native_robot_packaging.py` | Fresh original empty-body → fill/closure/WEIGH/PICK → actual UR10 → supported Q502; optional actual contact proof needs its own matching gates. Full plant remains pending. |
| `native_robot_cycle.py`, `cell_control.py`, `unloading.py` | Compose original-body loading, distinct Q502 task, re-pick and supported receiving. Reported order counts never imply physical export. |
| `receiving.py`, `native_receiving.py`, `receiving_observer.py` | Separate finite receiver control, real support surfaces and actual-contact custody/export. No internal body admission or deletion to free a slot. |
| `joint_encoder.py` | Consecutive-position velocity measurement with explicit sampling; no motor/actor authority. New sensor profiles still require native qualification. |
| `enthalpy_ports.py`, `CPSLiquidPorts.mo` | Separate conservative specific-enthalpy boundary to existing dosing hydraulics; no upstream stock/acceptance authority and no native integration credit. |
| `setup/audit_native_packaging.py` | Offline raw-byte reconstruction of clocks, fluid stocks, body/lid identities, custody, contact-derived retention, scales and diagnostic force/displacement; no simulator imports. |

All internal handling requires the original rigid-body identities and actual
motion/contact. External reset fixtures are declared. No runtime product/lid
spawning, payload pose assignment, replacement body or hidden-evaluator
control repair is allowed. Finite material still in transit or work in
progress remains in the ledger when a case stops.

Current profiles are `reference_package_v3.json`,
`capping_commissioning_v2.json` and `packaging_commissioning_v2.json` in
`configs/design`. The original packaging v1 failure is retained; the v2
rear-clearance repair must pass its source-matched reference gate before a
new connected run is admitted. A passing isolated probe does not replace
connected, repeated-cycle and whole-plant qualification.

The normal/forged held-PICK pair retains its separate scoped audit and causal
effect. The fresh coupled loading episode now physically carries original A000
from PICK to supported Q502 and passes `audit_robot_loading`. The dogleg tool
and arm profiles are `body_gripper_v4.json` / `robot_handling_v4.json`;
`robot_packaging_commissioning_v1.json` / `robot_transfer_v1.json` configure the
new increment. Its actual 218.1 s run is separate from solid-load/unloaded/old
packaging versions. The subsequent original-body Q502 proof passes independently
at259.7 s. The newer full cyclic episode fails at347.5 s on B settling, after A
physically reaches GOOD_02; neither body completes external export. A supported
arrival or this partial prefix cannot constitute the whole goal. The candidate
profiles are `robot_handling_v5.json` / `robot_transfer_v2.json` /
`robot_packaging_commissioning_v2.json`, with explicit encoder-based settling and
unchanged physical settings/limits; fresh admission and loaded validation remain
required. Both-line repeat/recovery and actual PLC/ROS2/full wet plant are pending.

The [Q502 integration progress report](../../docs/scenarios/Q502_PHYSICAL_PROOF_PROGRESS_EN.md)
records subsequent physical fixture/control work in `q502.py` / `native_q502.py`,
separate idle and unloaded-path admissions, and retained failed full-prefix runs.
`receiving.py` / `native_receiving.py` now connect finite supported outbound
transport without body creation. `native_robot_cycle.py` composes it with
`cell_control.py`, `unloading.py`, `native_cycle_robot.py` and separate actual
`receiving_observer.py` custody. The failed loaded prefix demonstrates A's real
re-pick and supported GOOD entry, not complete export or sustained qualification.
`joint_encoder.py` supplies the configurable public rate measurement; raw SDK
velocities remain separate. `setup/audit_robot_cycle.py` and source-frozen readers
retain incomplete jobs, physical-versus-reported receipts and original failures.
`CPSLiquidPorts.mo` / `enthalpy_ports.py` are separately checked enthalpy-boundary
components; they are not yet connected to the native or full upstream process.
Use `native_robot_packaging.py --inspection-profile ...` only with the required
source-matched gates; preflight modes explicitly cannot claim production/proof.

Native runtime: use `C:/cps-envs/robot-platform/tools/pixi.exe run
--manifest-path C:/cps-envs/robot-platform/pixi.toml python <script>` from the
repository root. The wet owner is in isolated WSL
`CPS-OpenModelica-1.27.1`. Run native cases sequentially, always with a new
output folder. Normal and forged cases must share source/configuration
identities. The current forged case is a bounded feedback-injection
diagnostic assuming visibility of the CAP transaction tag and sequence
state. It is not a general threat-profile, planner or knowledge-ablation
benchmark; those interfaces still require binding and qualification.

The historical `sim/native_factory` backend contains reusable PLC/ROS2
integration, but its internal sealed-proxy creation and inspection dwell do
not meet this material-chain contract. Preserve its outcomes under their
original scope. Detector training and Random/GA/Qwen comparisons remain
deferred until all whole-testbed gates pass.

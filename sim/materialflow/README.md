# Continuous material-flow backend under qualification

This is the current implementation direction for the
[whole-testbed goal](../../docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md). G0–G7 are
incomplete. See the [English body/robot progress report](../../docs/scenarios/ROBOT_BODY_HANDLING_PROGRESS_EN.md)
for actual evidence and retained failures.

The required path is finite ingredients → dual preparation/treatment/cooling
→ actual empty-container filling → finite physical lid feed/closure →
checkweigh → accumulation → body-gripping robot → mechanical retention
fixture → good/reject receiving → supported external export. Shared utilities,
recovered stock, CIP/waste and repeated production are part of the goal.
The current executable commissioning segment uses finite **prepared** liquid
at its inlet and stops at held PICK; it does not qualify that full path.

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

The normal/forged connected packaging pair now passes its scoped independent
audit and causal path reconstruction. The next priority is **the same original
produced body** moving from PICK through the actual UR10 to supported Q502,
then actual contact proof and receiving/export. Local tool/arm precursors do
not replace that integration. The current tool and arm profiles are
`body_gripper_v3.json` and `robot_handling_v3.json`. Their actual-payload,
external ROS2 and dropped-body recovery work remains incomplete.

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

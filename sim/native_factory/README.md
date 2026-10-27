# Continuous native factory

**Historical backend scope, updated 27 October 2026:** the episodes below
retain their original audits, but do not qualify the current
[whole-testbed material-loop goal](../../docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md).
This backend creates a sealed proxy at the filler boundary and uses a
surface-gripper/interlocked-dwell task. It does not demonstrate external
empty-body and lid ingress, actual filling/closure, body gripping and the
distinct mechanical retention fixture now required. Reuse its PLC/ROS2
adapters only with fresh integration checks. Current component work is in
`sim/materialflow`; see the [capper/integration report](../../docs/scenarios/CAPPING_INTEGRATION_PROGRESS_EN.md).
No historical two-delivery episode completes a current G0–G7 gate.

This backend joins real OpenModelica/FMI process execution, official OpenPLC
IEC control, an external ROS2/ros2_control controller and Isaac rigid handling.
It is a virtual testbed, not physical hardware footage.

The qualified example has two recipe production lines, shared water/hot/cold
resources, concentration/condensation and finite CIP stocks. Each filler output
creates its own mass/lineage-bound rigid actor. Physical buffers feed PLC release
permissions back to the corresponding process line. Custody requires actual
grip and lift; shipment requires actual inspection and stable physical delivery.

## Execute

The Windows ROS/Isaac runtime is isolated at `C:/cps-envs/robot-platform`.
The process owner runs in WSL `CPS-OpenModelica-1.27.1`. Prepare the pinned PLC
sources and compiler as documented in `docs/native_factory_architecture_v1.md`,
then run the compiler API and Linux build:

```text
node setup/compile_native_plc.mjs outputs/native_factory_plc_dev_v2/generated
wsl -d CPS-OpenModelica-1.27.1 --cd <Linux workspace path> /opt/cps-modelica/venv/bin/python -m setup.build_native_plc --output outputs/native_factory_plc_dev_v2
```

Use a fresh output directory for every run; incomplete/failed runs are retained.

```text
python -m setup.run_robotcell --task native_factory --plant-config configs/robot/native_factory_v1.json --output outputs/new_native_episode
python -m setup.audit_native_factory --run outputs/new_native_episode
```

The physical startup is a fresh cold prefix up to the first filler FILL state,
before any product exists. The external-robot backend is used throughout;
event-service completions are not substituted for robot deliveries.

## Matched actual recording cases

```text
python -m setup.prepare_native_video_cases --output outputs/new_native_cases
python -m setup.run_native_video_cases --cases outputs/new_native_cases --output outputs/new_native_suite
```

Run cases sequentially: the default ROS domain/namespace and local ports are
shared. Startup checks for prior task-owned controllers. Controller cleanup
terminates its owned process even when graceful RPC shutdown fails.

The recorded example in `outputs/native_video_suite_v3_20261024` passed all four
actual episode audits: normal, belt-command modification/recovery, photoeye
event interception and a failed-grip negative case. These are finite two-delivery
tasks with a common 240 s observation window. They are not a steady-capacity,
detector or equal-budget Random/GA/Qwen comparison.

## Interfaces and clocks

* Isaac physics: 1/60 s; process communication and PLC simulation tick: 0.1 s.
* OpenPLC wall scan: 20 ms. Repeated scans cannot advance simulated dwell.
* Modbus HR0-15 maps to IEC IW0-15; read-only HR64-76 maps to QW0-12.
* Network output reads use the official completed-scan callback snapshot,
  rather than flushing a partially enqueued live output image.
* Sequence/clock mismatch remains fatal and its raw response is retained.

The event gateway can modify or drop only configured interface payloads.
Observation permissions, allowed operations and knowledge are separate fields.
A reactive rule requires permission to observe its trigger surface. Knowledge
metadata is recorded; these fixed-rule videos do not evaluate LLM planning or
knowledge ablations. The gateway has no private actor/FMU/custody handles.

Concrete surfaces are lane A/B photoeyes, lane A/B belt commands and the admitted
ROS2 gripper command. This is application I/O interception, not a demonstrated
network exploit. Original/delivered values, hashes, event IDs and timestamps are
recorded separately from evaluator-only physical truth.

## Evidence and presentation

`setup/audit_native_factory.py` independently reconstructs process stocks and
boundaries and checks actor identity, mass/inertia/lineage, physical custody,
clocks, actual PLC/event correspondence and persisted PNG bytes. Attack cases
must actually change a declared payload. Belt recovery must deliver an existing
actor whose restoration did not reset its pose. Failed grip cannot claim a body.

`setup/finish_native_media.py` adds English evidence panels, local synthetic
narration and captions to actual captured frames. No poses are generated for
the video. `setup/report_native_factory.py` builds the English screenshot PDF.
Both require audited actual runs. Keep production source files unchanged across
matched episodes; source guards reject drift.

Vessels and normalized/saturating gauges are schematic process-state views.
Numeric OpenModelica telemetry is authoritative. Photoeyes and fixture presence
use declared geometric/velocity regions. Packages are rigid sealed proxies,
without slosh, seal or post-fill thermal-exchange models. Inspection is an
interlocked dwell; robot motor/contact energy is outside the process ledger.
Robot timing variation is retained; no bitwise physical replay is claimed.

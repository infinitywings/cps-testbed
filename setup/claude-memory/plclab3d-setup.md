---
name: plclab3d-setup
description: Blender + PLC-Lab 3D Studio + MQTT toolchain set up in CPS on 2026-10-14; where the knowledge lives
metadata:
  node_type: memory
  type: project
  originSessionId: 394ef46b-6445-415b-b959-c8852d7d43ff
  modified: 2026-10-14T21:20:23.487Z
---

On 2026-10-14 Claude set up Blender 5.2.1 (MHJ add-on, MCP for Blender, OptiX on RTX 4060),
PLC-Lab 3D Studio 1.6.0 (trial until 2026-10-29) and a local amqtt broker, and verified the
loop Blender → FBX → PLC-Lab → MQTT → Python soft-PLC with models/conveyor_demo.

**Why:** the user wants Claude to operate both tools freely.
**How to apply:** start from CPS/CLAUDE.md and the `plclab3d` skill; they hold the conventions
and traps (X axis mirrored, edit CadObjectsSettings.json only with PLC-Lab closed, broker must
listen on ::1). Mosquitto was not installed (UAC prompt cancelled) — amqtt is used instead.
Related: [[user-language-chinese]].

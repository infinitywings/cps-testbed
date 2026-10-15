---
name: plclab3d
description: Build and test PLC-Lab 3D Studio simulations with Blender. Use when creating or editing a 3D automation station (conveyors, cylinders, sensors, buttons, lamps, creators, robots) in Blender for PLC-Lab, tagging objects with PLC-Lab skills, exporting FBX, writing the I/O symbol table, binding skills to I/O, or running/testing a control program against the simulation over MQTT. Also covers rendering previews on the NVIDIA GPU and driving the PLC-Lab GUI.
---

# PLC-Lab 3D Studio + Blender

Pipeline: **Blender (model + skill tags) → FBX → PLC-Lab 3D Studio (physics, I/O) ⇄ MQTT ⇄ Python soft-PLC**.
Everything except opening the model / pressing RUN / Skill Manager edits can be done headless.

Paths (same layout on every machine; `setup/bootstrap.ps1` rewrites the user folder to the local Windows user):
- Blender 5.2.1: `C:\Users\missi\AppData\Local\Programs\Blender\Blender 5.2\blender.exe`
  (add-ons installed: MHJ "PLC-Lab 3D Studio Tools" v3.17, "MCP for Blender"; Cycles set to OptiX on the machine's NVIDIA GPU)
- PLC-Lab: `C:\Program Files (x86)\MHJ-Software\PLC-Lab-3D-Studio\PLC-Lab 3D Studio.exe` (v1.6.0, trial licence per machine, see below)
- MHJ examples (read-only reference): `C:\Users\missi\OneDrive\Documents\PLC-Lab-3D-Studio\`
- Scripts: `.claude/skills/plclab3d/scripts/` (run Python ones with the CPS venv: `.venv/Scripts/python.exe`)

Machines (toolchain verified on both 2026-10-14; check `nvidia-smi` / `hostname` if unsure which one you are on):
- Desktop `CHENGLONG-DESKT` (user `missi`): RTX 3090 24 GB; PLC-Lab trial until 2026-10-30. Also has Isaac Lab 3.0
  at `C:\isaac\IsaacLab` (needs `UV_PYTHON_PREFERENCE=only-system`, see `docs/DEPLOY.md` §11.1).
- Laptop `CERON-P16` (user `cheng`): RTX 4060 Laptop 8 GB; PLC-Lab trial until 2026-10-29.
- GUI coordinates differ per machine — `reference/gui-automation.md` has a section for each.

References — read the one you need:
- `reference/skills-catalog.md` — every `{Tag}`, its JSON class and fields, axis rules, observed behaviour
- `reference/project-files.md` — project folder, `station0.symbols.csv`, `CadObjectsSettings.json` rules, MQTT wire format
- `reference/gui-automation.md` — clicking through PLC-Lab with Windows-MCP (coordinates, IME, crops)

## 1. Model in Blender

Write a build script (template: `models/conveyor_demo/build.py`) and run it headless from the
CPS folder (Git Bash; shell variables don't persist between calls, so set it in each command):

```bash
BLENDER="/c/Users/missi/AppData/Local/Programs/Blender/Blender 5.2/blender.exe"
"$BLENDER" -b --factory-startup --python-exit-code 1 -P models/<name>/build.py
```

MHJ CAD rules: metres, unit scale 1.0, everything above z=0, ≤20 m, ≤2000 objects,
origin = pivot of motion, moving assemblies as parent → child chains, scale applied.

Naming = behaviour. Put skill tags and the I/O symbol in the object name:
`Belt {Conveyor}{-X}{Collider} M1`, `Sensor B1 {LightBarrier}{Y}`, `{SwitchOrButton}{NC} S2`,
`{Lamp}{GREEN} P1`, `Creator{Creator} K1` with child `Part{Player}{Collider}`, `Bin{Destroyer}`.

Traps (all observed):
- **X is mirrored**: PLC-Lab "forward" along `{X}` is Blender −X. Use `{-X}` to move towards Blender +X.
- **Light barrier origin is the emitter**; the beam runs along the axis tag for the object's length.
  Any collider in the beam (rails, frames) interrupts it permanently.
- Conveyor material named `Universal-Belt` gets the animated belt texture.
- **Creator copies spawn at the Creator's origin**, not at the template. Put the origin a few cm
  above where parts should land and park the `{Player}` template child out of the way — it stays
  in the scene as a static collider in RUN, so parts spawned onto it pile up and get flung off.
- Object names are the keys for all PLC-Lab settings — don't rename tagged objects casually.

Check, export, look:

```bash
"$BLENDER" -b models/<name>/<name>.blend -P .claude/skills/plclab3d/scripts/inspect_blend.py        # lint tags & CAD rules
"$BLENDER" -b models/<name>/<name>.blend --python-exit-code 1 -P .claude/skills/plclab3d/scripts/export_fbx.py -- models/<name>/<name>.fbx
"$BLENDER" -b --factory-startup -P .claude/skills/plclab3d/scripts/inspect_blend.py -- models/<name>/<name>.fbx   # verify tags survived
"$BLENDER" -b --factory-startup models/<name>/<name>.blend -P .claude/skills/plclab3d/scripts/render_preview.py -- models/<name>/preview.png
```

`export_fbx.py` calls MHJ's own "Apply Scale & Export as FBX" operator (FBX_SCALE_UNITS).
`render_preview.py` renders with Cycles on the NVIDIA GPU (OptiX) and frames the scene automatically;
pass `--cpu` to compare. For interactive work (live viewport screenshots, poking at a scene the user
has open), use the `blender` MCP server instead — it needs the Blender window open (the add-on
auto-starts its server on port 9876).

## 2. I/O table

Write `models/<name>/station0.symbols.csv` before the first open
(`Address;Symbol;Type;Comment`, `I…` = sensors, `Q…` = actuators; see project-files.md).

## 3. Open in PLC-Lab and bind

Needs the GUI (see gui-automation.md): open the `.fbx`, set device = MQTT (localhost), check the
Tags panel shows your symbols. Sensors and lamps bind their plain-word symbol automatically.
Actuator inputs need binding once — either in the Skill Manager (screwdriver icon) or, **with
PLC-Lab closed**, via:

```bash
.venv/Scripts/python.exe -I .claude/skills/plclab3d/scripts/cad_settings.py models/<name> show
.venv/Scripts/python.exe -I .claude/skills/plclab3d/scripts/cad_settings.py models/<name> set "<object name>" ConveyerBeltProperties 'MoveForward="M1"' Axis=3
.venv/Scripts/python.exe -I .claude/skills/plclab3d/scripts/cad_settings.py models/<name> adopt <backup.json> "<old name>" "<new name>"
```

`set` only edits existing entries (PLC-Lab writes an entry the first time a skill is touched in
the Skill Manager). After changing the Blender model, re-export and click **Reload Model** — it
re-imports the FBX and keeps settings for unchanged object names.

## 4. Run and test over MQTT

```bash
.venv/Scripts/amqtt.exe -c tools/mqtt/broker.yaml                       # background; localhost:1883 (IPv4 + IPv6)
.venv/Scripts/python.exe .claude/skills/plclab3d/scripts/mqtt_monitor.py --seconds 60      # watch every signal
.venv/Scripts/python.exe .claude/skills/plclab3d/scripts/plc_mqtt.py --symbols models/<name>/station0.symbols.csv --program models/<name>/control.py --seconds 60 --log
```

Press RUN in PLC-Lab first. The control program defines `setup(st)` and `cycle(i, o, st, dt)`
(template: `models/conveyor_demo/control.py`); `st.rising("S1")` / `st.falling("S2")` give
edges. On exit the runner resets all outputs to 0 and prints the final state, which is the test
result. Handle inputs edge-based at start-up: they read False until PLC-Lab first publishes them.
Parts left on the belt by the last run stay there (M1 is reset, the scene is not) and arrive
first in the next one — click **Reload Model** for a clean scene before a counted test.

Verify visually with a full-resolution screen crop (gui-automation.md) — the log proves the I/O,
the picture proves the physics.

## When something is off

| Symptom | Cause |
|---|---|
| "Connection to MQTT broker failed" on RUN | broker not running, or only on 127.0.0.1 (PLC-Lab uses ::1) |
| Outputs arrive (Tags panel highlighted) but nothing moves | actuator field still `0`/`1` — bind it |
| Light barrier never changes | beam passes through a collider, or origin at the beam centre |
| Parts move the wrong way | X mirroring — flip the axis tag / Axis enum |
| Parts tower up at the creator, fly off, fewer reach the sensor than were created | template (or other collider) right under the Creator's origin; or CreateNextItem held TRUE — set PauseInSecondsAfterCreate > pulse length |
| Bindings vanished after editing JSON | file edited while PLC-Lab was open, or object renamed |

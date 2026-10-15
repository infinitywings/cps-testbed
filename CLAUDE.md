# CPS workspace

Cyber-physical systems work: 3D automation stations modelled in **Blender 5.2**, simulated in
**PLC-Lab 3D Studio 1.6** (MHJ-Software), controlled by Python soft-PLCs over **MQTT**.
For any modelling / simulation / control task, load the `plclab3d` skill first
(`.claude/skills/plclab3d/SKILL.md`) — it has the tag conventions, scripts and the traps.

## Layout

- `models/<station>/` — one folder per station = one PLC-Lab project:
  `build.py` (Blender build script, the source of truth), `<station>.blend`, `<station>.fbx`,
  `station0.symbols.csv` (I/O table), `control.py` (soft-PLC program), plus files PLC-Lab writes.
  `models/conveyor_demo/` is the working reference station.
- `.claude/skills/plclab3d/` — skill: `scripts/` (export, lint, preview render, MQTT runner/monitor,
  CadObjectsSettings editor) and `reference/` docs.
- `tools/mqtt/broker.yaml` — local broker config.
- `docs/` — `PROJECT_CONTEXT.md` (goal: executable CPS anomaly-detection benchmark, architecture, status, next
  steps — read it before planning new work), `RELATED_WORK.md`, `DEPLOY.md` (moving to another machine).
- `setup/` — `bootstrap.ps1` (new-machine setup), `verify.ps1` (headless self-test, touches no project files),
  `isaaclab.ps1` (Isaac Lab 3.0 kit-less install), `make_package.ps1` (builds `dist/CPS-package-*.zip`).
- `pyproject.toml` / `.venv` — uv environment (paho-mqtt, amqtt). Use `.venv/Scripts/python.exe`
  or `uv run`; add packages with `uv add`.
- `.mcp.json` — `blender` MCP server (MCP for Blender, telemetry off).

## Running things

```bash
# Blender, headless (Git Bash)
BLENDER="/c/Users/missi/AppData/Local/Programs/Blender/Blender 5.2/blender.exe"
"$BLENDER" -b --factory-startup --python-exit-code 1 -P models/<station>/build.py

# MQTT broker (run in background; needed whenever PLC-Lab runs with the MQTT device)
.venv/Scripts/amqtt.exe -c tools/mqtt/broker.yaml

# soft-PLC against the running simulation (press RUN in PLC-Lab first)
.venv/Scripts/python.exe .claude/skills/plclab3d/scripts/plc_mqtt.py \
  --symbols models/<station>/station0.symbols.csv --program models/<station>/control.py --seconds 60 --log
```

- Prefer headless Blender scripts for anything repeatable; keep `build.py` the source and
  regenerate `.blend`/`.fbx` from it. Use the `blender` MCP only for interactive inspection of a
  Blender window the user has open.
- Blender renders on the NVIDIA RTX 4060 (Cycles/OptiX, saved in user prefs). Headless runs with
  `--factory-startup` ignore prefs — `render_preview.py` selects the GPU itself; do the same in
  any new render script.
- PLC-Lab has no CLI/API: opening a model, RUN/STOP and Skill Manager edits go through the GUI
  (Windows-MCP, see the skill's `reference/gui-automation.md`). Ask before taking over the
  user's screen if they may be working.

## Rules

- Don't edit a project's `CadObjectsSettings.json` while PLC-Lab is open — it is overwritten
  from memory on reload/exit. Use `cad_settings.py` (keeps backups).
- Renaming a tagged object in Blender drops its PLC-Lab settings; carry them over with
  `cad_settings.py adopt`.
- Never click Windows firewall / UAC prompts for the user; tell them instead.
- Don't modify the MHJ example projects in `~/OneDrive/Documents/PLC-Lab-3D-Studio/` — copy
  into `models/` first.
- PLC-Lab is a trial licence valid until 2026-10-29; mention it if work depends on it after that.

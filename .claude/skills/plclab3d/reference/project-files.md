# PLC-Lab 3D Studio project files and protocols

Verified against PLC-Lab 3D Studio 1.6.0 (trial) on 2026-10-14 unless marked otherwise.

## Project folder

A project is the folder that holds the FBX. Opening `<name>.fbx` creates the rest:

| File | Written by | Editable by Claude? |
|---|---|---|
| `<name>.blend` / `<name>.fbx` | Blender / export_fbx.py | yes, it's the source |
| `station0.symbols.csv` | you, or PLC-Lab's Tags editor | **yes** (write it before first open) |
| `CadObjectsSettings.json` | PLC-Lab | **only while PLC-Lab is closed** — see below |
| `Backup-CadObjectSettings/` | PLC-Lab, cad_settings.py | read for recovery |
| `MqTTSettings.settings.xml`, `S71200Settings.settings.xml`, … | PLC-Lab device dialog | yes (UTF-16 XML), app closed |
| `CSharpSettings.settings.xml`, `MyScript/Program.cs` | PLC-Lab (CSharpScript device) | Program.cs yes |
| `ProjectSettings.bin` | PLC-Lab (encoded; holds the selected device) | no |
| `<name>.plclab3d` (+ `.identity`) | PLC-Lab binary cache of the FBX | no |
| `camera-views.xml`, `<name>.camera.xml` | PLC-Lab | rarely |
| `doc/doc-en.md` | you | yes, task description shown in the app |
| `SymbolicExport/` | "Symbole/Tags exportieren" button | read-only reference (python, OPC UA, TIA, RSLogix…) |

## station0.symbols.csv

`Address;Symbol;Type;Comment`, one line per signal, no header, `;` separated, CRLF.

```
I0.0;S1;BOOL;Start button
I0.2;B1;BOOL;Light barrier
IW20;Level;INT;Analog input
Q0.0;M1;BOOL;Conveyor forward
QD4;Speed;FLOAT;Analog output
M2000.0;Intern_VoltageIsOn;BOOL;internal
```

- `I…`/`E…` = PLC input (sensor → controller), `Q…`/`A…` = PLC output (controller → actuator),
  `M…` = marker (not sent over MQTT).
- Types seen: `BOOL`/`Bool`, `INT`/`Int16`/`INT16`, `FLOAT`/`Float`, `Byte`.

## CadObjectsSettings.json

JSON array; one entry per (object, skill) whose settings differ from the defaults:

```json
{"tagName": "Belt {Conveyor}{-X}{Collider} M1",
 "classPropertiesName": "ConveyerBeltProperties",
 "classData": {"Axis": 3, "MoveForward": "M1 ;Conveyor forward", "SpeedDefault": 4.0, "...": "...",
               "Id": 1, "ObjectName": "Belt {Conveyor}{-X}{Collider} M1"},
 "SkillVariant": 1}
```

Rules learned the hard way:
- PLC-Lab rewrites the file **from memory** on open, on "Reload Model" and on exit. An edit
  made while the project is open is silently overwritten. Close PLC-Lab, edit, reopen.
- On save it **drops entries whose object no longer exists**, so renaming an object in
  Blender loses its settings. Recover with
  `cad_settings.py <proj> adopt <proj>/Backup-CadObjectSettings/<latest>.json "<old>" "<new>"`.
- Ctrl+S does nothing; "Reload Model" is the way to make it save.
- MHJ's docs say not to hand-edit; `cad_settings.py` keeps a backup before every write.

## MQTT device (how Claude drives the simulation)

- In PLC-Lab: device dropdown → `MQTT`; wrench → `IP-Adresse: localhost`, `UseMainTopic` off.
  Stored in `MqTTSettings.settings.xml`.
- PLC-Lab resolves `localhost` to **IPv6 `::1`**. The broker must listen there too
  (`tools/mqtt/broker.yaml` binds `localhost:1883`, which covers 127.0.0.1 and ::1).
  Symptom otherwise: "Connection to MQTT broker failed" when pressing RUN.
- Topic = `[MainTopic]` + symbol name. PLC-Lab publishes every `I…` symbol and subscribes to
  every `Q…` symbol. Payload is raw little-endian binary: BOOL 1 byte, INT int16 2 bytes,
  FLOAT float32 4 bytes (MHJ sample `PLC-Lab_002_MQTT_Python.zip`, confirmed live).
- PLC-Lab only connects in RUN mode; it publishes inputs on change.
- The Tags panel highlights TRUE signals, so it is a quick visual check that outputs arrive.

## Other devices (not tested here)

Autopilot, PlcSimAdvanced, Step7ClassicPlcSim300, TiaPortalPlcSim300/1200/1200G2/1500,
GrafcetStudio, WinSPSS7V6, S7-1200/1500/300/400 over Ethernet, SimaticNet, NetLinkPro,
SiemensLogo, OpcUa (PLC-Lab is the client; server needs a variable list node named `IO`),
AllenBradleyPlc (EtherNet/IP), MQTT, InternDevice, CSharpScript (`MyScript/Program.cs`,
class `CSharpScript4Model`, reloaded on save). The DeviceConnector server listens on TCP 8080.

## Licence

Trial licence valid until 2026-10-29 (shown on the start screen). Earlier Player versions
only simulated models 002 and 019; the Studio trial simulated a custom model fine.

# Driving the PLC-Lab GUI with Windows-MCP

PLC-Lab is a Unity app: its own widgets are **not** in the Windows accessibility tree, so
Windows-MCP `Snapshot` only sees the title bar. Click by coordinates. Native dialogs (Open
File) are accessible normally. There is no command line, no API, and a model path passed
as an argument is ignored (v1.6.0).

## This machine (3 monitors)

- The bottom monitor is the primary display: 3840×2400 physical, virtual origin (0,0).
  Windows-MCP screenshots stitch all monitors into one 3840×4800 image shown downscaled
  (~864×1080); convert: `x = img_x × 4.444`, `y = img_y × 4.444 − 2400`.
- `Screenshot(display=[n])` fails here; use the full screenshot.
- To read small text, grab a full-resolution crop instead of the downscaled screenshot:
  ```powershell
  Add-Type -AssemblyName System.Drawing; $b = New-Object System.Drawing.Bitmap 840,720
  $g=[System.Drawing.Graphics]::FromImage($b); $g.CopyFromScreen(3000,230,0,0,$b.Size); $b.Save("$env:TEMP\crop.png")
  ```
  then Read the PNG.
- The Microsoft Pinyin IME is often in Chinese mode, which mangles typed text. Put text on
  the clipboard (`Set-Clipboard`) and paste with Ctrl+V instead of `Type`.

## PLC-Lab window maximized on the primary monitor (screen coordinates)

| Action | How |
|---|---|
| Launch | `Start-Process "C:\Program Files (x86)\MHJ-Software\PLC-Lab-3D-Studio\PLC-Lab 3D Studio.exe"` (~12 s), then `App(mode=switch, name="PLC-Lab 3D Studio")` + `win+up` |
| Open model | folder icon (53,102) → native dialog → `alt+n`, paste the .fbx path, Enter. Title becomes `PLC-Lab 3D Studio - 1.6.0 - [name]`. (F3 did not open the dialog.) |
| RUN / STOP | play button (160,102) toggles; first click after focusing may only focus the window. Clicking the folder icon in RUN also stops. |
| Device | dropdown (431,102) → list; MQTT at (324,1155) |
| Device settings | wrench (658,102) |
| Skill Manager | screwdriver (933,103). Left list: object → skill; click a skill name to open its properties on the right (panel x≈3000–3840). |
| Edit a property | click the field, Ctrl+A, Ctrl+V (clipboard), Enter. Symbol fields resolve to `"M1 ;comment"`. |
| Reload Model | button at (1631,2151): re-imports the FBX **and saves** CadObjectsSettings.json |
| Close | window close (3780,27); saves on exit |

Coordinates shift if the window is not maximized or the layout changes — confirm with a
screenshot before clicking.

## Firewall

On first start Windows asks to let `Mhj.DeviceConnector.Server` through the firewall. That is
the user's decision — never click it. Localhost MQTT works either way; the user allowed it
on 2026-10-14.

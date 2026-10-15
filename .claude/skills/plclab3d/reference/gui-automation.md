# Driving the PLC-Lab GUI with Windows-MCP or computer-use

PLC-Lab is a Unity app: its own widgets are **not** in the Windows accessibility tree, so
Windows-MCP `Snapshot` only sees the title bar. Click by coordinates. Native dialogs (Open
File) are accessible normally. There is no command line, no API, and a model path passed
as an argument is ignored (v1.6.0).

## Laptop (RTX 4060, 3 monitors, Windows-MCP)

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

## Laptop: PLC-Lab window maximized on the primary monitor (screen coordinates)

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

## Desktop (RTX 3090, 1 monitor, Claude desktop computer-use)

Measured 2026-10-14 with the `mcp__computer-use__*` tools (Windows-MCP was not used).

- One monitor, 3840×2160 physical at 175 % scaling (logical 2194×1234). Taskbar at the bottom.
- computer-use screenshots are 1456×819 and click coordinates are given **in that image
  frame**; the tool scales them. Physical pixel = image × 2.637. `zoom` on a region gives the
  full-resolution crop for small text, so the PowerShell crop trick is not needed.
- Grant access with `request_access(["PLC-Lab-3D-Studio"], clipboardWrite=true)`. The Open File
  dialog belongs to the PLC-Lab process and needs no extra grant. Windows of other apps are
  masked in screenshots.
- Microsoft Pinyin IME is installed (tray shows 中/英, it flipped to 中 while the dialog was
  open): `write_clipboard` the path, then Ctrl+A, Ctrl+V in the field.
- Licence on this machine (start page, 2026-10-14): `Lizenz:TRIAL`, valid until 10/30/2026
  ("Gültig für 15 Tage"), bound to `missi@CHENGLONG-DESKT`.
- The toolbar is different in RUN: the folder icon disappears and RUN/STOP moves to the
  far left. STOP resets the scene (parts on the belt vanish).

PLC-Lab maximized (double-click its title bar). Coordinates = computer-use image frame
(1456×819); physical pixels in brackets.

| Action | How |
|---|---|
| Launch | only if PLC-Lab is not running (see traps below): `open_application("PLC-Lab-3D-Studio")`, wait ~12 s; opens as a ~725×410 (image frame) window in the middle — double-click its title bar to maximize |
| Open model | folder icon (14,27) [37,71], STOP mode only → Open File dialog top-left; File name field (358,364) [944,960]: click, Ctrl+A, Ctrl+V, Enter. Title becomes `PLC-Lab 3D Studio - 1.6.0 - [conveyor_demo]` |
| RUN | play button (42,27) [111,71] in STOP mode. Banner turns `RUN-Modus`, status bar shows `IO-Rate:…ms` when MQTT is connected |
| STOP | in RUN the same button is at (14,27) [37,71] |
| Device | dropdown (113,27) [298,71] → list; MQTT at (86,311) [227,820] |
| Device settings | wrench (175,27) [461,71] → `MqTTSettings` panel on the right: IP-Adresse (1373,88), UseMainTopic checkbox (1300,118); close X (1448,67) [3819,177] |
| Skill Manager | (248,27) [654,71], tooltip "Skill Manager anzeigen/verbergen" (in RUN the same icon sits at about (118,27), not hover-checked) |
| Settings | gear (267,27) [704,71] |
| Reload Model | button (651,752) [1717,1983] |
| Close | window close (1440,7) [3798,18]; saves settings on exit |
| Belt close-up | `zoom` region (450,150)–(910,380); belt end + bin (700,150)–(900,250) |
| Camera views | buttons at the bottom: 3D (701,752), L (720), R (739), F (759), B (778), T (798), 180 (817). F = orthographic front view, X mirrored (Blender +X is image left) |

Traps found on 2026-10-15 (stacking calibration, `sim/calib/stacking`):

- **Never `open_application` while PLC-Lab is minimized.** It starts a second instance. Two instances
  share one `Mhj.DeviceConnector.Server`. The first instance kept getting M1 but its belt stopped moving.
  After it was closed, the second showed "Device Connector nicht gefunden". To bring the window back, restore
  it with `ShowWindow(hwnd, 3)` from PowerShell. If you are unsure, close every instance and
  `Start-Process` the exe once.
- **Don't click Reload Model in RUN.** It reset the camera, left a `STOP-Modus` banner over a RUN toolbar, and
  the next clicks went astray. **STOP itself resets the scene**, so for a clean run use STOP → RUN.
- In RUN the toolbar **auto-hides**: hover (42,27) for ~1 s before clicking STOP at (14,27). A first click
  after focusing can be swallowed. Check the mode from the banner colour (teal = RUN, yellow = STOP) with a
  capture, not by assuming.
- computer-use screenshots can keep a **stale mask** of another app's window over PLC-Lab, even when that
  window is behind it. To see the real screen, use `sim/calib/stacking/capture.ps1` (physical pixels).
  Also, the Claude window floats over the right part of the screen (x > ~2700 physical). Keep capture
  regions left of it.
- Front-view capture used for the calibration (maximized, button F): region X 820, Y 780, W 1900, H 520
  physical. Rail band rows 254-313, belt x = +0.6 at column 380, 1220 px/m, emitter at x = 0.421 m.
- The share icon (or a stray click near it) saves `models/<station>/Screenshots/Screenshot___<date>.png`.

## Firewall

On first start Windows asks to let `Mhj.DeviceConnector.Server` through the firewall. That is
the user's decision — never click it. Localhost MQTT works either way; the user allowed it
on the laptop on 2026-10-14.

Desktop, 2026-10-14: a `Windows Security` window (process PickerHost) was open while
PLC-Lab ran; it was not touched. Two inbound **Block** rules for `plc-lab 3d studio.exe`
already existed, none for `Mhj.DeviceConnector.Server`. MQTT to localhost worked anyway.

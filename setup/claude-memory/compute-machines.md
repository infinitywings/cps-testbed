---
name: compute-machines
description: "Which machines the user has for CPS simulation work and what each can run (Isaac, Blender, PLC-Lab)"
metadata:
  node_type: memory
  type: reference
  originSessionId: 759d9da3-4018-4e6a-b0ed-a7f07ca021a7
  modified: 2026-10-14T23:11:11.653Z
---

- **This laptop** (where CPS workspace, Blender 5.2, PLC-Lab live): RTX 4060 Laptop, 8 GB VRAM — below Isaac Sim's
  16 GB minimum; fine for Blender/Cycles and PLC-Lab.
- **Second machine**: RTX 3090 (24 GB) + 128 GB RAM, **Windows 11** (stated 2026-10-14). Planned dev box for Isaac Lab
  (kit-less Newton first) as the fast search tier of the benchmark. Not yet reachable from Claude Desktop: the only
  saved SSH connection on 2026-10-14 was `wsl` (local WSL, /home/ceron/workspace).
- Proposal also lists two 4-GPU RTX A6000 workstations and shared H200 time; H100/H200 lack RT cores, so full Isaac Sim
  is unsupported there.

Related: [[career-proposal]], [[plclab3d-setup]].

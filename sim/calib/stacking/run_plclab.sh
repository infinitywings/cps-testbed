#!/bin/sh
# Run one calibration scenario in PLC-Lab 3D while capturing its front view.
#   sim/calib/stacking/run_plclab.sh <scenario> <runs_dir> [repeat-tag]
# Prerequisites (GUI, see .claude/skills/plclab3d/reference/gui-automation.md, section "Desktop"):
#   broker running; ONE PLC-Lab instance with conveyor_demo open, maximized, camera button F (front view),
#   STOP -> RUN just before this script (STOP resets the scene). The capture window below is for that layout
#   on the RTX 3090 desktop (3840x2160); check it with a single capture before a new series.
set -e
CPS="$(cd "$(dirname "$0")/../../.." && pwd)"
S=$1; OUT="$2/$S${3:+_$3}"
rm -rf "$OUT"; mkdir -p "$OUT"
powershell -NoProfile -ExecutionPolicy Bypass -File "$CPS/sim/calib/stacking/capture.ps1" \
  -X 820 -Y 780 -W 1900 -H 520 -Seconds 44 -Fps 5 -Out "$OUT/frames" > "$OUT/capture.log" 2>&1 &
sleep 1.5
cd "$CPS" && CPS_CALIB_SCENARIO="$S" .venv/Scripts/python.exe .claude/skills/plclab3d/scripts/plc_mqtt.py \
  --symbols models/conveyor_demo/station0.symbols.csv --program sim/plclab/schedule_control.py \
  --cycle-ms 10 --seconds 40 --log > "$OUT/plc.log" 2>&1
wait
tail -1 "$OUT/plc.log"

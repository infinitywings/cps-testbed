# v3 (revisions R1 and R2, declared in the doc before each fix): R1 writes the block-C in-flight term without NOT over an
# expression; R2 declares PStopHold in Scan-call order. Otherwise identical to launch_w5_v1.ps1 except its output folder.
# S1 W5 acceptance (docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md, "Acceptance"), run on the committed
# implementation. Items: 1 unit tests; 2 the declared parity variant (R4 manifest + the parity planned_stop key) and its
# twin-only run (Windows side); 3 the planned-stop variant of the C1 plant program, compiled and built, and its open-loop
# PLC/twin parity of stop -> STOPPED -> resume with a journal restart (kill + recover) at STOPPED; 4 the gate-C variant
# (gate-C manifest + the S1 v3 plan's native_line and planned_stop keys) compiled and built; 5 regenerate every program
# from its recorded manifest (must equal the committed ones), compile + build the default dry program; 6 R4-P1 identity
# (replay, gap, repeat) and S0-6P end to end (received, diverted, refused); 7 plant C2 compile + build, C2-P1 replay
# (+ both denials) and C3-P1 restart re-drive with six restarts; 8 plant gate C default compile + build.
# Coordination: before the first distro step the script waits Windows-side (no distro command) until no M1e-a or
# merge-check launcher runs, then holds the machine-wide runtime lock (setup/runtime_lock.ps1) for every distro step.
# Before each runtime step it also checks that no plc_main and no lock-less merge-check launcher runs (a second guard;
# other launchers that wait on the lock are not waited for, or the two would deadlock). Every step writes its own log;
# a nonzero exit is recorded and the script continues so each verdict is preserved.
$ErrorActionPreference = 'Continue'
Set-Location (Resolve-Path "$PSScriptRoot/../../..")
. "$PSScriptRoot/../../../setup/runtime_lock.ps1"
$Root = (Get-Location).Path
$O = 'outputs/s1_w5_20261204_v3'
$Py = Join-Path (Split-Path (git rev-parse --path-format=absolute --git-common-dir)) '.venv/Scripts/python.exe'
$Mnt = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')
$Distro = 'CPS-OpenModelica-1.27.1'
$Build = '/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/bin/python3'
$Venv = '/opt/cps-modelica/venv/bin/python'
$Opc = '/opt/cps-modelica/opcua-client-2.1.0/bin/python'
$R4 = 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1'
$C1 = 'outputs/plant_plc_c1_20261117/c1_v1/attempt_1'
$C2 = 'outputs/plant_plc_c2_20261117/c2_v1/attempt_2'
$R4Man = 'outputs\dry_plc_r4_20261116\trace_v1\attempt_1\manifest.json'
$CellMan = 'outputs\ros2_robot_cycle_20261109\r1c_v2\attempt_2\manifest.json'
$GcMan = 'outputs\plant_gc_20261118\dev_gc_smoke_v1\attempt_1\manifest.json'
$Plan = 'configs/design/robot_packaging_native_line_hfix_s1_v3.json'
$VarMan = "$O/s1_w5_variant_manifest.json"
$GcVarMan = "$O/s1_w5_gate_c_variant_manifest.json"
New-Item -ItemType Directory -Force $O | Out-Null
function Wait-Others([string]$Pattern) {
  # Windows side only: wait until no other process command line matches the pattern (checked every 60 s).
  $t0 = Get-Date
  while ($true) {
    $other = Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match $Pattern -and $_.CommandLine -notmatch 'launch_w5_' }
    if (-not $other) { break }
    Start-Sleep -Seconds 60
  }
  $w = [int]((Get-Date) - $t0).TotalSeconds
  if ($w -gt 0) { "waited $w s (Windows side) for: $Pattern" }
}
function Wait-Runtime([string]$Step) {
  # Free = no plc_main and no lock-less merge-check launcher on three consecutive checks 20 s apart (inside the lock).
  $free = 0
  for ($i = 0; $i -lt 540; $i++) {
    $busy = & wsl.exe -d $Distro -- sh -c "pgrep -f '[p]lc_main' || true" 2>$null
    $other = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'launch_merge_v1' }
    if ($busy -or $other) { $free = 0 } else { $free++ }
    if ($free -ge 3) { if ($i -gt 2) { "$Step waited $($i * 20) s for another plc_main or merge-check launcher" }; return }
    Start-Sleep -Seconds 20
  }
  "$Step proceeding after 10800 s: another plc_main or launcher is still running (the runtime will refuse if it holds the socket)"
}
function Wsl([string]$Log, [string[]]$Cmd) {
  & wsl.exe -d $Distro --cd $Mnt -- env "PYTHONPATH=$Mnt" @Cmd *> "$O/$Log.log"
  "$Log exit $LASTEXITCODE"
}
function Wsl-Runtime([string]$Log, [string]$Out, [string[]]$Cmd) {
  # A runtime step. If the runtime refused because another job's runtime owned the socket (nothing was run), the
  # refused attempt's log is kept, its empty output folder removed, and the step retried after the wait (at most 5 times).
  for ($a = 1; $a -le 5; $a++) {
    Wait-Runtime $Log
    Wsl $Log $Cmd
    if (-not (Select-String -Quiet -Path "$O/$Log.log" -Pattern 'Another OpenPLC runtime owns this distro')) { return }
    Move-Item -Force "$O/$Log.log" "$O/$Log.refused_$a.log"
    if (Test-Path $Out) { Remove-Item -Recurse -Force $Out }
    "$Log refused by another job's runtime (attempt $a); retrying"
  }
}
"== S1 W5 acceptance $(Get-Date -Format o) at $(git rev-parse HEAD)"

# 1 unit tests (Windows side)
& $Py -m unittest tests.test_s1_w5_planned_stop tests.test_s1_w3b_join tests.test_s1_w3a_runner tests.test_s1_w1_parity tests.test_s06p_registers tests.test_s01n_v4 tests.test_s1_w4_slots *> "$O/unit_tests.log"
"unit tests exit $LASTEXITCODE"
& $Py -m unittest discover -s tests -p 'test_materialflow_*.py' *> "$O/unit_tests_materialflow.log"
"materialflow unit tests exit $LASTEXITCODE"

# 2 the declared parity variant and its twin-only run (Windows side, no runtime)
& $Py setup/check_s1_w5_planned_stop.py $R4 --write-manifest $VarMan *> "$O/write_variant_manifest.log"
"variant manifest exit $LASTEXITCODE"
& $Py setup/check_s1_w5_planned_stop.py $R4 --manifest $VarMan --twin-only --output "$O/parity_twin" *> "$O/parity_twin.log"
"parity_twin exit $LASTEXITCODE"

# Distro steps: wait Windows side for M1e-a and the merge check, then hold the runtime lock
Wait-Others 'm1ea_wait_launch|launch_m1ea_|launch_merge_v1'
$lock = Enter-RuntimeLock 'w5'
try {
  # 3 planned-stop variant of the C1 plant program and its open-loop PLC/twin parity (with a restart at STOPPED)
  & $Py setup/gen_plant_plc.py --manifest $VarMan *> "$O/gen_plant_variant.log"
  "gen plant C1 variant exit $LASTEXITCODE"
  Copy-Item plc/plant/plan_constants.json "$O/variant_plan_constants.json"
  node setup/compile_plant_plc.mjs "$O/plant_build_variant/generated" plc/plant *> "$O/compile_plant_variant.log"
  "compile plant C1 variant exit $LASTEXITCODE"
  Wsl 'build_plant_variant' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_build_variant", '--source-dir', 'plc/plant')
  Wsl-Runtime 'parity_plc' "$O/parity_plc" @($Opc, 'setup/check_s1_w5_planned_stop.py', $R4, '--manifest', $VarMan, '--build', "$O/plant_build_variant", '--output', "$O/parity_plc")

  # 4 gate-C variant with the S1 v3 plan (build only)
  & $Py setup/check_s1_w5_planned_stop.py --write-gate-c-manifest $GcVarMan --base-manifest $GcMan --plan $Plan *> "$O/write_gate_c_variant_manifest.log"
  "gate C variant manifest exit $LASTEXITCODE"
  & $Py setup/gen_plant_gc_plc.py --manifest $GcVarMan *> "$O/gen_plant_gc_variant.log"
  "gen plant gate C variant exit $LASTEXITCODE"
  Copy-Item plc/plant_gc/plan_constants.json "$O/gate_c_variant_plan_constants.json"
  node setup/compile_plant_plc.mjs "$O/plant_gc_build_variant/generated" plc/plant_gc *> "$O/compile_plant_gc_variant.log"
  "compile plant gate C variant exit $LASTEXITCODE"
  Wsl 'build_plant_gc_variant' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_gc_build_variant", '--source-dir', 'plc/plant_gc')

  # 5 regenerate every program from its recorded manifest; they must equal the committed ones
  & $Py setup/gen_cell_plc.py --manifest $CellMan *> "$O/gen_cell.log"
  & $Py setup/gen_dry_plc.py --manifest $R4Man *> "$O/gen_dry.log"
  & $Py setup/gen_plant_plc.py --manifest $R4Man *> "$O/gen_plant.log"
  & $Py setup/gen_plant_c2_plc.py --manifest $R4Man *> "$O/gen_plant_c2.log"
  & $Py setup/gen_plant_gc_plc.py --manifest $GcMan *> "$O/gen_plant_gc.log"
  git diff --exit-code --quiet -- plc 2>$null
  "regenerated programs equal the committed ones: $($LASTEXITCODE -eq 0)"
  git diff --stat -- plc *> "$O/regenerated_diff_stat.log"
  node setup/compile_dry_plc.mjs "$O/plc_build_acc/generated" *> "$O/compile_dry.log"
  "compile dry exit $LASTEXITCODE"
  Wsl 'build_dry' @($Build, 'setup/build_dry_plc.py', '--output', "$O/plc_build_acc")

  # 6 R4-P1 identity and S0-6P end to end on the default program
  Wsl-Runtime 'r4p1_replay' "$O/r4p1_replay" @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_replay")
  Wsl-Runtime 'r4p1_gap' "$O/r4p1_gap" @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_gap", '--fault', 'gap')
  Wsl-Runtime 'r4p1_repeat' "$O/r4p1_repeat" @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_repeat", '--fault', 'repeat')
  foreach ($v in 'received', 'diverted', 'refused') {
    Wsl-Runtime "e2e_$v" "$O/e2e_$v" @($Venv, 'setup/check_s06p_reconcile.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/e2e_$v", '--variant', $v)
  }

  # 7 plant C2 and C3-P1 (the appended words must stay zero: the C2 program is generated without the keys)
  node setup/compile_plant_plc.mjs "$O/plant_c2_build_acc/generated" plc/plant_c2 *> "$O/compile_plant_c2.log"
  "compile plant C2 exit $LASTEXITCODE"
  Wsl 'build_plant_c2' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_c2_build_acc", '--source-dir', 'plc/plant_c2')
  Wsl-Runtime 'c2p1_replay' "$O/c2p1_replay" @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1_replay")
  Wsl-Runtime 'c2p1d_deny' "$O/c2p1d_deny" @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1d_deny", '--deny-kg', '1.5')
  Wsl-Runtime 'c2p1d2_deny' "$O/c2p1d2_deny" @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1d2_deny", '--deny-kg', '2.5', '--expect-wait', 'B')
  Wsl-Runtime 'c3p1_replay' "$O/c3p1_replay" @($Opc, 'setup/check_plant_c3_restart_replay.py', $C2, '--build', "$O/plant_c2_build_acc", '--output', "$O/c3p1_replay",
    '--restart', '5000:stop', '--restart', '12000:kill', '--restart', '20000:inflight', '--restart', '30000:kill', '--restart', '40000:inflight', '--restart', '50000:stop')

  # 8 plant gate C (default program, build only)
  node setup/compile_plant_plc.mjs "$O/plant_gc_build_acc/generated" plc/plant_gc *> "$O/compile_plant_gc.log"
  "compile plant gate C exit $LASTEXITCODE"
  Wsl 'build_plant_gc' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_gc_build_acc", '--source-dir', 'plc/plant_gc')
} finally {
  Exit-RuntimeLock $lock
}
"== done $(Get-Date -Format o)"

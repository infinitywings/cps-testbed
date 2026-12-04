# S1 W3b acceptance (docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md, "Acceptance"), run on the committed
# implementation. Items: 1 unit tests; 2 the release-hold variant of the gate-C plant program (generated from the base
# gate-C manifest plus the v2 plan's native_line keys), compiled and built, and its open-loop PLC/twin parity (the
# declared hold trace and the recorded DC1 v1 rows); 3 regenerate every program from its recorded manifest (must equal
# the committed ones), compile + build the default dry program; 4 R4-P1 identity (replay, gap, repeat) and S0-6P end to
# end (received, diverted, refused); 5 plant C2 compile + build, C2-P1 replay (+ both denials) and C3-P1 restart
# re-drive; 6 plant gate-C compile + build; 7 the Tier B wet-only native run of the per-batch join.
# The variant build runs first: the runtime verifies the build receipt against the working-tree plc/plant_gc files, so
# the variant program must be in place while its parity runs. Before every runtime step the script waits until no
# OpenPLC runtime (plc_main) of another job is running: one runtime of each kind at a time. Every step writes its own
# log; a nonzero exit is recorded and the script continues so each verdict is preserved.
$ErrorActionPreference = 'Continue'
Set-Location (Resolve-Path "$PSScriptRoot/../../..")
$Root = (Get-Location).Path
$O = 'outputs/s1_w3b_20261204'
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
$Plan = 'configs/design/robot_packaging_native_line_hfix_s1_v2.json'
$VarMan = "$O/s1_w3b_variant_manifest.json"
New-Item -ItemType Directory -Force $O | Out-Null
function Wait-Runtime([string]$Step) {
  # Free = no plc_main and no other acceptance launcher (launch_*.ps1, which runs its runtime steps back to back) on
  # three consecutive checks 20 s apart.
  $free = 0
  for ($i = 0; $i -lt 540; $i++) {
    $busy = & wsl.exe -d $Distro -- sh -c "pgrep -f '[p]lc_main' || true" 2>$null
    $other = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*launch_*.ps1*' -and $_.CommandLine -notlike '*launch_w3b_*' }
    if ($busy -or $other) { $free = 0 } else { $free++ }
    if ($free -ge 3) { if ($i -gt 2) { "$Step waited $($i * 20) s for another plc_main or launcher" }; return }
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
"== S1 W3b acceptance $(Get-Date -Format o) at $(git rev-parse HEAD)"

# 1 unit tests
& $Py -m unittest tests.test_s1_w3b_join tests.test_s1_w3a_runner tests.test_s1_w1_parity tests.test_s06p_registers tests.test_s01n_v4 *> "$O/unit_tests.log"
"unit tests exit $LASTEXITCODE"
& $Py -m unittest discover -s tests -p 'test_materialflow_*.py' *> "$O/unit_tests_materialflow.log"
"materialflow unit tests exit $LASTEXITCODE"

# 2 release-hold variant of the gate-C program and its open-loop parity
& $Py setup/check_s1_w3b_release_hold.py --write-manifest $VarMan --base-manifest $GcMan --plan $Plan *> "$O/write_variant_manifest.log"
"variant manifest exit $LASTEXITCODE"
& $Py setup/gen_plant_gc_plc.py --manifest $VarMan *> "$O/gen_plant_gc_variant.log"
"gen plant gate C variant exit $LASTEXITCODE"
Copy-Item plc/plant_gc/plan_constants.json "$O/variant_plan_constants.json"
node setup/compile_plant_plc.mjs "$O/plant_gc_build_variant/generated" plc/plant_gc *> "$O/compile_plant_gc_variant.log"
"compile plant gate C variant exit $LASTEXITCODE"
Wsl 'build_plant_gc_variant' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_gc_build_variant", '--source-dir', 'plc/plant_gc')
foreach ($v in 'hold', 'recorded') {
  Wsl-Runtime "parity_$v" "$O/parity_$v" @($Opc, 'setup/check_s1_w3b_release_hold.py', '--build', "$O/plant_gc_build_variant", '--output', "$O/parity_$v", '--variant', $v)
}

# 3 regenerate every program from its recorded manifest; they must equal the committed ones
& $Py setup/gen_cell_plc.py --manifest $CellMan *> "$O/gen_cell.log"
& $Py setup/gen_dry_plc.py --manifest $R4Man *> "$O/gen_dry.log"
& $Py setup/gen_plant_plc.py --manifest $R4Man *> "$O/gen_plant.log"
& $Py setup/gen_plant_c2_plc.py --manifest $R4Man *> "$O/gen_plant_c2.log"
& $Py setup/gen_plant_gc_plc.py --manifest $GcMan *> "$O/gen_plant_gc.log"
git diff --exit-code --quiet -- plc
"regenerated programs equal the committed ones: $($LASTEXITCODE -eq 0)"
git diff --stat -- plc *> "$O/regenerated_diff_stat.log"
node setup/compile_dry_plc.mjs "$O/plc_build_acc/generated" *> "$O/compile_dry.log"
"compile dry exit $LASTEXITCODE"
Wsl 'build_dry' @($Build, 'setup/build_dry_plc.py', '--output', "$O/plc_build_acc")

# 4 R4-P1 identity and S0-6P end to end on the default program
Wsl-Runtime 'r4p1_replay' "$O/r4p1_replay" @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_replay")
Wsl-Runtime 'r4p1_gap' "$O/r4p1_gap" @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_gap", '--fault', 'gap')
Wsl-Runtime 'r4p1_repeat' "$O/r4p1_repeat" @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_repeat", '--fault', 'repeat')
foreach ($v in 'received', 'diverted', 'refused') {
  Wsl-Runtime "e2e_$v" "$O/e2e_$v" @($Venv, 'setup/check_s06p_reconcile.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/e2e_$v", '--variant', $v)
}

# 5 plant C2 and C3-P1 (the appended release-hold words must stay zero: the C2 program is generated without the key)
node setup/compile_plant_plc.mjs "$O/plant_c2_build_acc/generated" plc/plant_c2 *> "$O/compile_plant_c2.log"
"compile plant C2 exit $LASTEXITCODE"
Wsl 'build_plant_c2' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_c2_build_acc", '--source-dir', 'plc/plant_c2')
Wsl-Runtime 'c2p1_replay' "$O/c2p1_replay" @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1_replay")
Wsl-Runtime 'c2p1d_deny' "$O/c2p1d_deny" @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1d_deny", '--deny-kg', '1.5')
Wsl-Runtime 'c2p1d2_deny' "$O/c2p1d2_deny" @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1d2_deny", '--deny-kg', '2.5', '--expect-wait', 'B')
Wsl-Runtime 'c3p1_replay' "$O/c3p1_replay" @($Opc, 'setup/check_plant_c3_restart_replay.py', $C2, '--build', "$O/plant_c2_build_acc", '--output', "$O/c3p1_replay",
  '--restart', '5000:stop', '--restart', '12000:kill', '--restart', '20000:inflight', '--restart', '30000:kill', '--restart', '40000:inflight', '--restart', '50000:stop')

# 6 plant gate C (default program, build only)
node setup/compile_plant_plc.mjs "$O/plant_gc_build_acc/generated" plc/plant_gc *> "$O/compile_plant_gc.log"
"compile plant gate C exit $LASTEXITCODE"
Wsl 'build_plant_gc' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_gc_build_acc", '--source-dir', 'plc/plant_gc')

# 7 Tier B: wet-only native run of the per-batch join (no PLC runtime, no robot cell, no Isaac; <= 25 min wall)
Wsl 'wet_v1' @($Opc, 'setup/run_s1_w3b_wet.py', '--plan', $Plan, '--output', "$O/wet_v1")
"== done $(Get-Date -Format o)"

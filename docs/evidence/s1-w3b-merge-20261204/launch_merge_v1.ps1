# Merge check of W3b into the W4 line (c5971a9): only the plant programs changed (plc/dry_line and plc/robot_cell are
# byte-identical to W4's accepted 0c98a6c, so W4's dry identities, slot parity and S0-6P runs stand, and the wet-only
# run uses no PLC program). Items: 1 unit tests incl. W4 slots; 2 the release-hold variant of the combined gate-C
# program and its PLC/twin parity (hold, recorded); 3 every program regenerated from its manifest equals the committed
# one; 5 plant C2 build, C2-P1 replay (+ both denials), C3-P1 six-restart re-drive; 6 gate-C default build.
# Adapted from docs/evidence/s1-w3b-20261204/launch_w3b_v1.ps1 (same steps, same waits).
$ErrorActionPreference = 'Continue'
Set-Location (Resolve-Path "$PSScriptRoot/../../..")
$Root = (Get-Location).Path
$O = 'outputs/s1_w3b_merge_20261204'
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
    $other = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*launch_*.ps1*' -and $_.CommandLine -notlike '*launch_merge_v1*' }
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
# Pre-wait (Windows side only, never touching the distro): the M1e-a smoke launches after a 10 min whole-distro quiet
# window and then holds Isaac, the plant runtime and the wet worker; this check starts only after that smoke ends.
for ($i = 0; $i -lt 2160; $i++) {
  $m1e = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'm1ea_wait_launch|launch_m1ea_' -and $_.CommandLine -notmatch 'Get-CimInstance' }
  if (-not $m1e) { break }
  Start-Sleep -Seconds 60
}
"pre-wait for M1e-a ended after $i min"
"== S1 W3b merge check $(Get-Date -Format o) at $(git rev-parse HEAD)"

# 1 unit tests
& $Py -m unittest tests.test_s1_w3b_join tests.test_s1_w3a_runner tests.test_s1_w1_parity tests.test_s06p_registers tests.test_s01n_v4 tests.test_s1_w4_slots *> "$O/unit_tests.log"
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

"== done $(Get-Date -Format o)"

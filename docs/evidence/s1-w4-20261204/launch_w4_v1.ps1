# S1 W4 acceptance (docs/scenarios/S1_W4_PLC_IDENTITY_SLOTS_20261204_EN.md, section 7 and Revision 1), run on the committed
# implementation. Items: 1 unit tests; 2 parity build for W1's declared variant manifest and the seven W4 identity-slot
# variants (and W1's six parity variants as a regression); 3 regenerate every program from its recorded manifest (the R2
# cell program must equal the committed one; the dry and plant programs must equal the committed W4 programs), compile +
# build the default dry program; 4 R4-P1 identity (replay, gap, repeat) and S0-6P end to end (received, diverted, refused);
# 5 plant C2 compile + build, C2-P1 replay (+ both denials) and C3-P1 restart re-drive; 6 plant gate-C compile + build.
# The parity build runs first: the runtime verifies the build receipt against the working-tree plc/dry_line files, so the
# variant program must be in place while its variants run. Every step writes its own log; a nonzero exit is recorded and
# the script continues so each verdict is preserved.
$ErrorActionPreference = 'Continue'
Set-Location (Resolve-Path "$PSScriptRoot/../../..")
$Root = (Get-Location).Path
$O = 'outputs/s1_w4_20261204'
$Py = Join-Path (Split-Path (git rev-parse --path-format=absolute --git-common-dir)) '.venv/Scripts/python.exe'
$Mnt = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')
$Build = '/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/bin/python3'
$Venv = '/opt/cps-modelica/venv/bin/python'
$Opc = '/opt/cps-modelica/opcua-client-2.1.0/bin/python'
$R4 = 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1'
$C1 = 'outputs/plant_plc_c1_20261117/c1_v1/attempt_1'
$C2 = 'outputs/plant_plc_c2_20261117/c2_v1/attempt_2'
$R4Man = 'outputs\dry_plc_r4_20261116\trace_v1\attempt_1\manifest.json'
$CellMan = 'outputs\ros2_robot_cycle_20261109\r1c_v2\attempt_2\manifest.json'
$GcMan = 'outputs\plant_gc_20261118\dev_gc_smoke_v1\attempt_1\manifest.json'
$VarMan = "$O/s1_w1_variant_manifest.json"
$A = "$O/acc"
New-Item -ItemType Directory -Force $A | Out-Null
function Wsl([string]$Log, [string[]]$Cmd) {
  & wsl.exe -d CPS-OpenModelica-1.27.1 --cd $Mnt -- env "PYTHONPATH=$Mnt" @Cmd *> "$A/$Log.log"
  "$Log exit $LASTEXITCODE"
}
"== S1 W4 acceptance $(Get-Date -Format o) at $(git rev-parse HEAD)"
& $Py -m unittest tests.test_s1_w4_slots tests.test_s1_w1_parity tests.test_s06p_registers tests.test_s01n_v4 tests.test_s01n_v3 tests.test_s02n tests.test_materialflow_receiving tests.test_materialflow_transfers *> "$A/unit_tests.log"
"unit tests exit $LASTEXITCODE"
$mf = Get-ChildItem tests -Filter 'test_materialflow_*.py' | ForEach-Object { 'tests.' + $_.BaseName }
& $Py -m unittest @mf *> "$A/unit_tests_materialflow.log"
"materialflow unit tests exit $LASTEXITCODE"

# 2 parity build (W1's declared variant manifest), the seven W4 variants and W1's six as a regression
& $Py setup/check_s1_w1_parity.py $R4 --write-manifest $VarMan *> "$A/write_variant_manifest.log"
"variant manifest exit $LASTEXITCODE"
& $Py setup/gen_dry_plc.py --manifest $VarMan *> "$A/gen_dry_variant.log"
"gen dry variant exit $LASTEXITCODE"
Copy-Item plc/dry_line/plan_constants.json "$A/variant_plan_constants.json"
node setup/compile_dry_plc.mjs "$A/plc_build_variant/generated" *> "$A/compile_dry_variant.log"
"compile dry variant exit $LASTEXITCODE"
Wsl 'build_dry_variant' @($Build, 'setup/build_dry_plc.py', '--output', "$A/plc_build_variant")
foreach ($v in 'stream', 'unknown', 'exhaust', 'double_bind', 'zone_overflow', 'unbound_bit', 'exit_located') {
  Wsl "slots_$v" @($Venv, 'setup/check_s1_w4_slots.py', $R4, '--manifest', $VarMan, '--build', "$A/plc_build_variant",
    '--output', "$A/slots_$v", '--variant', $v)
}
foreach ($v in 'collect', 'pause', 'dock_full', 'dock_full_timeout', 'loose_lid', 'loose_lid_far') {
  Wsl "w1_parity_$v" @($Venv, 'setup/check_s1_w1_parity.py', $R4, '--manifest', $VarMan, '--build', "$A/plc_build_variant",
    '--output', "$A/w1_parity_$v", '--variant', $v)
}

# 3 regenerate every program from its recorded manifest; they must equal the committed ones
& $Py setup/gen_cell_plc.py --manifest $CellMan *> "$A/gen_cell.log"
& $Py setup/gen_dry_plc.py --manifest $R4Man *> "$A/gen_dry.log"
& $Py setup/gen_plant_plc.py --manifest $R4Man *> "$A/gen_plant.log"
& $Py setup/gen_plant_c2_plc.py --manifest $R4Man *> "$A/gen_plant_c2.log"
& $Py setup/gen_plant_gc_plc.py --manifest $GcMan *> "$A/gen_plant_gc.log"
git diff --ignore-cr-at-eol --exit-code --quiet -- plc
"regenerated programs equal the committed ones: $($LASTEXITCODE -eq 0)"
node setup/compile_dry_plc.mjs "$A/plc_build_acc/generated" *> "$A/compile_dry.log"
"compile dry exit $LASTEXITCODE"
Wsl 'build_dry' @($Build, 'setup/build_dry_plc.py', '--output', "$A/plc_build_acc")

# 4 R4-P1 identity and S0-6P end to end on the default program
Wsl 'r4p1_replay' @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$A/plc_build_acc", '--output', "$A/r4p1_replay")
Wsl 'r4p1_gap' @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$A/plc_build_acc", '--output', "$A/r4p1_gap", '--fault', 'gap')
Wsl 'r4p1_repeat' @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$A/plc_build_acc", '--output', "$A/r4p1_repeat", '--fault', 'repeat')
foreach ($v in 'received', 'diverted', 'refused') {
  Wsl "e2e_$v" @($Venv, 'setup/check_s06p_reconcile.py', $R4, '--build', "$A/plc_build_acc", '--output', "$A/e2e_$v", '--variant', $v)
}

# 5 plant C2 and C3-P1
node setup/compile_plant_plc.mjs "$A/plant_c2_build_acc/generated" plc/plant_c2 *> "$A/compile_plant_c2.log"
"compile plant C2 exit $LASTEXITCODE"
Wsl 'build_plant_c2' @($Build, 'setup/build_plant_plc.py', '--output', "$A/plant_c2_build_acc", '--source-dir', 'plc/plant_c2')
Wsl 'c2p1_replay' @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$A/plant_c2_build_acc", '--output', "$A/c2p1_replay")
Wsl 'c2p1d_deny' @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$A/plant_c2_build_acc", '--output', "$A/c2p1d_deny", '--deny-kg', '1.5')
Wsl 'c2p1d2_deny' @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$A/plant_c2_build_acc", '--output', "$A/c2p1d2_deny", '--deny-kg', '2.5', '--expect-wait', 'B')
Wsl 'c3p1_replay' @($Opc, 'setup/check_plant_c3_restart_replay.py', $C2, '--build', "$A/plant_c2_build_acc", '--output', "$A/c3p1_replay",
  '--restart', '5000:stop', '--restart', '12000:kill', '--restart', '20000:inflight', '--restart', '30000:kill', '--restart', '40000:inflight', '--restart', '50000:stop')

# 6 plant gate C (build only)
node setup/compile_plant_plc.mjs "$A/plant_gc_build_acc/generated" plc/plant_gc *> "$A/compile_plant_gc.log"
"compile plant gate C exit $LASTEXITCODE"
Wsl 'build_plant_gc' @($Build, 'setup/build_plant_plc.py', '--output', "$A/plant_gc_build_acc", '--source-dir', 'plc/plant_gc')
"== done $(Get-Date -Format o)"

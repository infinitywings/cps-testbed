# S0-6P acceptance (docs/scenarios/S0_6_PLC_RECONCILIATION_20261203_EN.md), run on the frozen commit.
# Items: 1 Python unit tests, 2 register spec tests, 3 regenerate + compile + build, 4 R4-P1 identity (replay, gap,
# repeat), 5 plant C2-P1 replay (+ both denials) and C3-P1 restart re-drive, 6 end to end (received, diverted, refused).
# Every step writes its own log; a nonzero exit is recorded and the script continues so each verdict is preserved.
$ErrorActionPreference = 'Continue'
Set-Location (Resolve-Path "$PSScriptRoot/../../..")
$Root = (Get-Location).Path
$O = 'outputs/s06p_20261203'
$Py = '../CPS/.venv/Scripts/python.exe'
$Mnt = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')
$Build = '/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/bin/python3'
$Venv = '/opt/cps-modelica/venv/bin/python'
$Opc = '/opt/cps-modelica/opcua-client-2.1.0/bin/python'
$R4 = 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1'
$C1 = 'outputs/plant_plc_c1_20261117/c1_v1/attempt_1'
$C2 = 'outputs/plant_plc_c2_20261117/c2_v1/attempt_2'
function Wsl([string]$Log, [string[]]$Cmd) {
  & wsl.exe -d CPS-OpenModelica-1.27.1 --cd $Mnt -- env "PYTHONPATH=$Mnt" @Cmd *> "$O/$Log.log"
  "$Log exit $LASTEXITCODE"
}
"== S0-6P acceptance $(Get-Date -Format o) at $(git rev-parse HEAD)"
& $Py -m unittest tests.test_materialflow_receiving tests.test_materialflow_transfers tests.test_s06p_registers *> "$O/unit_tests.log"
"unit tests exit $LASTEXITCODE"
$Man = 'outputs\dry_plc_r4_20261116\trace_v1\attempt_1\manifest.json'
& $Py setup/gen_dry_plc.py --manifest $Man *> "$O/gen_dry.log"
& $Py setup/gen_plant_c2_plc.py --manifest $Man *> "$O/gen_plant_c2.log"
git diff --exit-code --quiet -- plc
"regenerated programs equal the frozen ones: $($LASTEXITCODE -eq 0)"
node setup/compile_dry_plc.mjs "$O/plc_build_acc/generated" *> "$O/compile_dry.log"
"compile dry exit $LASTEXITCODE"
Wsl 'build_dry' @($Build, 'setup/build_dry_plc.py', '--output', "$O/plc_build_acc")
Wsl 'r4p1_replay' @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_replay")
Wsl 'r4p1_gap' @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_gap", '--fault', 'gap')
Wsl 'r4p1_repeat' @($Venv, 'setup/check_dry_plc_replay.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/r4p1_repeat", '--fault', 'repeat')
foreach ($v in 'received', 'diverted', 'refused') {
  Wsl "e2e_$v" @($Venv, 'setup/check_s06p_reconcile.py', $R4, '--build', "$O/plc_build_acc", '--output', "$O/e2e_$v", '--variant', $v)
}
node setup/compile_plant_plc.mjs "$O/plant_c2_build_acc/generated" plc/plant_c2 *> "$O/compile_plant_c2.log"
"compile plant C2 exit $LASTEXITCODE"
Wsl 'build_plant_c2' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_c2_build_acc", '--source-dir', 'plc/plant_c2')
Wsl 'c2p1_replay' @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1_replay")
Wsl 'c2p1d_deny' @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1d_deny", '--deny-kg', '1.5')
Wsl 'c2p1d2_deny' @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1d2_deny", '--deny-kg', '2.5', '--expect-wait', 'B')
Wsl 'c3p1_replay' @($Opc, 'setup/check_plant_c3_restart_replay.py', $C2, '--build', "$O/plant_c2_build_acc", '--output', "$O/c3p1_replay",
  '--restart', '5000:stop', '--restart', '12000:kill', '--restart', '20000:inflight', '--restart', '30000:kill', '--restart', '40000:inflight', '--restart', '50000:stop')
"== done $(Get-Date -Format o)"

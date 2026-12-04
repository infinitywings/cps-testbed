# S1 W4 Revision 2 (docs/scenarios/S1_W4_PLC_IDENTITY_SLOTS_20261204_EN.md): rerun W1's collect and pause parity variants
# with the corrected checker on the variant build of launch_w4_v1.ps1 (outputs/s1_w4_20261204/acc/plc_build_variant). The
# variant program is regenerated first because the runtime verifies the build receipt against the working-tree
# plc/dry_line files; the default program is regenerated afterwards and must equal the committed one.
$ErrorActionPreference = 'Continue'
Set-Location (Resolve-Path "$PSScriptRoot/../../..")
$Root = (Get-Location).Path
$O = 'outputs/s1_w4_20261204'
$A = "$O/acc"
$Py = Join-Path (Split-Path (git rev-parse --path-format=absolute --git-common-dir)) '.venv/Scripts/python.exe'
$Mnt = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')
$Venv = '/opt/cps-modelica/venv/bin/python'
$R4 = 'outputs/dry_plc_r4_20261116/trace_v1/attempt_1'
$R4Man = 'outputs\dry_plc_r4_20261116\trace_v1\attempt_1\manifest.json'
$VarMan = "$O/s1_w1_variant_manifest.json"
function Wsl([string]$Log, [string[]]$Cmd) {
  & wsl.exe -d CPS-OpenModelica-1.27.1 --cd $Mnt -- env "PYTHONPATH=$Mnt" @Cmd *> "$A/$Log.log"
  "$Log exit $LASTEXITCODE"
}
"== S1 W4 Revision 2 rerun $(Get-Date -Format o) at $(git rev-parse HEAD)"
& $Py setup/gen_dry_plc.py --manifest $VarMan *> "$A/gen_dry_variant_r2.log"
"gen dry variant exit $LASTEXITCODE"
foreach ($v in 'collect', 'pause') {
  Wsl "w1_parity_${v}_r2" @($Venv, 'setup/check_s1_w1_parity.py', $R4, '--manifest', $VarMan, '--build', "$A/plc_build_variant",
    '--output', "$A/w1_parity_${v}_r2", '--variant', $v)
}
& $Py setup/gen_dry_plc.py --manifest $R4Man *> "$A/gen_dry_r2.log"
git diff --ignore-cr-at-eol --exit-code --quiet -- plc
"regenerated default program equals the committed one: $($LASTEXITCODE -eq 0)"
"== done $(Get-Date -Format o)"

# F1-RH v1 (docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md): the release-hold F1 run that admits release-hold plans
# (S1 v2). Run from the main checkout, after the F1-RH commits are merged, with nothing uncommitted in the pinned sources.
# Steps, in order, each logging its exit code and continuing on failure (a failure is kept, never retried here):
#   tests      tests/test_s1_f1_release_hold.py (Windows .venv)
#   run        setup/run_native_recipe.py --release-hold with the declared paced filling, DC1 v1's configuration on the
#              F1-qualified build of S1 v2 (outputs/rq_hfix_20261130/dual_build_v1), in WSL CPS-OpenModelica-1.27.1
#   reference  the replay reference of its consumed transactions (setup/make_replay_reference.py, then
#              setup/build_native_io_bounded.py --profile replay-reference), exactly as for RQ-HFIX DC1 v1
#   f1         the frozen F1 reader setup/audit_native_line_filling.py
#   gate       the release-hold reader setup/audit_f1_release_hold.py; writes $O/f1rh_gate_v1/gate.json, the
#              --native-line-gate of S1 v2 once release_hold_gate_passed is true
# The whole launcher holds the machine-wide runtime lock (setup/runtime_lock.ps1): the native wet owner uses the fixed
# OPC UA endpoint. It never stops another job's process; while another holder runs, it waits Windows side only.
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root
. (Join-Path $PSScriptRoot 'runtime_lock.ps1')
$O = 'outputs/s1_f1rh_20261204'
$Mnt = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')
$Distro = 'CPS-OpenModelica-1.27.1'
$VPY = '/opt/cps-modelica/venv/bin/python'
$CPY = '/opt/cps-modelica/opcua-client-2.1.0/bin/python'
$Plan = 'configs/design/robot_packaging_native_line_hfix_s1_v2.json'
$Case = "$O/f1rh_v1"
$Pkg = 'CPSReplayS1F1RHv1'
New-Item -ItemType Directory -Force $O | Out-Null
function Wsl([string]$Log, [string[]]$Cmd) {
  & wsl.exe -d $Distro --cd $Mnt -- env "PYTHONPATH=$Mnt" @Cmd *> "$O/$Log.log"
  "$Log exit $LASTEXITCODE"
}
$lock = Enter-RuntimeLock 'f1rh_v1'
try {
  "== F1-RH v1 $(Get-Date -Format o) at $(git rev-parse HEAD)"
  git status --porcelain -- sim setup configs *> "$O/git_status_at_start.log"
  & .venv/Scripts/python.exe -m unittest tests.test_s1_f1_release_hold *> "$O/unit_tests.log"
  "tests exit $LASTEXITCODE"
  Wsl 'f1rh_v1_run' @($CPY, 'setup/run_native_recipe.py', '--cip', '--filling', '--purge', '--steady-local', 'SLT-HFIX',
    '--build', 'outputs/rq_hfix_20261130/dual_build_v1', '--input-bridge', 'outputs/wet_native_line_20261029/input_bridge_build_v4',
    '--line', 'R1,CIP,R2@2', '--line', 'R2,CIP,R1@60', '--horizon', '7150', '--tail', '30', '--wall-seconds', '7200',
    '--release-hold', '--pace-period-s', '450', '--pace-hold-dwell-s', '30', '--output', $Case)
  if (Test-Path "$Case/result.json") {
    $r = Get-Content "$Case/result.json" -Raw | ConvertFrom-Json
    $t = if ($r.physical_endpoints) { $r.physical_endpoints.time_s } else { $r.last_observed_time_s }
    $End = [int][math]::Ceiling([double]$t)
    "native end $End s"
    Wsl 'f1rh_v1_replay' @($VPY, 'setup/make_replay_reference.py', '--case', $Case, '--package', $Pkg,
      '--plant', 'CPSWetHFix.DualFillingLineInputSLT', '--output', "${Case}_replay/$Pkg.mo")
    Wsl 'f1rh_v1_reference' @($VPY, 'setup/build_native_io_bounded.py', '--profile', 'replay-reference', '--replay-filling',
      '--replay-lines', '2', '--seconds', "$End", '--replay-source', "${Case}_replay/$Pkg.mo", '--replay-model', "$Pkg.Reference",
      '--tolerance', '1e-9', '--wall-seconds', '7200', '--output', "${Case}_reference")
    Wsl 'f1rh_audit_v1' @($VPY, 'setup/audit_native_line_filling.py', '--case', $Case, '--reference', "${Case}_reference",
      '--output', "$O/f1rh_audit_v1")
    Wsl 'f1rh_gate_v1' @($VPY, 'setup/audit_f1_release_hold.py', '--case', $Case, '--readback', "$O/f1rh_audit_v1/readback.json",
      '--plan', $Plan, '--output', "$O/f1rh_gate_v1")
  } else { "no result.json; reference and readers not run" }
  "== done $(Get-Date -Format o)"
} finally { Exit-RuntimeLock $lock }

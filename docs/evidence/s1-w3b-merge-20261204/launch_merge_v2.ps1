# Merge check v2: the three steps launch_merge_v1 never reached (c2p1d2_deny, c3p1_replay, gate-C build). v1 was stopped
# at c2p1d_deny: its per-step wait treated any other launch_*.ps1 as busy, and launch_w5_v1 waited for v1, a wait cycle.
# v2 holds the shared runtime lock (setup/runtime_lock.ps1) for its whole run and waits per step only for a plc_main.
# It reuses v1's C2 build (outputs/s1_w3b_merge_20261204/plant_c2_build_acc; plc/plant_c2 unchanged since).
$ErrorActionPreference = 'Continue'
Set-Location (Resolve-Path "$PSScriptRoot/../../..")
. ./setup/runtime_lock.ps1
$Root = (Get-Location).Path
$O = 'outputs/s1_w3b_merge_20261204'
$Mnt = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')
$Distro = 'CPS-OpenModelica-1.27.1'
$Build = '/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/bin/python3'
$Opc = '/opt/cps-modelica/opcua-client-2.1.0/bin/python'
$C1 = 'outputs/plant_plc_c1_20261117/c1_v1/attempt_1'
$C2 = 'outputs/plant_plc_c2_20261117/c2_v1/attempt_2'
function Wait-PlcMain([string]$Step) {
  for ($i = 0; $i -lt 540; $i++) {
    $busy = & wsl.exe -d $Distro -- sh -c "pgrep -f '[p]lc_main' || true" 2>$null
    if (-not $busy) { return }
    if ($i -eq 0) { "$Step waits for a running plc_main" }
    Start-Sleep -Seconds 20
  }
}
function Wsl([string]$Log, [string[]]$Cmd) {
  & wsl.exe -d $Distro --cd $Mnt -- env "PYTHONPATH=$Mnt" @Cmd *> "$O/$Log.log"
  "$Log exit $LASTEXITCODE"
}
$lock = Enter-RuntimeLock 'w3b_merge_v2'
try {
  "== S1 W3b merge check v2 $(Get-Date -Format o) at $(git rev-parse HEAD)"
  Wait-PlcMain 'c2p1d2_deny'
  Wsl 'c2p1d2_deny' @($Opc, 'setup/check_plant_c2_replay.py', $C1, '--build', "$O/plant_c2_build_acc", '--output', "$O/c2p1d2_deny", '--deny-kg', '2.5', '--expect-wait', 'B')
  Wait-PlcMain 'c3p1_replay'
  Wsl 'c3p1_replay' @($Opc, 'setup/check_plant_c3_restart_replay.py', $C2, '--build', "$O/plant_c2_build_acc", '--output', "$O/c3p1_replay",
    '--restart', '5000:stop', '--restart', '12000:kill', '--restart', '20000:inflight', '--restart', '30000:kill', '--restart', '40000:inflight', '--restart', '50000:stop')
  node setup/compile_plant_plc.mjs "$O/plant_gc_build_acc/generated" plc/plant_gc *> "$O/compile_plant_gc.log"
  "compile plant gate C exit $LASTEXITCODE"
  Wsl 'build_plant_gc' @($Build, 'setup/build_plant_plc.py', '--output', "$O/plant_gc_build_acc", '--source-dir', 'plc/plant_gc')
  "== done $(Get-Date -Format o)"
} finally { Exit-RuntimeLock $lock }

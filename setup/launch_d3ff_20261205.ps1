# Goal 2 M1e-a D3, revision 14 (docs/scenarios/S1_M1EA_D3_FEEDFORWARD_20261205_EN.md): diagnostic smoke of the ROS 2 arm
# velocity feedforward. Development only (unadmitted, Tier B). The S0-2N smoke setup moved to the ROS 2 path
# (setup/run_ros2_robot_cycle.py --ros2-stack isaac), one nominal order (A000, GOOD route), the M1e-a grip-load
# instruments. Steps:
#   probe  the driver with a stub isaacsim package (exits at import): every admission check and the manifest, no Isaac
#   run    one series under the machine-wide runtime lock (setup/runtime_lock.ps1); -Feedforward adds the revision-14 flag
#   audit  setup/audit_filled_grip.py on the final attempt
# Series: ff_on_v1 (with -Feedforward) and ff_off_v1 (the matched control). -MaxSimS shortens the control's horizon
# only as declared in the doc.
param([Parameter(Mandatory)][ValidateSet('probe','run','audit')][string]$Step,[Parameter(Mandatory)][string]$Series,
  [switch]$Feedforward,[double]$MaxSimS=600)
$Root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root
$env:PYTHONPATH=$Root
$O='outputs/d3ff_20261205'
$Py='C:\cps-envs\robot-platform\.pixi\envs\default\python.exe'
$Common=@('--case','nominal','--plan','configs/design/robot_packaging_commissioning_v3.json',
  '--inspection-profile','configs/design/q502_retention_v9.json','--unload-profile','configs/design/robot_unloading_v3.json',
  '--order-count','1','--cell-control','python','--robot-jobs','adapter',
  '--grip-hold-lock','configs/design/grip_hold_lock_v2.json','--grip-load-instruments','configs/design/grip_load_instruments_v1.json',
  '--surface-rest-off','--scrap-tray-exchange','--development-unadmitted',
  '--maximum-sim-s',"$MaxSimS",'--maximum-wall-s','9000','--record-period-s','0')
if ($Feedforward) { $Common += '--ros2-arm-velocity-feedforward' }
function Final($S){ $A=(Get-Content "$S/series.json" -Raw | ConvertFrom-Json).final_attempt; if(-not $A){throw "no final attempt in $S"}; $A }
New-Item -ItemType Directory -Force $O | Out-Null
switch ($Step) {
  'probe' {
    $Stub=$env:D3FF_ISAACSIM_STUB; if(-not $Stub){throw 'set D3FF_ISAACSIM_STUB to a folder holding isaacsim/__init__.py that exits'}
    $env:PYTHONPATH="$Stub;$Root"
    & $Py sim/materialflow/native_robot_cycle.py --output "$O/probe_$Series" --robot-control ros2_control @Common *> "$O/probe_$Series.log"
    "probe exit $LASTEXITCODE (97 = stub reached, manifest written)"
  }
  'run' {
    . (Join-Path $PSScriptRoot 'runtime_lock.ps1')
    $lock = Enter-RuntimeLock "d3ff_$Series"
    try {
      & $Py setup/run_ros2_robot_cycle.py --series "$O/$Series" --ros2-stack isaac --max-attempts 2 --wall-timeout-s 9600 -- @Common *> "$O/$Series.log"
      "run exit $LASTEXITCODE"
    } finally { Exit-RuntimeLock $lock }
  }
  'audit' {
    $S="$O/$Series"; $A=Final $S; $C="$S/attempt_$A"; $R="$O/${Series}_readers"
    New-Item -ItemType Directory -Force $R | Out-Null
    & $Py setup/audit_filled_grip.py $C --output "$R/filled_grip_readback.json" *> "$R/filled_grip_readback.log"
    "audit exit $LASTEXITCODE"
  }
}

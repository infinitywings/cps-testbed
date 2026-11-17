# Gate C3 (phase C3, docs/PLAN_NEXT_STEPS_20261109_EN.md): restart and epochs, physics owners included.
# Run one step at a time, in order:
#   p1               C3-P1: causal replay of c2_v1 through the C2 plant build with stop / kill / in-flight restarts (journal recovery)
#   w1               C3-W1: wet owner checkpoint/restore at ticks 6400, 12000, 24000 (900 ticks each)
#   w1_audit         C3-W1 reader on the three probes
#   smoke            development only (unadmitted): segment 1 (checkpoint frame 1200, crash 1440) and segment 2 (resume)
#   preflight        ros2-mode unloaded robot-path / idle-fixture sweep on the final sources (admission gates only)
#   preflight_audit  frozen robot-path and idle readers + the ROS2 trace reader
#   seg1             C3-P2 segment 1: the C2-P2 arguments (C2 plant build, journaled), checkpoint at frame 14400, declared crash at 15600
#   seg2             C3-P2 segment 2: the same arguments, every participant restored from segment 1
#                    (c3_v1_seg2 failed on an OPC UA channel timeout; after the worker revision the series is c3_v2_seg2)
#   gate_audit       the C2-P2 reader set on segment 2 + the C3 restart reader
param([Parameter(Mandatory)][ValidateSet('p1','w1','w1_audit','smoke','preflight','preflight_audit','seg1','seg2','gate_audit')][string]$Step)
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$O='outputs/plant_c3_20261117'
$B='outputs/plant_plc_c2_20261117/plc_build_v1'  # C3 revision: the C2 build unchanged; the PLC recovers by journal re-drive
$C2='outputs/plant_plc_c2_20261117/c2_v1/attempt_2'
$R1='outputs/ros2_robot_cycle_20261109'
$Py='.venv/Scripts/python.exe'
$Reader='C:\cps-envs\gdn\Scripts\python.exe'
$WslPy=@('-d','CPS-OpenModelica-1.27.1','--cd','/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS','--','env','PYTHONPATH=/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS','/opt/cps-modelica/opcua-client-2.1.0/bin/python')
$Common=@('--case','weak_closure','--plan','configs/design/robot_packaging_native_line_v3.json',
  '--inspection-profile','configs/design/q502_retention_v8.json','--native-line-gate',"$R1/f1_audit_v6/readback.json",
  '--order-count','2','--cell-control','plc_plant','--cell-plc-build',$B,'--dose-coupling','--robot-jobs','plc_bridge')
$Gates=@('--fixture-gate',"$O/path_preflight_r10_idle_audit/readback.json",'--robot-path-gate',"$O/path_preflight_r10_path_audit/readback.json")
function Final($Series){ $A=(Get-Content "$Series/series.json" -Raw | ConvertFrom-Json).final_attempt; if(-not $A){throw "no final attempt in $Series"}; $A }
switch ($Step) {
  'p1' {
    & wsl.exe @WslPy setup/check_plant_c3_restart_replay.py $C2 --build $B --output "$O/c3p1_replay" `
      --restart 5000:stop --restart 12000:kill --restart 20000:inflight --restart 30000:kill --restart 40000:inflight --restart 50000:stop *> "$O/c3p1_replay.log"
  }
  'w1' {
    foreach ($K in 6400,12000,24000) {
      & wsl.exe @WslPy setup/probe_native_checkpoint.py "$C2/native_line" --output "$O/c3w1_k$K" --checkpoint-tick $K --horizon 900 *> "$O/c3w1_k$K.log"
    }
  }
  'w1_audit' {
    foreach ($K in 6400,12000,24000) {
      & $Py setup/audit_c3_wet_restore.py "$O/c3w1_k$K" --output "$O/c3w1_k${K}_readback.json" *> "$O/c3w1_k${K}_readback.log"
    }
  }
  'smoke' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/dev_c3_smoke_seg1 --max-attempts 1 --wall-timeout-s 3600 -- @Common `
      --development-unadmitted --maximum-sim-s 60 --maximum-wall-s 3000 `
      --c3-checkpoint-frame 1200 --c3-crash-frame 1440 *> "$O/dev_c3_smoke_seg1.log"
    $A=Final "$O/dev_c3_smoke_seg1"
    & $Py setup/run_ros2_robot_cycle.py --series $O/dev_c3_smoke_seg2 --max-attempts 1 --wall-timeout-s 3600 -- @Common `
      --development-unadmitted --maximum-sim-s 60 --maximum-wall-s 3000 `
      --c3-resume "$O/dev_c3_smoke_seg1/attempt_$A" *> "$O/dev_c3_smoke_seg2.log"
  }
  'preflight' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/path_preflight_r10 --wall-timeout-s 5400 -- `
      --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v8.json `
      --record-period-s 0.5 --record-before-s 3.0 *> "$O/path_preflight_r10.log"
  }
  'preflight_audit' {
    $A=Final "$O/path_preflight_r10"; $C="$O/path_preflight_r10/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_robot_path $C --cycle --output "$O/path_preflight_r10_path_audit" *> "$O/path_preflight_r10_path_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_idle $C --from-path --output "$O/path_preflight_r10_idle_audit" *> "$O/path_preflight_r10_idle_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/path_preflight_r10/attempt_${A}_motion_client_trace.jsonl" --output "$O/path_preflight_r10_ros2_readback.json" *> "$O/path_preflight_r10_ros2_readback.log"
  }
  'seg1' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/c3_v1_seg1 --wall-timeout-s 9000 -- @Common @Gates `
      --maximum-sim-s 900 --maximum-wall-s 7800 --record-period-s 0.2 `
      --c3-checkpoint-frame 14400 --c3-crash-frame 15600 *> "$O/c3_v1_seg1.log"
  }
  'seg2' {
    $A=Final "$O/c3_v1_seg1"
    & $Py setup/run_ros2_robot_cycle.py --series $O/c3_v2_seg2 --wall-timeout-s 9000 -- @Common @Gates `
      --maximum-sim-s 900 --maximum-wall-s 7800 --record-period-s 0.2 `
      --c3-resume "$O/c3_v1_seg1/attempt_$A" *> "$O/c3_v2_seg2.log"
  }
  'gate_audit' {
    $A1=Final "$O/c3_v1_seg1"; $A=Final "$O/c3_v2_seg2"; $C="$O/c3_v2_seg2/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_robot_cycle $C --output "$O/c3_v2_cycle_audit" *> "$O/c3_v2_cycle_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_native_recording $C --output "$O/c3_v2_recording_audit" *> "$O/c3_v2_recording_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/c3_v2_seg2/attempt_${A}_motion_client_trace.jsonl" --output "$O/c3_v2_ros2_readback.json" *> "$O/c3_v2_ros2_readback.log"
    & $Reader setup/audit_dry_plc_trace.py $C --output "$O/c3_v2_dry_plc_readback.json" *> "$O/c3_v2_dry_plc_readback.log"
    & 'C:\cps-envs\robot-platform\.pixi\envs\default\python.exe' setup/audit_robot_job_trace.py $C --client-trace "$O/c3_v2_seg2/attempt_${A}_motion_client_trace.jsonl" --output "$O/c3_v2_job_readback.json" *> "$O/c3_v2_job_readback.log"
    & $Reader setup/audit_plant_wet_trace.py $C --output "$O/c3_v2_wet_readback.json" *> "$O/c3_v2_wet_readback.log"
    & $Reader setup/audit_dose_coupling.py $C --output "$O/c3_v2_dose_readback.json" *> "$O/c3_v2_dose_readback.log"
    & $Reader setup/audit_c3_restart.py "$O/c3_v1_seg1/attempt_$A1" $C --output "$O/c3_v2_restart_readback.json" *> "$O/c3_v2_restart_readback.log"
  }
}
"step $Step exit $LASTEXITCODE"

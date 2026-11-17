# Gate C2 (phase C2, docs/PLAN_NEXT_STEPS_20261109_EN.md): the dry fillers request, the plant PLC grants and meters.
# Run one step at a time, in order:
#   p1               C2-P1 causal replay of c1_v1, then C2-P1d (1.5 kg, both lanes wait) and C2-P1d2 (2.5 kg, B waits)
#   smoke            development only (unadmitted, 40 s after the join): the dose-coupled path end to end
#   preflight        ros2-mode unloaded robot-path / idle-fixture sweep on the final sources (admission gates only)
#   preflight_audit  frozen robot-path and idle readers + the ROS2 trace reader
#   gate             C2-P2: the C1-P2 arguments plus --dose-coupling on the C2 build
#   gate_audit       the R4-P2 reader set + the plant wet reader + the dose reader
param([Parameter(Mandatory)][ValidateSet('p1','smoke','preflight','preflight_audit','gate','gate_audit')][string]$Step)
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$O='outputs/plant_plc_c2_20261117'
$B="$O/plc_build_v1"
$C1='outputs/plant_plc_c1_20261117/c1_v1/attempt_1'
$R1='outputs/ros2_robot_cycle_20261109'
$Py='.venv/Scripts/python.exe'
$Reader='C:\cps-envs\gdn\Scripts\python.exe'
$Wsl=@('-d','CPS-OpenModelica-1.27.1','--cd','/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS','--','env','PYTHONPATH=/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS','/opt/cps-modelica/opcua-client-2.1.0/bin/python','setup/check_plant_c2_replay.py',$C1,'--build',$B)
function Final($Series){ $A=(Get-Content "$Series/series.json" -Raw | ConvertFrom-Json).final_attempt; if(-not $A){throw "no final attempt in $Series"}; $A }
switch ($Step) {
  'p1' {
    & wsl.exe @Wsl --output "$O/c2p1_replay" *> "$O/c2p1_replay.log"
    & wsl.exe @Wsl --output "$O/c2p1d_deny" --deny-kg 1.5 *> "$O/c2p1d_deny.log"
    & wsl.exe @Wsl --output "$O/c2p1d2_deny" --deny-kg 2.5 --expect-wait B *> "$O/c2p1d2_deny.log"
  }
  'smoke' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/dev_closed_smoke_v1 --wall-timeout-s 3600 -- `
      --case weak_closure --plan configs/design/robot_packaging_native_line_v3.json `
      --inspection-profile configs/design/q502_retention_v8.json `
      --native-line-gate $R1/f1_audit_v6/readback.json --development-unadmitted `
      --order-count 2 --maximum-sim-s 120 --maximum-wall-s 3000 `
      --cell-control plc_plant --cell-plc-build $B --dose-coupling --robot-jobs plc_bridge *> "$O/dev_closed_smoke_v1.log"
  }
  'preflight' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/path_preflight_r9 --wall-timeout-s 5400 -- `
      --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v8.json `
      --record-period-s 0.5 --record-before-s 3.0 *> "$O/path_preflight_r9.log"
  }
  'preflight_audit' {
    $A=Final "$O/path_preflight_r9"; $C="$O/path_preflight_r9/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_robot_path $C --cycle --output "$O/path_preflight_r9_path_audit" *> "$O/path_preflight_r9_path_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_idle $C --from-path --output "$O/path_preflight_r9_idle_audit" *> "$O/path_preflight_r9_idle_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/path_preflight_r9/attempt_${A}_motion_client_trace.jsonl" --output "$O/path_preflight_r9_ros2_readback.json" *> "$O/path_preflight_r9_ros2_readback.log"
  }
  'gate' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/c2_v1 --wall-timeout-s 9000 -- `
      --case weak_closure --plan configs/design/robot_packaging_native_line_v3.json `
      --inspection-profile configs/design/q502_retention_v8.json `
      --native-line-gate $R1/f1_audit_v6/readback.json `
      --fixture-gate "$O/path_preflight_r9_idle_audit/readback.json" --robot-path-gate "$O/path_preflight_r9_path_audit/readback.json" `
      --order-count 2 --maximum-sim-s 900 --maximum-wall-s 7800 --record-period-s 0.2 `
      --cell-control plc_plant --cell-plc-build $B --dose-coupling --robot-jobs plc_bridge *> "$O/c2_v1.log"
  }
  'gate_audit' {
    $A=Final "$O/c2_v1"; $C="$O/c2_v1/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_robot_cycle $C --output "$O/c2_v1_cycle_audit" *> "$O/c2_v1_cycle_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_native_recording $C --output "$O/c2_v1_recording_audit" *> "$O/c2_v1_recording_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/c2_v1/attempt_${A}_motion_client_trace.jsonl" --output "$O/c2_v1_ros2_readback.json" *> "$O/c2_v1_ros2_readback.log"
    & $Reader setup/audit_dry_plc_trace.py $C --output "$O/c2_v1_dry_plc_readback.json" *> "$O/c2_v1_dry_plc_readback.log"
    & 'C:\cps-envs\robot-platform\.pixi\envs\default\python.exe' setup/audit_robot_job_trace.py $C --client-trace "$O/c2_v1/attempt_${A}_motion_client_trace.jsonl" --output "$O/c2_v1_job_readback.json" *> "$O/c2_v1_job_readback.log"
    & $Reader setup/audit_plant_wet_trace.py $C --output "$O/c2_v1_wet_readback.json" *> "$O/c2_v1_wet_readback.log"
    & $Reader setup/audit_dose_coupling.py $C --output "$O/c2_v1_dose_readback.json" *> "$O/c2_v1_dose_readback.log"
  }
}
"step $Step exit $LASTEXITCODE"

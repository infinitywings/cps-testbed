# Gate C1-P2 (phase C1, docs/PLAN_NEXT_STEPS_20261109_EN.md): the F2-R cycle with the plant PLC (dry line as R4c, wet line
# on the plant program's second Modbus channel, external dosing) and the UR10 on the R1 ROS2 path, under the R1/R4 retry
# policy (setup/run_ros2_robot_cycle.py). Run one step at a time, in order:
#   smoke            development only (unadmitted, 40 s after the join): the plant-PLC path end to end
#   preflight        ros2-mode unloaded robot-path / idle-fixture sweep on the final sources (admission gates only)
#   preflight_audit  frozen robot-path and idle readers (unchanged) + the ROS2 trace reader
#   gate             the preregistered gate run (weak_closure, two orders, SLM-2b native line, Q502 v8, plant PLC, robot job server)
#   gate_audit       the R4-P2 reader set (cycle v2, recording, ROS2, dry-line PLC, R3 job) + the plant wet-trace reader
param([Parameter(Mandatory)][ValidateSet('smoke','preflight','preflight_audit','gate','gate_audit')][string]$Step)
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$O='outputs/plant_plc_c1_20261117'
$B="$O/plc_build_v1"
$R1='outputs/ros2_robot_cycle_20261109'
$Py='.venv/Scripts/python.exe'
$Reader='C:\cps-envs\gdn\Scripts\python.exe'
function Final($Series){ $A=(Get-Content "$Series/series.json" -Raw | ConvertFrom-Json).final_attempt; if(-not $A){throw "no final attempt in $Series"}; $A }
switch ($Step) {
  'smoke' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/dev_closed_smoke_v1 --wall-timeout-s 3600 -- `
      --case weak_closure --plan configs/design/robot_packaging_native_line_v3.json `
      --inspection-profile configs/design/q502_retention_v8.json `
      --native-line-gate $R1/f1_audit_v6/readback.json --development-unadmitted `
      --order-count 2 --maximum-sim-s 40 --maximum-wall-s 2400 `
      --cell-control plc_plant --cell-plc-build $B --robot-jobs plc_bridge *> "$O/dev_closed_smoke_v1.log"
  }
  'preflight' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/path_preflight_r8 --wall-timeout-s 5400 -- `
      --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v8.json `
      --record-period-s 0.5 --record-before-s 3.0 *> "$O/path_preflight_r8.log"
  }
  'preflight_audit' {
    $A=Final "$O/path_preflight_r8"; $C="$O/path_preflight_r8/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_robot_path $C --cycle --output "$O/path_preflight_r8_path_audit" *> "$O/path_preflight_r8_path_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_idle $C --from-path --output "$O/path_preflight_r8_idle_audit" *> "$O/path_preflight_r8_idle_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/path_preflight_r8/attempt_${A}_motion_client_trace.jsonl" --output "$O/path_preflight_r8_ros2_readback.json" *> "$O/path_preflight_r8_ros2_readback.log"
  }
  'gate' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/c1_v1 --wall-timeout-s 9000 -- `
      --case weak_closure --plan configs/design/robot_packaging_native_line_v3.json `
      --inspection-profile configs/design/q502_retention_v8.json `
      --native-line-gate $R1/f1_audit_v6/readback.json `
      --fixture-gate "$O/path_preflight_r8_idle_audit/readback.json" --robot-path-gate "$O/path_preflight_r8_path_audit/readback.json" `
      --order-count 2 --maximum-sim-s 900 --maximum-wall-s 7800 --record-period-s 0.2 `
      --cell-control plc_plant --cell-plc-build $B --robot-jobs plc_bridge *> "$O/c1_v1.log"
  }
  'gate_audit' {
    $A=Final "$O/c1_v1"; $C="$O/c1_v1/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_robot_cycle $C --output "$O/c1_v1_cycle_audit" *> "$O/c1_v1_cycle_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_native_recording $C --output "$O/c1_v1_recording_audit" *> "$O/c1_v1_recording_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/c1_v1/attempt_${A}_motion_client_trace.jsonl" --output "$O/c1_v1_ros2_readback.json" *> "$O/c1_v1_ros2_readback.log"
    & $Reader setup/audit_dry_plc_trace.py $C --output "$O/c1_v1_dry_plc_readback.json" *> "$O/c1_v1_dry_plc_readback.log"
    & 'C:\cps-envs\robot-platform\.pixi\envs\default\python.exe' setup/audit_robot_job_trace.py $C --client-trace "$O/c1_v1/attempt_${A}_motion_client_trace.jsonl" --output "$O/c1_v1_job_readback.json" *> "$O/c1_v1_job_readback.log"
    & $Reader setup/audit_plant_wet_trace.py $C --output "$O/c1_v1_wet_readback.json" *> "$O/c1_v1_wet_readback.log"
  }
}
"step $Step exit $LASTEXITCODE"

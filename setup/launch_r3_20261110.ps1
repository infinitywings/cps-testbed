# Gate R3 (sub-phase R3, docs/PLAN_NEXT_STEPS_20261109_EN.md): the F2-R cycle with the robot cell commanded by the
# IEC PLC (official OpenPLC runtime in WSL, through the stdio relay) and the UR10 on the R1 ROS2 path, under the R1
# retry policy (setup/run_ros2_robot_cycle.py). Run one step at a time, in order:
#   preflight        ros2-mode unloaded robot-path / idle-fixture sweep on the final sources (admission gates only)
#   preflight_audit  frozen robot-path and idle readers (unchanged) + the ROS2 trace reader
#   gate             the preregistered gate run (weak_closure, two orders, SLM-2b native line, Q502 v8, PLC cell, robot job server)
#   gate_audit       frozen cycle reader v2, frozen recording reader, ROS2 trace reader, PLC trace reader, R3 job reader
param([Parameter(Mandatory)][ValidateSet('preflight','preflight_audit','gate','gate_audit')][string]$Step)
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$O='outputs/robot_jobs_r3_20261110'
$P2='outputs/plc_cell_r2_20261110'
$R1='outputs/ros2_robot_cycle_20261109'
$Py='.venv/Scripts/python.exe'
$Reader='C:\cps-envs\gdn\Scripts\python.exe'
function Final($Series){ $A=(Get-Content "$Series/series.json" -Raw | ConvertFrom-Json).final_attempt; if(-not $A){throw "no final attempt in $Series"}; $A }
switch ($Step) {
  'preflight' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/path_preflight_r4 --wall-timeout-s 5400 -- `
      --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v8.json `
      --record-period-s 0.5 --record-before-s 3.0 *> "$O/path_preflight_r4.log"
  }
  'preflight_audit' {
    $A=Final "$O/path_preflight_r4"; $C="$O/path_preflight_r4/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_robot_path $C --cycle --output "$O/path_preflight_r4_path_audit" *> "$O/path_preflight_r4_path_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_idle $C --from-path --output "$O/path_preflight_r4_idle_audit" *> "$O/path_preflight_r4_idle_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/path_preflight_r4/attempt_${A}_motion_client_trace.jsonl" --output "$O/path_preflight_r4_ros2_readback.json" *> "$O/path_preflight_r4_ros2_readback.log"
  }
  'gate' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/r3_v2 --wall-timeout-s 8400 -- `
      --case weak_closure --plan configs/design/robot_packaging_native_line_v3.json `
      --inspection-profile configs/design/q502_retention_v8.json `
      --native-line-gate $R1/f1_audit_v6/readback.json `
      --fixture-gate "$O/path_preflight_r4_idle_audit/readback.json" --robot-path-gate "$O/path_preflight_r4_path_audit/readback.json" `
      --order-count 2 --maximum-sim-s 900 --maximum-wall-s 7200 --record-period-s 0.2 `
      --cell-control plc_iec --cell-plc-build "$P2/plc_build_v1" --robot-jobs plc_bridge *> "$O/r3_v2.log"
  }
  'gate_audit' {
    $A=Final "$O/r3_v2"; $C="$O/r3_v2/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_robot_cycle $C --output "$O/r3_v2_cycle_audit" *> "$O/r3_v2_cycle_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_native_recording $C --output "$O/r3_v2_recording_audit" *> "$O/r3_v2_recording_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/r3_v2/attempt_${A}_motion_client_trace.jsonl" --output "$O/r3_v2_ros2_readback.json" *> "$O/r3_v2_ros2_readback.log"
    & $Reader setup/audit_cell_plc_trace.py $C --output "$O/r3_v2_plc_readback.json" *> "$O/r3_v2_plc_readback.log"
    & 'C:\cps-envs\robot-platform\.pixi\envs\default\python.exe' setup/audit_robot_job_trace.py $C --client-trace "$O/r3_v2/attempt_${A}_motion_client_trace.jsonl" --output "$O/r3_v2_job_readback.json" *> "$O/r3_v2_job_readback.log"
  }
}
"step $Step exit $LASTEXITCODE"

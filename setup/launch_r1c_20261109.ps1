# Gate R1 (sub-phase R, docs/PLAN_NEXT_STEPS_20261109_EN.md): the F2-R cycle with the ROS2 robot path, under the declared
# retry policy (setup/run_ros2_robot_cycle.py). Run one step at a time, in order:
#   preflight        ros2-mode unloaded robot-path / idle-fixture sweep on the final sources (admission gates only)
#   preflight_audit  frozen robot-path and idle readers (unchanged) + the ROS2 trace reader
#   gate             the preregistered gate run (weak_closure, two orders, SLM-2b native line, Q502 v8)
#   gate_audit       frozen cycle reader (v2: ROS2 scope check), frozen recording reader, ROS2 trace reader
param([Parameter(Mandatory)][ValidateSet('preflight','preflight_audit','gate','gate_audit')][string]$Step)
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$O='outputs/ros2_robot_cycle_20261109'
$Py='.venv/Scripts/python.exe'
$Reader='C:\cps-envs\gdn\Scripts\python.exe'
function Final($Series){ $A=(Get-Content "$Series/series.json" -Raw | ConvertFrom-Json).final_attempt; if(-not $A){throw "no final attempt in $Series"}; $A }
switch ($Step) {
  'preflight' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/path_preflight_r1 --wall-timeout-s 5400 -- `
      --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v8.json `
      --record-period-s 0.5 --record-before-s 3.0 *> "$O/path_preflight_r1.log"
  }
  'preflight_audit' {
    $A=Final "$O/path_preflight_r1"; $C="$O/path_preflight_r1/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_robot_path $C --cycle --output "$O/path_preflight_r1_path_audit" *> "$O/path_preflight_r1_path_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_idle $C --from-path --output "$O/path_preflight_r1_idle_audit" *> "$O/path_preflight_r1_idle_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/path_preflight_r1/attempt_${A}_motion_client_trace.jsonl" --output "$O/path_preflight_r1_ros2_readback.json" *> "$O/path_preflight_r1_ros2_readback.log"
  }
  'gate' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/r1c_v1 --wall-timeout-s 8400 -- `
      --case weak_closure --plan configs/design/robot_packaging_native_line_v3.json `
      --inspection-profile configs/design/q502_retention_v8.json `
      --native-line-gate outputs/wet_native_slmstall_20261103/filling_audit_v5/readback.json `
      --fixture-gate "$O/path_preflight_r1_idle_audit/readback.json" --robot-path-gate "$O/path_preflight_r1_path_audit/readback.json" `
      --order-count 2 --maximum-sim-s 900 --maximum-wall-s 7200 --record-period-s 0.2 *> "$O/r1c_v1.log"
  }
  'gate_audit' {
    $A=Final "$O/r1c_v1"; $C="$O/r1c_v1/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_robot_cycle $C --output "$O/r1c_v1_cycle_audit" *> "$O/r1c_v1_cycle_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_native_recording $C --output "$O/r1c_v1_recording_audit" *> "$O/r1c_v1_recording_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/r1c_v1/attempt_${A}_motion_client_trace.jsonl" --output "$O/r1c_v1_ros2_readback.json" *> "$O/r1c_v1_ros2_readback.log"
  }
}
"step $Step exit $LASTEXITCODE"

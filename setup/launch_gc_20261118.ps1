# Gate C (docs/PLAN_NEXT_STEPS_20261109_EN.md, gate C design): the dual-line campaign, lane A from line 1, lane B from line 2,
# two orders per line. GC-0 (the dual re-admission) is setup/launch_gc0_rq2v3.sh. Run one step at a time, in order:
#   build            generate plc/plant_gc (order count 4) from a gate-C run manifest, compile (STruC++), build into plc_build_v1
#   smoke            development only (unadmitted, 120 s after the join): the dual path end to end (v3: on the Isaac ROS2 stack)
#   preflight        ros2-mode unloaded robot-path / idle-fixture sweep on the final sources (admission gates only); r13 on the
#                    Isaac ROS2 stack (startup-crash revision after ab_v1)
#   preflight_audit  frozen robot-path and idle readers + the ROS2 trace reader
#   gate             gc_v3 (gc_v1 failed on the scrap-tray instrument, preflight r12 after its revision; gc_v2 failed on the cycle reader's
#                    single-lid tray rule, reader revised; on the Isaac ROS2 stack after ab_v1): weak closure, dual plan, order count 4, the gate-C PLC build, dose coupling, robot job server
#   gate_audit       the C2-P2 reader set (dual-aware wet and dose readers) + the gate-C evidence and reader
param([Parameter(Mandatory)][ValidateSet('build','smoke','preflight','preflight_audit','gate','gate_audit')][string]$Step)
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$O='outputs/plant_gc_20261118'
$B="$O/plc_build_v1"
$G='gc_v3'
$P='path_preflight_r13'
$Stack=@('--ros2-stack','isaac')
$Py='.venv/Scripts/python.exe'
$Reader='C:\cps-envs\gdn\Scripts\python.exe'
$Common=@('--case','weak_closure','--plan','configs/design/robot_packaging_native_line_dual_v1.json',
  '--inspection-profile','configs/design/q502_retention_v8.json','--native-line-gate',"$O/rq2_audit_v3/readback.json",
  '--order-count','4','--cell-control','plc_plant','--dose-coupling','--robot-jobs','plc_bridge')
function Final($Series){ $A=(Get-Content "$Series/series.json" -Raw | ConvertFrom-Json).final_attempt; if(-not $A){throw "no final attempt in $Series"}; $A }
switch ($Step) {
  'build' {
    & $Py setup/gen_plant_gc_plc.py --manifest "$O/dev_gc_smoke_v1/attempt_1/manifest.json" *> "$O/plc_build_v1_gen.log"
    & node setup/compile_plant_plc.mjs "$B/generated" plc/plant_gc *> "$O/plc_build_v1_compile.log"
    & wsl.exe -d CPS-OpenModelica-1.27.1 --cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS -- /opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/bin/python3 setup/build_plant_plc.py --output $B --source-dir plc/plant_gc *> "$O/plc_build_v1_build.log"
  }
  'smoke' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/dev_gc_smoke_v3 @Stack --max-attempts 1 --wall-timeout-s 5400 -- @Common `
      --cell-plc-build "$O/plc_build_dev1" --development-unadmitted --maximum-sim-s 120 --maximum-wall-s 5000 *> "$O/dev_gc_smoke_v3.log"
  }
  'preflight' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/$P @Stack --wall-timeout-s 5400 -- `
      --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v8.json `
      --record-period-s 0.5 --record-before-s 3.0 *> "$O/$P.log"
  }
  'preflight_audit' {
    $A=Final "$O/$P"; $C="$O/$P/attempt_$A"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_robot_path $C --cycle --output "$O/${P}_path_audit" *> "$O/${P}_path_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_q502_idle $C --from-path --output "$O/${P}_idle_audit" *> "$O/${P}_idle_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace "$O/$P/attempt_${A}_motion_client_trace.jsonl" --output "$O/${P}_ros2_readback.json" *> "$O/${P}_ros2_readback.log"
  }
  'gate' {
    & $Py setup/run_ros2_robot_cycle.py --series $O/$G @Stack --wall-timeout-s 14400 -- @Common --cell-plc-build $B `
      --fixture-gate "$O/${P}_idle_audit/readback.json" --robot-path-gate "$O/${P}_path_audit/readback.json" `
      --maximum-sim-s 1800 --maximum-wall-s 13800 --record-period-s 0.2 *> "$O/$G.log"
  }
  'gate_audit' {
    $A=Final "$O/$G"; $C="$O/$G/attempt_$A"; $T="$O/$G/attempt_${A}_motion_client_trace.jsonl"
    & $Reader setup/run_frozen_audit.py setup.audit_robot_cycle $C --output "$O/${G}_cycle_audit" *> "$O/${G}_cycle_audit.log"
    & $Reader setup/run_frozen_audit.py setup.audit_native_recording $C --output "$O/${G}_recording_audit" *> "$O/${G}_recording_audit.log"
    & $Reader setup/audit_ros2_robot_trace.py $C --client-trace $T --output "$O/${G}_ros2_readback.json" *> "$O/${G}_ros2_readback.log"
    & $Reader setup/audit_dry_plc_trace.py $C --output "$O/${G}_dry_plc_readback.json" *> "$O/${G}_dry_plc_readback.log"
    & 'C:\cps-envs\robot-platform\.pixi\envs\default\python.exe' setup/audit_robot_job_trace.py $C --client-trace $T --output "$O/${G}_job_readback.json" *> "$O/${G}_job_readback.log"
    & $Reader setup/audit_plant_wet_trace.py $C --output "$O/${G}_wet_readback.json" *> "$O/${G}_wet_readback.log"
    & $Reader setup/audit_dose_coupling.py $C --output "$O/${G}_dose_readback.json" *> "$O/${G}_dose_readback.log"
    & $Reader setup/gate_c_evidence.py $C --client-trace $T --output "$O/${G}_evidence" *> "$O/${G}_evidence.log"
    & $Reader setup/audit_gate_c.py $C --client-trace $T --evidence "$O/${G}_evidence" --output "$O/${G}_gate_c_readback.json" *> "$O/${G}_gate_c_readback.log"
  }
}
"step $Step exit $LASTEXITCODE"

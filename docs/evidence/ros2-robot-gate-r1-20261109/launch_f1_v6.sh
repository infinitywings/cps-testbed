#!/bin/bash
# F1 v6 (re-admission for R1c, 9 November 2026): the F1 v5 protocol unchanged, on the same SLM-2b build
# (filling_slt_build_v1), with today's sources. line_channels.py and recipe_plc.py changed after F1 v5 for RQ1/TR/DC1
# (new schedules, an inactive downstream_hold, a dual-line identity); the F2-R cycle driver therefore refuses F1 v5.
# Reader: today's audit_native_line_filling.py, already regression-checked on F1 v5 data (purge_reader_regression_f1v5).
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/ros2_robot_cycle_20261109
B=outputs/wet_native_slmstall_20261103/filling_slt_build_v1
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== run $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --steady-local SLT --build $B --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --line R1@2 --horizon 3600 --tail 30 --wall-seconds 7200 --output $O/f1_run_v6 > $O/f1_run_stdout_v6.txt 2>&1; echo "run exit $?"
echo "== replay $(date -Is)"
$VPY setup/make_replay_reference.py --case $O/f1_run_v6 --package CPSReplayFillv6 --plant CPSWetThermalSLM.FillingLineInputSLT --output $O/f1_replay_source_v6/CPSReplayFillv6.mo > $O/f1_replay_stdout_v6.txt 2>&1 || { echo "replay failed"; exit 1; }
END=$($VPY -c "import json,math;r=json.load(open('$O/f1_run_v6/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))")
echo "== reference to ${END} s $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --seconds $END --replay-source $O/f1_replay_source_v6/CPSReplayFillv6.mo --replay-model CPSReplayFillv6.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/f1_reference_v6 > $O/f1_reference_stdout_v6.txt 2>&1; echo "reference exit $?"
echo "== audit $(date -Is)"
$VPY setup/audit_native_line_filling.py --case $O/f1_run_v6 --reference $O/f1_reference_v6 --output $O/f1_audit_v6 > $O/f1_audit_stdout_v6.txt 2>&1; echo "audit exit $?"
echo "== done $(date -Is)"

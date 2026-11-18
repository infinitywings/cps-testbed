#!/bin/bash
# Gate C, GC-0 (docs/PLAN_NEXT_STEPS_20261109_EN.md, gate C design): RQ2 v2's arguments rerun on today's sources, its replay
# reference, and the unchanged F1 reader. The readback is the native-line gate of the dual coupled cycle.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/plant_gc_20261118
B=outputs/native_requalify_slm2b_20261104/rq2_build_v1
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
mkdir -p $O
echo "== run $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --purge --steady-local SLT --build $B --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --line R1@2 --line R2@60 --horizon 5400 --tail 30 --wall-seconds 7200 --output $O/rq2_run_v3 > $O/rq2_run_stdout_v3.txt 2>&1; echo "run exit $?"
echo "== replay $(date -Is)"
$VPY setup/make_replay_reference.py --case $O/rq2_run_v3 --package CPSReplayRQ2v3 --plant CPSWetThermalSLMDual.DualFillingLineInputSLT --output $O/rq2_replay_source_v3/CPSReplayRQ2v3.mo > $O/rq2_replay_stdout_v3.txt 2>&1 || { echo "replay failed"; exit 1; }
END=$($VPY -c "import json,math;r=json.load(open('$O/rq2_run_v3/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))")
echo "== reference to ${END} s $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 2 --seconds $END --replay-source $O/rq2_replay_source_v3/CPSReplayRQ2v3.mo --replay-model CPSReplayRQ2v3.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/rq2_reference_v3 > $O/rq2_reference_stdout_v3.txt 2>&1; echo "reference exit $?"
echo "== audit $(date -Is)"
# The reader takes an output folder (it writes executed_reader.py and readback.json into it).
$VPY -m setup.audit_native_line_filling --case $O/rq2_run_v3 --reference $O/rq2_reference_v3 --output $O/rq2_audit_v3 > $O/rq2_audit_stdout_v3.txt 2>&1; echo "audit exit $?"
echo "== done $(date -Is)"

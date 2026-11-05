#!/bin/bash
# Preregistered RQ2 v2 (docs/scenarios/WET_NATIVE_REQUALIFY_SLM2B_20261104_EN.md): RQ2 v1 plus the declared start-up purge; same plant build; one native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/native_requalify_slm2b_20261104
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== run $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --purge --steady-local SLT --build $O/rq2_build_v1 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --line R1@2 --line R2@60 --horizon 5400 --tail 30 --wall-seconds 7200 --output $O/rq2_run_v2 > $O/rq2_run_stdout_v2.txt 2>&1; echo "run exit $?"
echo "== replay $(date -Is)"
$VPY setup/make_replay_reference.py --case $O/rq2_run_v2 --package CPSReplayRQ2v2 --plant CPSWetThermalSLMDual.DualFillingLineInputSLT --output $O/rq2_replay_source_v2/CPSReplayRQ2v2.mo > $O/rq2_replay_stdout_v2.txt 2>&1 || { echo "replay failed"; exit 1; }
END=$($VPY -c "import json,math;r=json.load(open('$O/rq2_run_v2/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))")
echo "== reference to ${END} s $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 2 --seconds $END --replay-source $O/rq2_replay_source_v2/CPSReplayRQ2v2.mo --replay-model CPSReplayRQ2v2.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/rq2_reference_v2 > $O/rq2_reference_stdout_v2.txt 2>&1; echo "reference exit $?"
echo "== done $(date -Is)"

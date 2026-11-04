#!/bin/bash
# Preregistered RQ2 (docs/scenarios/WET_NATIVE_REQUALIFY_SLM2B_20261104_EN.md): dual SLM-2b, R1@2 + R2@60 with per-batch filling; one native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/native_requalify_slm2b_20261104
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== build $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile filling-slt-dual-input --seconds 5400 --tolerance 1e-9 --wall-seconds 1800 --output $O/rq2_build_v1 > $O/rq2_build_stdout_v1.txt 2>&1 || { echo "build failed $?"; exit 1; }
echo "== run $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --steady-local SLT --build $O/rq2_build_v1 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --line R1@2 --line R2@60 --horizon 5400 --tail 30 --wall-seconds 7200 --output $O/rq2_run_v1 > $O/rq2_run_stdout_v1.txt 2>&1; echo "run exit $?"
echo "== replay $(date -Is)"
$VPY setup/make_replay_reference.py --case $O/rq2_run_v1 --package CPSReplayRQ2v1 --plant CPSWetThermalSLMDual.DualFillingLineInputSLT --output $O/rq2_replay_source_v1/CPSReplayRQ2v1.mo > $O/rq2_replay_stdout_v1.txt 2>&1 || { echo "replay failed"; exit 1; }
END=$($VPY -c "import json,math;r=json.load(open('$O/rq2_run_v1/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))")
echo "== reference to ${END} s $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 2 --seconds $END --replay-source $O/rq2_replay_source_v1/CPSReplayRQ2v1.mo --replay-model CPSReplayRQ2v1.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/rq2_reference_v1 > $O/rq2_reference_stdout_v1.txt 2>&1; echo "reference exit $?"
echo "== done $(date -Is)"

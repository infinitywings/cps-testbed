#!/bin/bash
# Preregistered DC1 (docs/scenarios/WET_NATIVE_DUALCIP_SLM2B_20261105_EN.md): dual SLM-2b, D3 programmes with filling and start-up purge; one native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/native_dualcip_slm2b_20261105
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== build $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile filling-slt-dual-input --seconds 7200 --tolerance 1e-9 --wall-seconds 1800 --output $O/dc1_build_v1 > $O/dc1_build_stdout_v1.txt 2>&1 || { echo "build failed $?"; exit 1; }
echo "== run $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --purge --steady-local SLT --build $O/dc1_build_v1 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --line R1,CIP,R2@2 --line R2,CIP,R1@60 --horizon 7000 --tail 30 --wall-seconds 7200 --output $O/dc1_run_v1 > $O/dc1_run_stdout_v1.txt 2>&1; echo "run exit $?"
echo "== replay $(date -Is)"
$VPY setup/make_replay_reference.py --case $O/dc1_run_v1 --package CPSReplayDC1v1 --plant CPSWetThermalSLMDual.DualFillingLineInputSLT --output $O/dc1_replay_source_v1/CPSReplayDC1v1.mo > $O/dc1_replay_stdout_v1.txt 2>&1 || { echo "replay failed"; exit 1; }
END=$($VPY -c "import json,math;r=json.load(open('$O/dc1_run_v1/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))")
echo "== reference to ${END} s $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 2 --seconds $END --replay-source $O/dc1_replay_source_v1/CPSReplayDC1v1.mo --replay-model CPSReplayDC1v1.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/dc1_reference_v1 > $O/dc1_reference_stdout_v1.txt 2>&1; echo "reference exit $?"
echo "== done $(date -Is)"

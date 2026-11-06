#!/bin/bash
# Preregistered plan H gates H1 (high) and H2 (thermal) (docs/scenarios/WET_NATIVE_HIGH_TRIP_SLM2B_20261106_EN.md);
# one native owner at a time, each step within a 7,200 s wall budget.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/native_trip_high_20261106
B=outputs/native_requalify_slm2b_20261104/rq1_build_v1
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
for spec in "h1 high 9000" "h2 thermal 6000"; do
  set -- $spec; K=$(echo $1 | tr a-z A-Z)
  echo "== $1 run $(date -Is)"
  $CPY setup/run_native_trip_driver.py --program $2 --build $B --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --horizon $3 --tail 30 --wall-seconds 7200 --output $O/$1_run_v1 > $O/$1_run_stdout_v1.txt 2>&1; echo "$1 run exit $?"
  echo "== $1 replay $(date -Is)"
  $VPY setup/make_replay_reference.py --case $O/$1_run_v1 --package CPSReplay${K}v1 --plant CPSWetThermalSLM.FillingLineInputSLT --output $O/$1_replay_source_v1/CPSReplay${K}v1.mo > $O/$1_replay_stdout_v1.txt 2>&1 || { echo "$1 replay failed"; continue; }
  END=$($VPY -c "import json,math;r=json.load(open('$O/$1_run_v1/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))")
  echo "== $1 reference to ${END} s $(date -Is)"
  $VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 1 --seconds $END --replay-source $O/$1_replay_source_v1/CPSReplay${K}v1.mo --replay-model CPSReplay${K}v1.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/$1_reference_v1 > $O/$1_reference_stdout_v1.txt 2>&1; echo "$1 reference exit $?"
done
echo "== done $(date -Is)"

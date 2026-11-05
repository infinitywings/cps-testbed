#!/bin/bash
# Preregistered SLM-2b driven-trip gates TR1/TR2 (docs/scenarios/WET_NATIVE_TRIP_SLM2B_20261105_EN.md); one native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/native_trip_slm2b_20261105
B=outputs/native_requalify_slm2b_20261104
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
for spec in "tr1 1 slt-close-trip rq1_build_v1 CPSWetThermalSLM.FillingLineInputSLT 130" "tr2 2 slt-dual-trip rq2_build_v1 CPSWetThermalSLMDual.DualFillingLineInputSLT 150"; do
  set -- $spec; K=$(echo $1 | tr a-z A-Z)
  echo "== $1 pilot $(date -Is)"
  $CPY setup/run_native_line_pilot.py --lines $2 --schedule $3 --build $B/$4 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --wall-seconds 7200 --output $O/$1_pilot_v1 > $O/$1_pilot_stdout_v1.txt 2>&1; echo "$1 pilot exit $?"
  echo "== $1 replay $(date -Is)"
  $VPY setup/make_replay_reference.py --case $O/$1_pilot_v1 --package CPSReplay${K}v1 --plant $5 --output $O/$1_replay_source_v1/CPSReplay${K}v1.mo > $O/$1_replay_stdout_v1.txt 2>&1 || { echo "$1 replay failed"; continue; }
  echo "== $1 reference $(date -Is)"
  $VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines $2 --seconds $6 --replay-source $O/$1_replay_source_v1/CPSReplay${K}v1.mo --replay-model CPSReplay${K}v1.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/$1_reference_v1 > $O/$1_reference_stdout_v1.txt 2>&1; echo "$1 reference exit $?"
done
echo "== done $(date -Is)"

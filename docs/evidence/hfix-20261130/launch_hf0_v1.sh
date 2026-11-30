#!/bin/bash
# Plan H-fix gate HF0 (docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md): the revised sources with both H-fix
# parameters false must reproduce TR1. Fresh build of the adopted single line from current sources, the TR1 pilot
# schedule, its replay reference and the unchanged TR reader. One native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/hfix_20261130
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== hf0 build $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile filling-slt-line-input --seconds 7200 --tolerance 1e-9 --wall-seconds 1800 --output $O/hf0_build_v1 > $O/hf0_build_stdout_v1.txt 2>&1 || { echo "build failed $?"; exit 1; }
echo "== hf0 pilot $(date -Is)"
$CPY setup/run_native_line_pilot.py --lines 1 --schedule slt-close-trip --build $O/hf0_build_v1 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --wall-seconds 7200 --output $O/hf0_tr1_pilot_v1 > $O/hf0_tr1_pilot_stdout_v1.txt 2>&1; echo "pilot exit $?"
echo "== hf0 replay $(date -Is)"
$VPY setup/make_replay_reference.py --case $O/hf0_tr1_pilot_v1 --package CPSReplayHF0v1 --plant CPSWetThermalSLM.FillingLineInputSLT --output $O/hf0_tr1_replay_source_v1/CPSReplayHF0v1.mo > $O/hf0_tr1_replay_stdout_v1.txt 2>&1 || { echo "replay failed"; exit 1; }
echo "== hf0 reference $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 1 --seconds 130 --replay-source $O/hf0_tr1_replay_source_v1/CPSReplayHF0v1.mo --replay-model CPSReplayHF0v1.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/hf0_tr1_reference_v1 > $O/hf0_tr1_reference_stdout_v1.txt 2>&1; echo "reference exit $?"
echo "== hf0 reader $(date -Is)"
$VPY setup/audit_native_trip_slt.py --case $O/hf0_tr1_pilot_v1 --reference $O/hf0_tr1_reference_v1 --output $O/hf0_tr1_audit_v1 > $O/hf0_tr1_audit_stdout_v1.txt 2>&1; echo "reader exit $?"
echo "== done $(date -Is)"

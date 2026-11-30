#!/bin/bash
# Plan H-fix revision v3 (inlet-high hysteresis) reruns, all fresh: compile check, HF0 v2 (fixes off, TR1 pilot, replay
# reference, unchanged TR reader), HF1 v3 and HF2 v3 (fixes on, reader v3). One native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/hfix_20261130
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== check $(date -Is)"
$VPY setup/check_hfix_models.py --output $O/check_v3 > $O/check_stdout_v3.txt 2>&1; echo "check exit $?"
echo "== hf0 build $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile filling-slt-line-input --seconds 7200 --tolerance 1e-9 --wall-seconds 1800 --output $O/hf0_build_v2 > $O/hf0_build_stdout_v2.txt 2>&1 || { echo "hf0 build failed $?"; exit 1; }
$CPY setup/run_native_line_pilot.py --lines 1 --schedule slt-close-trip --build $O/hf0_build_v2 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --wall-seconds 7200 --output $O/hf0_tr1_pilot_v2 > $O/hf0_tr1_pilot_stdout_v2.txt 2>&1; echo "hf0 pilot exit $?"
$VPY setup/make_replay_reference.py --case $O/hf0_tr1_pilot_v2 --package CPSReplayHF0v2 --plant CPSWetThermalSLM.FillingLineInputSLT --output $O/hf0_tr1_replay_source_v2/CPSReplayHF0v2.mo > $O/hf0_tr1_replay_stdout_v2.txt 2>&1 || { echo "replay failed"; exit 1; }
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 1 --seconds 130 --replay-source $O/hf0_tr1_replay_source_v2/CPSReplayHF0v2.mo --replay-model CPSReplayHF0v2.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/hf0_tr1_reference_v2 > $O/hf0_tr1_reference_stdout_v2.txt 2>&1; echo "hf0 reference exit $?"
$VPY setup/audit_native_trip_slt.py --case $O/hf0_tr1_pilot_v2 --reference $O/hf0_tr1_reference_v2 --output $O/hf0_tr1_audit_v2 > $O/hf0_tr1_audit_stdout_v2.txt 2>&1; echo "hf0 reader exit $?"
echo "== hfix build $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile filling-slt-hfix-line-input --seconds 3600 --tolerance 1e-9 --wall-seconds 1800 --output $O/hfix_build_v2 > $O/hfix_build_stdout_v2.txt 2>&1 || { echo "hfix build failed $?"; exit 1; }
for spec in "hf1 hfix-drain" "hf2 hfix-recirc"; do
  set -- $spec
  echo "== $1 run $(date -Is)"
  $CPY setup/run_native_trip_driver.py --build $O/hfix_build_v2 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --program $2 --steady-local SLT-HFIX --horizon 3000 --tail 30 --wall-seconds 7200 --output $O/$1_run_v3 > $O/$1_run_stdout_v3.txt 2>&1; echo "$1 run exit $?"
  $VPY setup/audit_hfix.py --case $O/$1_run_v3 --output $O/$1_audit_v4 > $O/$1_audit_stdout_v4.txt 2>&1; echo "$1 reader exit $?"
done
echo "== done $(date -Is)"

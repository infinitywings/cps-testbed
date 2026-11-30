#!/bin/bash
# Plan H-fix revision v4 (reader corrections): TR-reader flag regression on TR1 v1's own rows, then fresh HF0 v3 and HF2 v4.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/hfix_20261130
T=outputs/native_trip_slm2b_20261105
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== tr1 v1 rows, flag on $(date -Is)"
$VPY setup/audit_native_trip_slt.py --case $T/tr1_pilot_v1 --reference $T/tr1_reference_v1 --output $O/tr1v1_flag_audit_v1 --bool-init-all-switches > $O/tr1v1_flag_audit_stdout_v1.txt 2>&1; echo "regression reader exit $?"
echo "== hf0 v3 $(date -Is)"
$CPY setup/run_native_line_pilot.py --lines 1 --schedule slt-close-trip --build $O/hf0_build_v2 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --wall-seconds 7200 --output $O/hf0_tr1_pilot_v3 > $O/hf0_tr1_pilot_stdout_v3.txt 2>&1; echo "hf0 pilot exit $?"
$VPY setup/make_replay_reference.py --case $O/hf0_tr1_pilot_v3 --package CPSReplayHF0v3 --plant CPSWetThermalSLM.FillingLineInputSLT --output $O/hf0_tr1_replay_source_v3/CPSReplayHF0v3.mo > $O/hf0_tr1_replay_stdout_v3.txt 2>&1 || { echo "replay failed"; exit 1; }
$VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 1 --seconds 130 --replay-source $O/hf0_tr1_replay_source_v3/CPSReplayHF0v3.mo --replay-model CPSReplayHF0v3.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/hf0_tr1_reference_v3 > $O/hf0_tr1_reference_stdout_v3.txt 2>&1; echo "hf0 reference exit $?"
$VPY setup/audit_native_trip_slt.py --case $O/hf0_tr1_pilot_v3 --reference $O/hf0_tr1_reference_v3 --output $O/hf0_tr1_audit_v3 --bool-init-all-switches > $O/hf0_tr1_audit_stdout_v3.txt 2>&1; echo "hf0 reader exit $?"
echo "== hf2 v4 $(date -Is)"
$CPY setup/run_native_trip_driver.py --build $O/hfix_build_v2 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --program hfix-recirc --steady-local SLT-HFIX --horizon 3000 --tail 30 --wall-seconds 7200 --output $O/hf2_run_v4 > $O/hf2_run_stdout_v4.txt 2>&1; echo "hf2 run exit $?"
$VPY setup/audit_hfix.py --case $O/hf2_run_v4 --output $O/hf2_audit_v5 > $O/hf2_audit_stdout_v5.txt 2>&1; echo "hf2 reader exit $?"
echo "== done $(date -Is)"

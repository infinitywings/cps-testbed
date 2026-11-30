#!/bin/bash
# Plan H-fix revision v5 (fast-acting isolating valve): fresh build, HF1 v4 and HF2 v5 with reader v4. One native owner.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/hfix_20261130
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== check $(date -Is)"
$VPY setup/check_hfix_models.py --output $O/check_v5 > $O/check_stdout_v5.txt 2>&1; echo "check exit $?"
echo "== hfix build $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile filling-slt-hfix-line-input --seconds 3600 --tolerance 1e-9 --wall-seconds 1800 --output $O/hfix_build_v3 > $O/hfix_build_stdout_v3.txt 2>&1 || { echo "hfix build failed $?"; exit 1; }
for spec in "hf1 hfix-drain v4 v6" "hf2 hfix-recirc v5 v6"; do
  set -- $spec
  echo "== $1 run $(date -Is)"
  $CPY setup/run_native_trip_driver.py --build $O/hfix_build_v3 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --program $2 --steady-local SLT-HFIX --horizon 3000 --tail 30 --wall-seconds 7200 --output $O/$1_run_$3 > $O/$1_run_stdout_$3.txt 2>&1; echo "$1 run exit $?"
  $VPY setup/audit_hfix.py --case $O/$1_run_$3 --output $O/$1_audit_$4 > $O/$1_audit_stdout_$4.txt 2>&1; echo "$1 reader exit $?"
done
echo "== done $(date -Is)"

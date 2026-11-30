#!/bin/bash
# v2 after v1 failed at start-up (IO spec named the SLT model, not the H-fix build; no physics ran). Reuses hfix_build_v1.
# Plan H-fix gates HF1 (driven drain to the combined mix-low switch) and HF2 (recirculation isolation and inlet-high stop),
# on the single SLM-2b filling line with both H-fixes (CPSWetHFix.FillingLineInputSLT). One native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/hfix_20261130
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD


for spec in "hf1 hfix-drain" "hf2 hfix-recirc"; do
  set -- $spec
  echo "== $1 run $(date -Is)"
  $CPY setup/run_native_trip_driver.py --build $O/hfix_build_v1 --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --program $2 --steady-local SLT-HFIX --horizon 3000 --tail 30 --wall-seconds 7200 --output $O/$1_run_v2 > $O/$1_run_stdout_v2.txt 2>&1; echo "$1 run exit $?"
  echo "== $1 reader $(date -Is)"
  $VPY setup/audit_hfix.py --case $O/$1_run_v2 --output $O/$1_audit_v2 > $O/$1_audit_stdout_v2.txt 2>&1; echo "$1 reader exit $?"
done
echo "== done $(date -Is)"

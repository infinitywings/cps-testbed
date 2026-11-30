#!/bin/bash
# HF1/HF2 reader v3: the v2 reader stopped while loading rows (recorded Booleans are written True/False), before any check.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
export PYTHONPATH=$PWD
for g in hf1 hf2; do
  echo "== $g"
  /opt/cps-modelica/venv/bin/python setup/audit_hfix.py --case outputs/hfix_20261130/${g}_run_v2 --output outputs/hfix_20261130/${g}_audit_v3; echo "exit $?"
done

#!/bin/bash
# Development smokes for plan H (code path and wall rate only; capped before any thermal trip). One native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/native_trip_high_20261106
B=outputs/native_requalify_slm2b_20261104/rq1_build_v1
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
for prog in high thermal; do
  echo "== dev $prog $(date -Is)"
  $CPY setup/run_native_trip_driver.py --program $prog --build $B --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --horizon 600 --wall-seconds 1800 --output $O/dev_${prog}_smoke_v1 > $O/dev_${prog}_smoke_stdout_v1.txt 2>&1; echo "dev $prog exit $?"
done
echo "== done $(date -Is)"

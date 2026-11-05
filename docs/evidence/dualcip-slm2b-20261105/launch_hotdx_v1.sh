#!/bin/bash
# DUAL-CIP-STIFF diagnosis on the dual SLM-2b build (diagnostic fixture, not a gate); one native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/native_dualcip_slm2b_20261105
B=outputs/native_requalify_slm2b_20261104/rq2_build_v1
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
for v in a b c; do
  echo "== hotdx-$v $(date -Is)"
  $CPY setup/run_native_line_pilot.py --lines 2 --schedule slt-dual-hotdx-$v --build $B --input-bridge outputs/wet_native_line_20261029/input_bridge_build_v4 --wall-seconds 1500 --output $O/hotdx_${v}_v1 > $O/hotdx_${v}_stdout_v1.txt 2>&1; echo "hotdx-$v exit $?"
done
echo "== done $(date -Is)"

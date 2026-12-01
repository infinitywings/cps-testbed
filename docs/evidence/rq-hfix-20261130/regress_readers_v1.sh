#!/bin/bash
# Reader revision RQ-HFIX (docs/scenarios/WET_HFIX_REQUALIFY_20261130_EN.md): on every stored SLM-2b gate run, the revised
# readers must write readbacks identical to the HEAD (3367daa) readers'. No plant is run.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/rq_hfix_20261130/regression
HEAD_SRC=outputs/rq_hfix_20261130/head_src
VPY=/opt/cps-modelica/venv/bin/python
mkdir -p $O
T=outputs/native_trip_slm2b_20261105; R=outputs/native_requalify_slm2b_20261104; D=outputs/native_dualcip_slm2b_20261105; H=outputs/native_trip_high_20261106
for spec in "tr1 audit_native_trip_slt $T/tr1_pilot_v1 $T/tr1_reference_v1" "tr2 audit_native_trip_slt $T/tr2_pilot_v1 $T/tr2_reference_v1" \
  "rq1 audit_native_line_filling $R/rq1_run_v1 $R/rq1_reference_v1" "rq2 audit_native_line_filling $R/rq2_run_v2 $R/rq2_reference_v2" \
  "dc1 audit_native_line_filling $D/dc1_run_v1 $D/dc1_reference_v1" "h1a audit_native_driven_trip $H/h1a_run_v2 $H/h1a_reference_v2" \
  "h1b audit_native_driven_trip $H/h1b_run_v2 $H/h1b_reference_v2" "h2 audit_native_driven_trip $H/h2_run_v2 $H/h2_reference_v2"; do
  set -- $spec
  echo "== $1 $(date -Is)"
  PYTHONPATH=$PWD/$HEAD_SRC:$PWD $VPY $HEAD_SRC/setup/$2.py --case $3 --reference $4 --output $O/head_$1 > $O/head_$1_stdout.txt 2>&1; echo "$1 head exit $?"
  PYTHONPATH=$PWD $VPY setup/$2.py --case $3 --reference $4 --output $O/rev_$1 > $O/rev_$1_stdout.txt 2>&1; echo "$1 revised exit $?"
  $VPY setup/compare_readbacks.py --base $O/head_$1/readback.json --revised $O/rev_$1/readback.json > $O/compare_$1.json; echo "$1 compare exit $?"
done
echo "== done $(date -Is)"

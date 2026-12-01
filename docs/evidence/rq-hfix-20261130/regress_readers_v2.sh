#!/bin/bash
# Reader revision RQ-HFIX v2 (docs/scenarios/WET_HFIX_REQUALIFY_20261130_EN.md): the driven-trip reader v2 must write
# readbacks identical to HEAD 3367daa's on the stored SLM-2b H runs. Report only (no verdict): v2 on the H-fix v1 rows.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/rq_hfix_20261130/regression_v2
HEAD_SRC=outputs/rq_hfix_20261130/head_src
VPY=/opt/cps-modelica/venv/bin/python
mkdir -p $O
H=outputs/native_trip_high_20261106; F=outputs/rq_hfix_20261130
for c in h1a h1b h2; do
  echo "== $c $(date -Is)"
  PYTHONPATH=$PWD/$HEAD_SRC:$PWD $VPY $HEAD_SRC/setup/audit_native_driven_trip.py --case $H/${c}_run_v2 --reference $H/${c}_reference_v2 --output $O/head_$c > $O/head_${c}_stdout.txt 2>&1; echo "$c head exit $?"
  PYTHONPATH=$PWD $VPY setup/audit_native_driven_trip.py --case $H/${c}_run_v2 --reference $H/${c}_reference_v2 --output $O/rev_$c > $O/rev_${c}_stdout.txt 2>&1; echo "$c revised exit $?"
  $VPY setup/compare_readbacks.py --base $O/head_$c/readback.json --revised $O/rev_$c/readback.json > $O/compare_$c.json; echo "$c compare exit $?"
  PYTHONPATH=$PWD $VPY setup/audit_native_driven_trip.py --case $F/${c}_v1 --reference $F/${c}_v1_reference --output $O/report_only_hfix_${c}_v1 > $O/report_only_hfix_${c}_v1_stdout.txt 2>&1; echo "$c hfix v1 rows, v2 reader (report only) exit $?"
done
echo "== done $(date -Is)"

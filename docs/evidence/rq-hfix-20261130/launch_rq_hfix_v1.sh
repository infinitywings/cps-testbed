#!/bin/bash
# Preregistered plan RQ-HFIX v1 (docs/scenarios/WET_HFIX_REQUALIFY_20261130_EN.md): gate 4 of plan H-fix, the wet
# requalification on SLT-HFIX. Each gate repeats its passing SLM-2b configuration on the H-fix plant; one native owner at
# a time, each step within a 7,200 s wall budget.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/rq_hfix_20261130
BR=outputs/wet_native_line_20261029/input_bridge_build_v4
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
S=CPSWetHFix.FillingLineInputSLT; DU=CPSWetHFix.DualFillingLineInputSLT
end_of(){ $VPY -c "import json,math;r=json.load(open('$O/$1/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))"; }
reference(){ # case package plant lines seconds
  $VPY setup/make_replay_reference.py --case $O/$1 --package $2 --plant $3 --output $O/${1}_replay/$2.mo > $O/${1}_replay_stdout.txt 2>&1 || { echo "$1 replay failed"; return 1; }
  $VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines $4 --seconds $5 --replay-source $O/${1}_replay/$2.mo --replay-model $2.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/${1}_reference > $O/${1}_reference_stdout.txt 2>&1; echo "$1 reference exit $?"; }

echo "== builds $(date -Is)"
$VPY setup/build_native_io_bounded.py --profile filling-slt-hfix-line-input --seconds 7200 --tolerance 1e-9 --wall-seconds 1800 --output $O/single_build_v1 > $O/single_build_stdout_v1.txt 2>&1 || { echo "single build failed $?"; exit 1; }
$VPY setup/build_native_io_bounded.py --profile filling-slt-hfix-dual-input --seconds 7200 --tolerance 1e-9 --wall-seconds 1800 --output $O/dual_build_v1 > $O/dual_build_stdout_v1.txt 2>&1 || { echo "dual build failed $?"; exit 1; }

# TR1 / TR2: driven low-level trips (pilot schedules), trip reader with the BOOL-INIT flag.
for spec in "tr1 1 slt-close-trip single_build_v1 $S 130" "tr2 2 slt-dual-trip dual_build_v1 $DU 150"; do
  set -- $spec; K=$(echo $1 | tr a-z A-Z)
  echo "== $1 $(date -Is)"
  $CPY setup/run_native_line_pilot.py --lines $2 --schedule $3 --steady-local SLT-HFIX --build $O/$4 --input-bridge $BR --wall-seconds 7200 --output $O/${1}_v1 > $O/${1}_v1_stdout.txt 2>&1; echo "$1 pilot exit $?"
  reference ${1}_v1 CPSReplayHFix${K}v1 $5 $2 $6 && $VPY setup/audit_native_trip_slt.py --case $O/${1}_v1 --reference $O/${1}_v1_reference --output $O/${1}_audit_v1 --bool-init-all-switches > $O/${1}_audit_v1_stdout.txt 2>&1; echo "$1 reader exit $?"
done

# H1a / H1b / H2: driven high-level and thermal trips (plan H v2 programs), driven-trip reader.
for spec in "h1a high-a 7100" "h1b high-b 7100" "h2 thermal 6000"; do
  set -- $spec; K=$(echo $1 | tr a-z A-Z)
  echo "== $1 $(date -Is)"
  $CPY setup/run_native_trip_driver.py --program $2 --steady-local SLT-HFIX --build $O/single_build_v1 --input-bridge $BR --horizon $3 --tail 30 --wall-seconds 7200 --output $O/${1}_v1 > $O/${1}_v1_stdout.txt 2>&1; echo "$1 run exit $?"
  reference ${1}_v1 CPSReplayHFix${K}v1 $S 1 $(end_of ${1}_v1) && $VPY setup/audit_native_driven_trip.py --case $O/${1}_v1 --reference $O/${1}_v1_reference --output $O/${1}_audit_v1 > $O/${1}_audit_v1_stdout.txt 2>&1; echo "$1 reader exit $?"
done

# RQ1 / RQ2 / DC1: recipe, CIP and filling programmes (RQ1 v1, RQ2 v2 and DC1 v1 configurations), filling reader.
echo "== rq1 $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --steady-local SLT-HFIX --build $O/single_build_v1 --input-bridge $BR --line R1,CIP,R2@2 --horizon 7000 --tail 30 --wall-seconds 7200 --output $O/rq1_v1 > $O/rq1_v1_stdout.txt 2>&1; echo "rq1 run exit $?"
reference rq1_v1 CPSReplayHFixRQ1v1 $S 1 $(end_of rq1_v1) && $VPY setup/audit_native_line_filling.py --case $O/rq1_v1 --reference $O/rq1_v1_reference --output $O/rq1_audit_v1 > $O/rq1_audit_v1_stdout.txt 2>&1; echo "rq1 reader exit $?"
echo "== rq2 $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --purge --steady-local SLT-HFIX --build $O/dual_build_v1 --input-bridge $BR --line R1@2 --line R2@60 --horizon 5400 --tail 30 --wall-seconds 7200 --output $O/rq2_v1 > $O/rq2_v1_stdout.txt 2>&1; echo "rq2 run exit $?"
reference rq2_v1 CPSReplayHFixRQ2v1 $DU 2 $(end_of rq2_v1) && $VPY setup/audit_native_line_filling.py --case $O/rq2_v1 --reference $O/rq2_v1_reference --output $O/rq2_audit_v1 > $O/rq2_audit_v1_stdout.txt 2>&1; echo "rq2 reader exit $?"
echo "== dc1 $(date -Is)"
$CPY setup/run_native_recipe.py --cip --filling --purge --steady-local SLT-HFIX --build $O/dual_build_v1 --input-bridge $BR --line R1,CIP,R2@2 --line R2,CIP,R1@60 --horizon 7000 --tail 30 --wall-seconds 7200 --output $O/dc1_v1 > $O/dc1_v1_stdout.txt 2>&1; echo "dc1 run exit $?"
reference dc1_v1 CPSReplayHFixDC1v1 $DU 2 $(end_of dc1_v1) && $VPY setup/audit_native_line_filling.py --case $O/dc1_v1 --reference $O/dc1_v1_reference --output $O/dc1_audit_v1 > $O/dc1_audit_v1_stdout.txt 2>&1; echo "dc1 reader exit $?"
echo "== done $(date -Is)"

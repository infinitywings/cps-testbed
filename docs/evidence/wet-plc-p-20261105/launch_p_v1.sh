#!/bin/bash
# Preregistered plan P (docs/scenarios/WET_PLC_PHASE_20261105_EN.md): P1 differential replays, then P2 closed loops CL1/CL2
# with their replay references; one PLC runtime and one native owner at a time.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/wet_plc_p_20261105
B=$O/plc_build_v1
VPY=/opt/cps-modelica/venv/bin/python
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
R=outputs/native_requalify_slm2b_20261104
D=outputs/native_dualcip_slm2b_20261105
BRIDGE=outputs/wet_native_line_20261029/input_bridge_build_v4
echo "== P1 rq2v2 $(date -Is)"
$CPY setup/check_wet_plc_replay.py --case $R/rq2_run_v2 --build $B --output $O/p1_rq2v2_v1 > $O/p1_rq2v2_stdout_v1.txt 2>&1; echo "p1 rq2v2 exit $?"
echo "== P1 dc1 $(date -Is)"
$CPY setup/check_wet_plc_replay.py --case $D/dc1_run_v1 --build $B --output $O/p1_dc1_v1 > $O/p1_dc1_stdout_v1.txt 2>&1; echo "p1 dc1 exit $?"
cl() {  # name build horizon lines...
  local N=$1 BUILD=$2 H=$3; shift 3
  echo "== $N run $(date -Is)"
  $CPY setup/run_native_plc_recipe.py --purge --steady-local SLT --build $BUILD --input-bridge $BRIDGE --plc-build $B "$@" --horizon $H --tail 30 --wall-seconds 7200 --output $O/${N}_run_v1 > $O/${N}_run_stdout_v1.txt 2>&1; echo "$N run exit $?"
  echo "== $N replay $(date -Is)"
  $VPY setup/make_replay_reference.py --case $O/${N}_run_v1 --package CPSReplayP${N}v1 --plant CPSWetThermalSLMDual.DualFillingLineInputSLT --output $O/${N}_replay_source_v1/CPSReplayP${N}v1.mo > $O/${N}_replay_stdout_v1.txt 2>&1 || { echo "$N replay failed"; return 1; }
  local END=$($VPY -c "import json,math;r=json.load(open('$O/${N}_run_v1/result.json'));print(math.ceil((r.get('physical_endpoints') or {}).get('time_s') or r['last_observed_time_s']))")
  echo "== $N reference to ${END} s $(date -Is)"
  $VPY setup/build_native_io_bounded.py --profile replay-reference --replay-filling --replay-lines 2 --seconds $END --replay-source $O/${N}_replay_source_v1/CPSReplayP${N}v1.mo --replay-model CPSReplayP${N}v1.Reference --tolerance 1e-9 --wall-seconds 7200 --output $O/${N}_reference_v1 > $O/${N}_reference_stdout_v1.txt 2>&1; echo "$N reference exit $?"
}
cl cl1 $R/rq2_build_v1 5400 --line R1@2 --line R2@60
cl cl2 $D/dc1_build_v1 7000 --line R1,CIP,R2@2 --line R2,CIP,R1@60
echo "== done $(date -Is)"

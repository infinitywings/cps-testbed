#!/bin/bash
# Declared P1 v2 (docs/scenarios/WET_PLC_PHASE_20261105_EN.md): P1 v1's cases rerun with the record comparison revised
# to per-line order (reader defect in v1); same frozen PLC build and program.
cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS || exit 2
O=outputs/wet_plc_p_20261105
CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python
export PYTHONPATH=$PWD
echo "== P1 v2 rq2v2 $(date -Is)"
$CPY setup/check_wet_plc_replay.py --case outputs/native_requalify_slm2b_20261104/rq2_run_v2 --build $O/plc_build_v1 --output $O/p1_rq2v2_v2 > $O/p1_rq2v2_stdout_v2.txt 2>&1; echo "p1 rq2v2 v2 exit $?"
echo "== P1 v2 dc1 $(date -Is)"
$CPY setup/check_wet_plc_replay.py --case outputs/native_dualcip_slm2b_20261105/dc1_run_v1 --build $O/plc_build_v1 --output $O/p1_dc1_v2 > $O/p1_dc1_stdout_v2.txt 2>&1; echo "p1 dc1 v2 exit $?"
echo "== done $(date -Is)"

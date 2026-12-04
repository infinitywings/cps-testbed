#!/bin/bash
# Goal 2 M1 W3a (docs/scenarios/S1_W3A_RUNNER_CAMPAIGN_20261204_EN.md): campaign-horizon rebuild of the RQ-HFIX dual
# build for S1. Run inside the WSL distro CPS-OpenModelica-1.27.1 from the repository root. Identical to the dual_build_v1
# step of docs/evidence/rq-hfix-20261130/launch_rq_hfix_v1.sh except --campaign-horizon --seconds 18000 and the output.
cd "$(dirname "$0")/../../.." || exit 2
export PYTHONPATH=$PWD
VPY=/opt/cps-modelica/venv/bin/python
O=outputs/rq_hfix_20261204
mkdir -p $O
$VPY setup/build_native_io_bounded.py --profile filling-slt-hfix-dual-input --campaign-horizon --seconds 18000 \
  --tolerance 1e-9 --wall-seconds 1800 --output $O/dual_build_v2 > $O/dual_build_stdout_v2.txt 2>&1
echo "dual build v2 exit $?"

# Running experiments

Each experiment follows the same pattern:
- a plant build;
- a run;
- an offline replay reference of the run's consumed commands;
- an independent reader.

The exact commands of every qualified run are kept as `launch_*.sh` in
`docs/evidence/<plan>/`. These examples use the single filling line (run in the
distro, from the repository root):

```bash
VPY=/opt/cps-modelica/venv/bin/python; CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python; export PYTHONPATH=$PWD
O=outputs/my_run_20261109; BRIDGE=outputs/<bridge build>
# Plant: the adopted SLM-2b filling line
$VPY setup/build_native_io_bounded.py --profile filling-slt-line-input --seconds 7200 --tolerance 1e-9 --wall-seconds 1800 --output $O/build_v1
# Recipe R1, CIP, R2 with filling, Python controller
$CPY setup/run_native_recipe.py --cip --filling --steady-local SLT --build $O/build_v1 --input-bridge $BRIDGE \
  --line R1,CIP,R2@2 --horizon 7000 --tail 30 --wall-seconds 7200 --output $O/run_v1
```

- **Reference and reader.** `setup/make_replay_reference.py`, then
  `build_native_io_bounded.py --profile replay-reference`, then
  `setup/audit_native_line_filling.py`. See
  `docs/evidence/dualcip-slm2b-20261105/launch_dc1_v1.sh` for the full sequence.
- **The same plant under the IEC PLC.** Swap in `setup/run_native_plc_recipe.py
  --plc-build <plc build>`; see `docs/evidence/wet-plc-p-20261105/launch_p_v1.sh`.
- **Driven trips.** Run `setup/run_native_trip_driver.py --program high-a|high-b|thermal`;
  see `docs/evidence/high-trip-20261106/launch_h_v2.sh`.
- **Native dry cycle (Isaac).**
  - Command: `C:/cps-envs/robot-platform/tools/pixi.exe run --manifest-path
    C:/cps-envs/robot-platform/pixi.toml python sim/materialflow/native_robot_cycle.py ...`.
  - It requires the source-matched admission artifacts named in its report.
  - A full cycle takes about an hour of wall time.

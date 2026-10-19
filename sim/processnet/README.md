# Physical process backend

Actual OpenModelica/MSL circuits, FMI2 Model Exchange, dual recipe production, independent protection,
capability-scoped actions and normal/intervention campaigns. Base gate v2 passed with retained original
failures; consult its exact scope. The actual concentration module also passes its five-case frozen qualification.
The four-branch `FactoryNetwork` now integrates finite CIP and native ROS2/Isaac handling through a
persistent local process bridge. Its evidence is in `docs/scenarios/MODELICA_FACTORY_RESULTS.md`;
legacy `sim/plantwide` CIP/ROS2 qualifications remain separate.

The isolated WSL runtime is `CPS-OpenModelica-1.27.1`; see `configs/modelica/runtime.json` for pinned versions.
Inside the workspace on that distro:

```sh
/opt/cps-modelica/venv/bin/python setup/build_processnet.py \
  --model CPSProcess.IncompressibleCircuitNetwork --fmu-type me \
  --library-path /opt/cps-modelica/libraries_om/OpenModelica-ModelicaStandardLibrary-8df0769a9cee6ad04ddfff95faee64cd70f662ec \
  --output outputs/my_fmu
/opt/cps-modelica/venv/bin/python -m sim.processnet.run \
  --fmu outputs/my_fmu/ProcessNet.fmu --output outputs/my_campaign --seconds 7200
/opt/cps-modelica/venv/bin/python setup/qualify_processnet.py \
  --fmu outputs/my_fmu/ProcessNet.fmu --output outputs/my_qualification --workers 3
```

The v1 base driver deliberately retains its original unsafe-reset acceptance check and therefore reports
that check as failed. Complete the current gate with the stronger reset supplement and versioned audit;
the latter also checks every unchanged physical criterion, so other failures cannot be hidden:

```sh
/opt/cps-modelica/venv/bin/python setup/qualify_processnet_reset.py \
  --study outputs/my_qualification --output outputs/my_reset
/opt/cps-modelica/venv/bin/python setup/amend_processnet_gate.py \
  --study outputs/my_qualification --reset-study outputs/my_reset \
  --circuit-coarse outputs/my_qualification/circuits_liquid \
  --circuit-fine outputs/my_qualification/circuits_refinement --output outputs/my_base_gate
```

The current circuit helper holds its controller scan fixed. The retained original study's confounded
refinement and separate corrected reruns remain in the archived evidence. Use `my_base_gate/audit.json`
as the phase qualification prerequisite; inspect its `passed` field.

For the phase module, compile `CPSProcess.ConcentratingNetwork` and use `sim.processnet.run --phase`.
`--phase-off` keeps the same apparatus and initial state as a matched inactive control.
`setup/qualify_concentration.py` requires the passing base-gate artifact before starting its study.
Results: `docs/scenarios/MODELICA_BASE_RESULTS.md` and `docs/scenarios/CONCENTRATION_RESULTS.md`.
The retained phase audit v1 serialization failure is repaired reproducibly by
`setup/recheck_concentration_audit.py`; the thresholds and frozen data are unchanged.

For the combined factory, compile `CPSProcess.FactoryNetwork` with the same compiler/library settings,
then run in WSL (every output directory must be fresh):

```sh
/opt/cps-modelica/venv/bin/python -m sim.processnet.factory_run \
  --fmu outputs/my_factory_fmu/ProcessNet.fmu \
  --config configs/campaigns/factory_development_v1.json --output outputs/my_factory_pilot
/opt/cps-modelica/venv/bin/python setup/qualify_factory.py \
  --fmu outputs/my_factory_fmu/ProcessNet.fmu --output outputs/my_factory_study
/opt/cps-modelica/venv/bin/python setup/qualify_factory_recovery.py \
  --base-study outputs/my_factory_study --output outputs/my_factory_recovery
/opt/cps-modelica/venv/bin/python setup/qualify_factory_clock.py \
  --fmu outputs/my_factory_fmu/ProcessNet.fmu --output outputs/my_factory_clock
/opt/cps-modelica/venv/bin/python setup/audit_factory.py \
  --study outputs/my_factory_study --supplement outputs/my_factory_recovery \
  --clock outputs/my_factory_clock --output outputs/my_factory_gate.json
```

The original factory study intentionally retains the short outage that does not induce a clean timeout;
its original combined audit therefore fails the failure/retry requirements. The longer matched outage
provides that evidence. The separate clock pair fixes CIP scanning at 0.1 s, independently of physical
step, and proves the default path unchanged. Use the combined versioned audit, retaining every original
result. `factory_run` changes use `target/start/end/value` with optional `kind/id`; its configuration also
accepts `cip_options`, `cip_overrides`, process options, threat permissions and knowledge. These are
trusted evaluator configurations; this does not establish an OS sandbox or a whole-factory search adapter.

For actual native handling, set `fmu_linux` in `configs/robot/modelica_factory_v1.json` (and the recovery
configuration) to the desired Linux FMU path. From Windows, with the installed isolated robot runtime:

```powershell
.venv/Scripts/python.exe setup/run_robotcell.py --task plantwide `
  --plant-config configs/robot/modelica_factory_v1.json --output outputs/my_native
.venv/Scripts/python.exe setup/run_robotcell.py --task plantwide --fault infeed_stopped `
  --plant-config configs/robot/modelica_factory_recovery_v1.json --output outputs/my_native_recovery
```

Run one Isaac instance at a time. `setup/factory_robot_control.py` runs in WSL and accepts `--native`,
`--output`, and optionally `--config` to prepare an independent prefix concurrently. It waits for the
native final horizon and holds the first payload without delivery. `setup/audit_factory_robot.py` compares
full prefixes, physical states, transactions, oracles, clock bounds and production effects. Separate
`setup/audit_factory_ledger.py` reconstructs process inventory and energy from saved records.
The repair explicitly wakes the existing PhysX body after restoring conveyor contact velocity; the
original failed repair and its isolated reproduction remain in the evidence.

Output directories must be new. `--campaign path.json` specifies operator/fault/attack intervals, profile
observations/actions, independent knowledge and normal recipe/demand/stop options. Unauthorized attack
points are rejected before execution. `--counterfactual` removes attack/fault intervals but preserves
operator changes and normal workload. Labels use matched views and physical/production recovery dwells;
they are evaluator output, not attacker input. No Random/GA/Qwen comparison on this backend is claimed.

The source uses engineering assumptions. Single-phase liquid agreement with IF97 has been measured over
the recorded development characterization only; no acoustic, boiling or real-chemical-mixture fidelity
is implied. See `docs/scenarios/MODELICA_PROCESS_CONTRACT.md` for state ownership and failure history.

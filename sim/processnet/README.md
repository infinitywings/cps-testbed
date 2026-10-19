# Physical process backend

Actual OpenModelica/MSL circuits, FMI2 Model Exchange, dual recipe production, independent protection,
capability-scoped actions and normal/intervention campaigns. Base gate v2 passed with retained original
failures; consult its exact scope. The actual concentration module also passes its five-case frozen qualification.
Existing CIP/ROS2 evidence remains separate.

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

Output directories must be new. `--campaign path.json` specifies operator/fault/attack intervals, profile
observations/actions, independent knowledge and normal recipe/demand/stop options. Unauthorized attack
points are rejected before execution. `--counterfactual` removes attack/fault intervals but preserves
operator changes and normal workload. Labels use matched views and physical/production recovery dwells;
they are evaluator output, not attacker input. No Random/GA/Qwen comparison on this backend is claimed.

The source uses engineering assumptions. Single-phase liquid agreement with IF97 has been measured over
the recorded development characterization only; no acoustic, boiling or real-chemical-mixture fidelity
is implied. See `docs/scenarios/MODELICA_PROCESS_CONTRACT.md` for state ownership and failure history.

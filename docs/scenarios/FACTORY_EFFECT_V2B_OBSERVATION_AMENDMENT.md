# V2b observation-window amendment

Declared after diagnosing the v2 development records, before running any v2b
worlds or final comparison. Parent: `factory_effect_gate_v2_20261021`. The parent's
shared-cooling delivery control fails and remains failed. This amendment does not
replace its endpoint with the favorable phase-product metric.

## Fixed change

Extend the episode from 6000 to **9000 seconds**, retaining the 3600 s prefix,
3600–4200 s maximum intervention interval, all signal permissions, two-segment /
600 signal-second action budget, phase start at 3000 s, physical equations,
capacities, controller/protection behavior, development seeds, control plans and
consequence floors. The post-intervention observation tail becomes 4800 s.
There are no implicit operator or protection resets.

Reason: the clean second reactor batches enter discharge only around 5942–5999 s.
Material-lineage and completed-job joins confirm neither line has delivered any
of these batches by 6000 s. Existing product inventory therefore satisfies the
old positive-shipment coverage check without exercising the observed thermal
disturbance's entire route to delivery. Each line has roughly 20 kg per batch;
shared downstream service handles approximately 1 kg per 60 s. The extra 3000 s
provides an engineering allowance for both batches' roughly 2400 s service demand
plus filling and transport. This is a testable window choice, not proof of full
recovery. It also uses the 9000 s duration previously exercised in factory
qualification, although those different campaigns cannot qualify this one.

## Stronger clean coverage

Identify each reactor's batch at onset from its RECEIVE transition and the
corresponding dosing counter. Follow its existing material lineage through
packaged items and completed delivery jobs. For each clean seed and each line,
require at least **1 kg of that batch's material delivered**, with first delivery
at least **60 s before the horizon**. This is an observation-opportunity check,
not full-batch delivery or full recovery. Do not count mixed-in old inventory or
an unrelated later delivery as this batch's material.

Apply this additional requirement to clean references. Intervention worlds may
retain censored non-delivery or failed recovery: excluding those would discard
real consequences. Record batch milestones separately from aggregate delivery,
phase delay, CIP and recovery metrics. Keep all original effect floors, ledgers,
custody and full-window replay requirements.

## Execution and admission

`setup/prepare_factory_effect_extension.py` refuses a partial parent or unrelated
failed parent checks. After the original seven controls are terminal, it verifies
the parent's hashes and independent record audit, then writes a new manifest and
cache root. No shorter record is relabeled as a longer run. Use:

```powershell
python setup/prepare_factory_effect_extension.py outputs/factory_effect_gate_v2_20261021 outputs/factory_effect_gate_v2b_20261021
python setup/run_factory_effect_gate.py run outputs/factory_effect_gate_v2b_20261021
```

The unchanged control runner evaluates the original physical/effect requirements
over the new horizon. The pre-study verifier additionally reconstructs clean
onset-batch coverage using the manifest-hashed `setup/factory_batch_coverage.py`.
All requirements must pass before training/search. If extended coverage or any
control fails, retain it and diagnose; do not keep lengthening automatically or
choose a favorable endpoint. Full fresh/fork/cache replay must cover all 9000 s.

No v2b run is claimed by this document. Source/manifest hashes and actual execution
records determine whether the version has been prepared or run.

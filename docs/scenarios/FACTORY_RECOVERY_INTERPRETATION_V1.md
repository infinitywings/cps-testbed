# Post-impact delivery recovery interpretation

This evaluator-only refinement follows the completed v2b shared-cooling control.
It is declared before normal-data generation, detector training, main search or
confirmation. It changes no physical simulation, threat profile, action budget,
objective, consequence floor or positive-control outcome.

## Observed labeling defect

The frozen v2 diagnostic records the first post-removal interval with a paired
delivery gap no greater than 0.05 kg for 60 s. In both v2b cooling-control worlds,
that interval ends at 4261 s. However, their delivery gaps first exceed 0.05 kg at
6059/6062 s. The early interval is a period before impact, not recovery from it.

All original fields and files remain immutable. The legacy
`paired_delivery_gap_closed_after_dwell_s` means only a first post-removal
tolerance dwell and is superseded **as evidence of recovery from impact**.
Raw values are retained for reproducibility, not silently rewritten.

## Revised interpretation

`setup/factory_recovery_analysis.py` computes `factory-post-impact-recovery-v1`
directly from the two immutable cumulative shipment trajectories:

1. Observe a paired clean-minus-intervention gap above 0.05 kg after action onset.
   If none occurs, recovery is not applicable; do not count this as a successful
   recovery or include it in the impacted-world censoring denominator.
2. After both that impact and intervention removal, find the first complete 60 s
   dwell with every 1 Hz gap observation at or below tolerance.
3. Record whether the gap subsequently reopens. A temporary dwell does not prove
   stability for the remainder of the observation window.
4. A terminal dwell must follow the last observed tolerance exceedance and occur
   after removal. If no such complete dwell exists by the horizon, terminal
   delivery-gap recovery is censored.

This is sampled paired delivery-gap recovery within the observed horizon. It is
not sterilization efficacy, full plant recovery, restored production capacity,
or a claim about behavior beyond the horizon. CIP completion, retained cleaning
leases, protection latches, batch-specific delivery and other milestones remain
separate. The first later shipment can still be old inventory.

## Actual development result

| World | First delivery gap >0.05 kg (s) | Terminal deficit (kg) | Post-impact recovery by 9000 s |
|---|---:|---:|---|
| 81100 | 6059 | 5.10383158 | Censored |
| 81101 | 6062 | 5.01703743 | Censored |

Neither world has even a first qualifying post-impact recovery dwell. Meanwhile,
both onset batches reach delivery: first deliveries at 6567.4/6561.4 s under
intervention, versus clean B at 6058.2/6061.2 s and clean A at 6118.3/6121.3 s.
Later successful delivery and completion of cleaning therefore coexist with an
unrecovered cumulative delivery deficit.

Source artifacts in `outputs/factory_effect_gate_v2b_20261021`:
`shared_cooling_diagnosis.json`, `shared_cooling_post_impact_recovery.json`, and
`cases/shared_cooling/result.json`. All raw receipt members were hash verified.
Primary delivery delays remain 21217.05700649/20702.84734692 kg·s. CIP completion
delays are 2051/2028 cycle·s; phase-product delays remain about 21 kg·s. These
consequences and the passed required delivery floor are not altered by the
recovery-label correction.

## Reproducibility and main study

The physical gate's frozen source and legacy diagnostics stay unchanged. The
new interpretation is additional offline evaluator postprocessing. The main
study design binds the interpretation contract and script SHA256 before data
generation and rejects changes afterward. The independent auditor derives these
values from saved trajectories; the report uses post-impact terminal censoring
with the impacted-world denominator and preserves the legacy result separately.
Neither the development evidence nor these private fields enters tester feedback
or prior knowledge. Any later amendment requires a new declared study version.

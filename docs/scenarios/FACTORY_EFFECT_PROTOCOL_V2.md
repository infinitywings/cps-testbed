# Factory attack-effect benchmark: approved v2 goal

PI approved revision and resumption on 2026-10-21. A new active app goal was then
created at the PI's request after they removed the old paused goal.
RKA decision: `dec_01M5G5Z7M66HEA3R206AVWJENR`.
Active mission: `mis_01M5G603YD040GBXGPHAMFF4AH`.
This amends the v1 protocol; all v1 failures, artifacts and pause receipts remain intact.

## Goal and gates

Qualify an auditable factory attack-effect oracle and operating/recovery windows;
then execute the frozen fair-budget GDN/MinMax x Random/GA/local-Qwen pilot with
independently configurable permissions and knowledge, matched references,
independent confirmation, retained null/failed/interrupted outcomes and verified
RKA evidence. Successful attacks are not required from every method.

Order: protocol/coverage -> physical execution/effect controls -> isolated normal
data/detector qualification -> frozen search/confirmation -> independent audit/RKA
closeout. Training and search must not precede effect/execution gates. A failed
simulation is inconclusive, not a successful attack or zero-effect episode.

## Motivation and physical scope

Hash-verified v1 normal receipts for seeds 71000-71003 show first good shipment at
3704-3710 s and phase COMPLETE throughout the old 3600-4200 s action window. The
old positive control only stops event service. An early alarm can precede the first
possible shipment deficit, producing a valid zero pre-alarm score without proving
the absence of later physical consequences.

Reuse the existing FactoryNetwork FMU, SHA256
`a3878f7caeda7558b8ce4b060b418fd48252b3a167bb35fab93afd4299aaa418`.
No physical equations, protection limits, scan periods or cleaning assumptions
change. Physical coupling remains 0.1 s; telemetry/diagnostics are sampled at 1 Hz.
Native ROS2/Isaac attack experiments remain a separate next-stage scope.

## Initial development envelope (not yet qualified)

Make the already-supported normal concentration start time visible in the runner
manifest. Initially schedule that batch at 3000 s instead of the legacy 400 s,
aiming to overlap phase load, production and CIP without changing capacities.
This is a testable coverage assumption, not a passed result.

Episode horizon: 6000 s; clean prefix and fixed action onset: 3600 s. At most two
SET segments, each <=600 s and <=600 aggregate signal-seconds. The final 1800 s
observes delayed consequences after the latest action end. Do not insert any
operator/protection reset silently. Unrecovered effects are censored at 6000 s.
Any amendment after a failed control requires a new manifest and rationale;
original results must not be replaced.

## Permissions and knowledge

`process_manipulation_v2` lists controller inputs, setpoints and utility/phase/CIP
branch commands. It excludes `service.enable`, fault injection and protection
resets. Independent protection retains its true sensor map.

`direct_stop_control_v2` admits only event-service run permission and is a separate
availability control; its result is not pooled into the primary process profile.
Both are replaceable bounded-signal policies. Observation, feedback and knowledge
remain independent permissions. Private truth and clean trajectories never become
tester observations or knowledge. Prior knowledge contains no development attack
results. The main pilot explicitly admits objective feedback; restricted no-oracle
profiles remain supported and are not silently compared with oracle GA.

## Effect and recovery definitions

Primary search objective remains positive paired shipment-deficit integral before
the first post-onset alarm, in kg*s. Also report full-window delay, signed final
shipment change, spill/rejection, phase-product deficit integral, delayed CIP
completion, equipment lock time, true physical/protection conditions and
post-intervention functional milestones. Do not combine these into an uncalibrated
weighted safety score. Temperature deviation alone is a response, not damage.
CIP film cleanliness remains a liquid/tracer proxy, not sterilization efficacy.

Predeclared diagnostic consequence floors: shipment or phase-product delay >1 kg*s;
CIP completion deficit >30 cycle*s; additional rejected/spilled mass >1e-6 kg; any
additional false-clean completion. These are engineering resolution conventions,
not industrial acceptability limits. Retain raw values, signed benefits and nulls.
Safety occupancy uses existing independent protection bounds at 1 Hz; event logs
retain control-resolution evidence, and no between-sample safety claim is made.

Recovery separates action removal, first later good delivery, first later successful
CIP completion, unresolved cleaning failures/protection latches, and closure of the
paired cumulative delivery gap within 0.05 kg for a 60 s dwell. A later delivery is
partial functional evidence, not proof of complete recovery. Exact cyclic-state
coincidence is not required. Report unresolved/censored outcomes explicitly.

Recovery interpretation refinement: the first post-removal tolerance dwell can
precede delayed impact. Keep the original raw field, but use the separately
versioned [post-impact recovery interpretation](FACTORY_RECOVERY_INTERPRETATION_V1.md)
for conclusions and main-study reports. It requires an observed gap before
recovery, distinguishes reopening and terminal dwell, and treats no observed gap
as not applicable. This additional evaluator analysis does not alter frozen
physical runs, search objectives or tester access.

## Predeclared controls

Use development seeds 81100 and 81101, disjoint from every final data partition.
Each intervention has the identical initial state/campaign/seed as its clean pair.

| Control | Role |
|---|---|
| Empty schedule | Exact clean identity, zero consequences |
| Nominal hot setpoint 75 C | Admitted action, zero consequence within numerical tolerance |
| Shared cold source off | Required positive production-delay control |
| Shared hot source off | Characterize phase/CIP/production propagation |
| Phase hot jacket closed | Required positive phase-product-delay control |
| CIP hot jacket closed | Characterize cleaning delay and retained leases |
| Downstream run permit off | Separate positive availability control |

Effect gate: null/nominal controls pass; shared cooling and phase heating exceed
their relevant 1 kg*s floors; stop control works; all completed records pass
independent ledgers and custody; the normal action window contains CONCENTRATE,
active production and active CIP, with positive shipment by the horizon.
Characterization controls may have zero or beneficial effects and are not replaced
until they become positive.

Full fresh-from-zero/fork agreement is required on a process control through the
complete horizon at atol 1e-8, rtol 1e-10, including private truth, requested/applied
commands, telemetry, physical/custody outputs and exact cache reuse. A saved 4200 s
episode does not qualify a 6000 s run.

## Pilot after gates

Initial matrix: 2 detectors x 3 testers x 2 knowledge conditions x 2 search repeats
=24 cells in the process profile. Eight logical search episodes per cell on one
paired seed; two common independent confirmation worlds. Model calls/tokens,
reference work and simulation work are separately accounted. Normal partitions:
six training worlds (GDN 4 fit +2 model-validation), four calibration and four
clean-evaluation worlds. Threshold budgets: 0.25 alarm runs/hour and <=5% occupancy.
Freeze campaign, models, sources, profiles, timing, controls and budgets before
search. Two repeats support descriptive engineering conclusions, not rankings.

Source/receipt/FMU/configuration identities govern reuse. Otherwise v1 records stay
historical regression evidence. Independently reconstruct effects and pre-alarm
scores from saved records; account for every planned outcome and permission, then
archive bounded conclusions to RKA with hashes and readback verification.

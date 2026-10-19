# Modelica base qualification — 2026-10-19

**Base gate v2 passed.** The original v1 gate failed and remains unchanged. The revision adds stronger
reset evidence and corrects a confounded refinement protocol without relaxing the physical or convergence
tolerances. Phase change is the next stage, not a result of this report.

## Actual implementation and scope

OpenModelica1.27.1, maintained MSL4.1.0 commit8df0769a9cee6ad04ddfff95faee64cd70f662ec, FMI2 Model Exchange,
FMPy0.3.32/CVODE. The isolated WSL runtime runs actual finite supply/utility reservoirs, nonlinear pump,
valve and pipe flow, actuator dynamics, and jacket-fluid/wall heat storage. The qualified production model
uses MSL constant-property liquid water; the IF97 model is a separately executed property reference.
Both recipe lines and finite event-service downstream are integrated through cumulative mass/energy ports.
Source heat, cooling, pump work, atmospheric work and vessel port mechanical terms are independently counted.

This is engineering qualification of a simulation. It is not empirical calibration, water-hammer or acoustic
qualification, real-mixture chemistry, or transfer of the earlier CIP/native ROS2/Isaac qualification.
Those components remain available on their earlier backend.

## Frozen experiments

`outputs/processnet_base_qualification_v1` contains copied source/configuration, compiled-source provenance,
FMU hashes, six whole-plant runs totaling10h, and two circuit runs. Run-level conservation, inventory,
custody and declared normal-domain/coverage checks pass.

| Campaign | Duration | Good shipped mass | Rejected mass |
|---|---:|---:|---:|
| Dual mixed-recipe nominal |7200s|79.3279kg|0kg|
| Half communication step |3600s|19.1012kg|0kg|
| R2, staggered start, benign hot setpoint trim |7200s|70.3256kg|0kg|
| Planned downstream pause/restart |9000s|79.3513kg|0kg|
| Shared heat source interrupted350–1200s |7200s|66.2746kg|0kg|
| Controller-level spoof, independent protection |1800s|0kg|0kg|

Normal7200s maximum sampled mass residual2.27e-11kg and energy residual0.00686J. The largest sampled
energy residual among these runs is0.00741J. Product custody is unique and delivery chronologies are valid.
These tiny numerical residuals do not estimate model error.

The half-step production comparison changes good output at3600s by0.001087kg. Both lines' first-cycle
state transitions differ by at most0.2s, below the predeclared2s limit. This qualifies the tested first cycle,
not arbitrary fine attack timing across all later cycles. Later cycle drift remains a separate measurement.

Opening the second water branch in the circuit campaign reduces first-branch flow21.34% and header
pressure37.85%. The shared heat-source interruption increases B's first heating interval from652.0s to
1426.6s:774.6s delay. Its matched prefix is identical, maximum hot-resource temperature difference30.09K,
and maximum good-product shortfall13.07kg. No separately defined physical safety violation is observed.

The planned downstream pause prevents deliveries3600–5400s, increases queue occupancy by up to8 items
against its matched control, and resumes delivery at5421.3s. Its pre-pause physical prefix is identical.
This demonstrates downstream queue/service feedback; it does not transfer the native-robot timing evidence.

## Causal/recovery and protection records

The source-loss labels distinguish cause application350s, removal1200s, first observable temperature
effect360s, resource recovery1409s and delivery-function recovery3381s. Visibility uses the released
observation projection; oracle and quality fields are not automatically attacker observations.
The last recovery field is named `production_recovered` in v1 data and means at least1kg of recent good
deliveries in a600s window plus a120s healthy dwell. **It does not establish restored nominal throughput
or clearance of accumulated backlog.** Resource recovery has its own60s dwell. Censored flags are retained.

The high-level safety channel remains independent of the spoofed control PV. The original reset attempt
at900s is correctly rejected with actual level1.353787m above the1.35m high limit. The original audit had
incorrectly expected acceptance. The positive supplement meters1.79537kg through the explicit third-branch
sink, retains the latch until reset, and records acceptance exactly at900.0s after the true level clears.

The intermediate v2 supplement missed this one-scan acceptance pulse in1Hz snapshots. V3 adds scan-time
`protection_action` events and verifies both negative and positive cases. V2's failed audit remains preserved.
Per-branch and protection capabilities are independently configurable; fractional Boolean reset actions
are rejected. Fourteen processnet contract tests pass; the earlier combined suite had24 passes before
the two additional profile tests.

## Refinement correction and gate provenance

V1 also failed its1g inventory-difference criterion with64.39g difference. The circuit script unintentionally
changed the refill-controller sampling period together with the communication step. The corrected study
holds control sampling at0.2s and logs identical command histories for0.2/0.1s physics steps. It obtains
maximum mass difference8.17e-8kg and temperature difference3.64e-8K under the unchanged criteria.

Evidence is in `outputs/processnet_circuit_refinement_v2_coarse`, `_fine`,
`outputs/processnet_reset_qualification_v3`, and `outputs/processnet_base_gate_v2/audit.json`.
The gate checks all original run audits and unchanged mechanisms, the stricter reset checks, matching
compiled physics, limited declared interface/logging changes, and the planned-pause matched effect/recovery.
Original v1 results are not overwritten or described as passing.

## Property-reference comparison and retained limitations

The original matched720s IF97/liquid characterization measured max reservoir-temperature difference
0.03746K, peak-normalized flow difference2.0434%, cumulative exchanged-heat difference0.18751%, with
wall70.51s versus4.926s. A second1020s fixed physical preparation/load sequence reaches hot81.80°C and
cold15.07°C; it measures max temperature difference0.04870K, peak-normalized flow difference2.3756%,
pressure difference2.5075%, and final cumulative heat difference0.23046%; runtime87.19s versus6.373s.
Agreement applies to these recorded paths, not every possible operating point.

Direct IF97 initialization at hot82°C/cold15°C failed, including a recompiled and a primed attempt. These
remain preserved. The successful extended sequence reaches its states by recorded physical preparation
from the original valid initialization; it does not establish arbitrary IF97 startup support.

Other retained failures include generic/modified MSL HeatingSystem initialization, CS dummy-output-derivative
failures, the first ME scheduled-event floating-time failure, and an initial3600s plant run with no shipments
because the legacy temperature gains caused long out-of-band HOLD. Retuned gains are explicit and were
frozen before qualification. The actual ME fixture subsequently passes analytic accuracy, input/time/state
events and exact reset replay. No failed result is removed from the evidence archive.

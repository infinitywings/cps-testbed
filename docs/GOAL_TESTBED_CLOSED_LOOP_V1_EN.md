# Whole Testbed Closed Loop Goal

26 October 2026, America/New_York. PI-directed objective revision.

The primary outcome is a complete, physically plausible and auditable testbed. Detector training and attack-strategy comparison are downstream uses of a qualified plant. They cannot substitute for qualification of the plant itself.

Required system scope includes both production lines, shared supply/hot/cold utilities, concentration/condensation, CIP/return/waste, continuous container filling/closure/checking, the robot's justified task and supported good/reject receiving/export. The concentration product role may be revised; the current R3 proposal is not a fixed requirement, and the phase processes remain part of the whole-testbed scope.

## Goal text

Implement and qualify a complete, physically plausible whole-factory CPS testbed using OpenModelica, Isaac Sim, replaceable open-source PLC/control adapters and ROS2. Completion means the entire production process runs as one causal material/control/clock loop, from finite liquid and dry-material ingress through dual-line preparation, thermal treatment and cooling, physical container filling and closure, meaningful robot loading/inspection or packing, and supported good/reject receiving and final export; shared utilities, CIP/waste and any claimed concentration route must have justified physical roles, finite inventories and repeat/recovery sequences.

First resolve the material-chain review gaps: supported external receiving docks, a defensible container/gripper/closure load path, distinct station and robot tasks, complete event-derived cycle times, and receiver-slot reservations that survive message expiry once transfer begins. Treat 1 kg packages, 40/50 kg/h demand and the proposed R3 route as unqualified candidates, revising them when process rationale or capacity requires.

Require persistent body/lid identities and actual motion at every internal handoff, no internal product spawning or pose resets, conservative liquid/species/declared-energy and dry-part accounting including pipe hold-up/spill/valve tails, explicit sensing/control/protection and simulation-clock boundaries, and configurable independent observation/action/knowledge permissions.

Freeze measurable acceptance criteria before qualification. Demonstrate sustained dual-line production over repeated complete production/changeover/CIP cycles, a physically supported robot and packaging loop, resource/queue backpressure, and fault/recovery cases including no-container fill, bad closure, jam/drop, false readiness, lost receipt and full receivers. Verify numerical convergence/reference consistency, physical parameter plausibility and independent custody/ledger reconstruction; preserve null effects, original failures and censored recovery.

Deliver auditable native normal/abnormal recordings, an English report and walkthrough, versioned code/configuration and hash-verified RKA provenance. A diagram, static check, isolated component demo, two-delivery recording or event-service result alone cannot complete this goal. Keep testbed/controller/detector/threat/knowledge modules replaceable, but defer detector training and Random/GA/Qwen comparison until whole-testbed qualification; never pool service/native or changed-physics evidence without qualified equivalence.

## Completion gates

| Gate | Required result | Evidence required to pass |
|---|---|---|
| G0 Process rationale and revised design | Every claimed procedure has a production purpose, typed inlet/outlet, finite source/receiver and realistic control/physical boundary. Resolve the second-review gaps before design freeze. | Reviewed process graph/P&ID, station-purpose table, endpoint/support/clearance drawings, gripper/load-path choice, event-level cycle chart and explicit reservation/timeout semantics. |
| G1 Wet material and energy loop | Finite source stocks connect to blend/treatment/cooling/buffer/filling, and concentration/condensation/CIP/return/waste paths transfer actual material/energy with compatible species and operating domains. | Metered transfer records, pipe/pump/film inventories, independent balances, property/reference checks, parameter provenance/sensitivity and numerical/event-step checks. |
| G2 Continuous discrete material loop | The same body travels from external empty-container ingress through filling, closure, checking, robot handling and supported receiving/export. Every lid has a source and identity. | Uninterrupted native trajectories/contact/occupancy evidence, body/lid IDs, measured fill transfers, actual grip/lift/release and supported external receiving handoff. No internal spawning, teleporting or reconstruction. |
| G3 Closed control and clock loop | Sensors drive actual process/packaging/robot commands through declared controllers and independent protections on one causal time base. | Signal/layer maps, PLC/ROS2/bridge transaction traces, clock alignment, command-to-physical-response witnesses, restart/epoch handling and bounded interlock behavior. |
| G4 Sustained normal operation and capacity | Both lines operate with shared utilities and the full packaging/robot/receiver path across at least two complete production cycles per line and required clean/changeover/restart cycles. Claimed phase production repeats without state reset. | Predeclared campaigns spanning startup, staggered/overlapping resource use, recipe changes, CIP and planned stops; stable feasible demand, measured stage times, actual capacity and backlog/stock trajectories. No orders or inventory removed to make a campaign finish. |
| G5 Coupling, faults and recovery | Shared-resource constraints and downstream congestion propagate causally; protections can absorb disturbances; failures have actual destinations and controlled recovery. | Matched references and full timestamped paths for receiver blockage, utility/CIP interruption, no-container fill, bad closure, jam/drop, wrong/false ready, lost receipt and full reject/waste stocks. Preserve nulls, unresolved outcomes and horizon censoring. |
| G6 Usable and replaceable interfaces | Testbed, controller/protocol, detector, objective/evaluator, threat profile and knowledge are explicit modules; observation/action/knowledge privileges remain separate. | Versioned contracts/configs, independent evaluator truth, no hidden-oracle control repair, handling-unit and stage/queue/receiver semantics for any replacement backend. Demonstrated equivalence only within its tested scope. |
| G7 Reproducible whole-testbed evidence | Deliver the actual qualified system, not only a design or media explanation. | Frozen code/config/dependency identities, reproducible run commands, normal and abnormal native recordings, English walkthrough/report, source-to-receiver attack-surface witnesses where included, independent raw-data audit and RKA hash/readback verification. |

Gates G0–G3 precede sustained whole-plant qualification. All G0–G7 gates must pass before fresh detector training or attack comparisons. Modularization and evidence custody continue throughout. Goal completion requires every required component/campaign/outcome to be accounted for. A failed or interrupted numerical run is inconclusive, not a successful or zero-effect physical attack.

## Known design issues that must be resolved

1. **External support:** the current receiving conveyor ends at y = 2.55 m, but a 0.12 m long body needs its center beyond approximately y = 2.61 m for full export. Define a supported external receiving dock/transfer; marker crossing alone is insufficient.
2. **Load path:** lifting the 1.10 kg assembly through its lid depends on an unqualified closure. Select a justified body/rigid-feature grip or validate the complete lid/closure/gripper load path, deformation and release behavior.
3. **Station purpose:** distinguish pre-robot checking from the robot-loaded station's required task. Define an actual inspection/processing/packing outcome rather than an otherwise redundant dwell or second weight reading.
4. **Timing:** the 0.60 m filler section at 0.04 m/s takes 15 s to traverse; the provisional 5 s index/settle allowance is not a complete cycle. Derive stage occupancy and overlapping movements before assigning capacity.
5. **Concentration role:** the R3 proposal is a candidate route with a low-rate campaign, not proof of a production rationale or repeated phase capability. Establish compatible material, receiver, cooling, replenishment and cleaning behavior before counting the module as integrated.
6. **Reservation lifetime:** message freshness TTL and receiver capacity reservation are different. Once movement begins, a timeout cannot free or duplicate the material's reserved destination without explicit reconciliation/recovery.

## Physical reasonableness

Mass/species/dry-part conservation is necessary but not sufficient. Coefficients, units, volumes, pressure/temperature/property domains, pump/valve characteristics, support/contact geometry, friction, inertia and load paths must be compatible with their declared operating envelope. Use independent analytical/property/component references and sensitivity/convergence checks for quantities that determine the conclusions. A numerical ledger does not establish empirical plant accuracy.

Maintain a clear boundary between system-level fluid/thermal models, local rigid contact, measurement models, controllers and trusted evaluator truth. The process-energy audit must state included stores/work/heat and excluded robot electrical/contact terms. Unmodeled mechanisms must not silently determine scored outcomes or be presented as validated physics. No requirement for full liquid CFD is introduced merely to obtain visible continuity.

Nominal demand, package size, gripper settings and the 40/50 kg/h candidates remain adjustable until justified and frozen before qualification. Capacity must follow feasible physical/control cycles; parameters cannot be tuned after attack results to manufacture difficulty or make a strategy win.

## Evidence and experiment policy

Preserve all earlier code identities, failed/interrupted runs, null effects and bounded native evidence. New physics/control/campaign versions receive new data identities. Event-service results do not certify native contacts or whole-plant sustained robot production, and changed versions are not pooled automatically.

Normal engineering qualification and fault/recovery validation are required work under the revised target. Large detector/search matrices remain deferred until those gates pass. The previous attack-benchmark mission remains a downstream dependency, not a prerequisite or completion surrogate for the physical testbed.

## Current application state

The user cleared the previous paused Goal after its objective and RKA mission were snapshotted. The replacement Codex Goal has been created and verified active with the exact text in `outputs/testbed_goal_revision_20261026/replacement_goal_objective.txt`; its creation receipt is `outputs/testbed_goal_revision_20261026/app_goal_created.json`. The previous Goal was not marked complete. All physical completion gates remain pending, and no runtime experiment was launched during this objective revision.

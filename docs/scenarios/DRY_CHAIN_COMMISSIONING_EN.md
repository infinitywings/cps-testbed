# Connected Empty-Container Commissioning

26 October 2026, America/New_York. Component work under the active whole-testbed Goal. All G0–G7 gates remain incomplete.

## Purpose and physical boundary

The first implementation task is to make every conveyor discharge feed the next procedure. [Material-chain v2](MATERIAL_CHAIN_V2_EN.md) supplies the candidate geometry. The new commissioning fixture creates eighteen hollow, empty 0.09 kg container bodies at reset on declared external staging supports, nine per line. Each body retains its identity and collision geometry throughout the run. Internal handoffs apply belt contact motion; they do not create actors or assign payload poses, velocities or masses.

Each line has this connected route:

```
external staging -> EXT -> IN -> FILL -> CAP -> WEIGH -> ACC1 -> ACC2 -> PICK
```

FILL, CAP and WEIGH are station names. In this fixture they perform explicitly declared dry holds of 1, 1 and 0.5 seconds. No liquid, lid, closure actuator or product weighing is simulated. PICK retains the arriving body against the candidate index/retainer arrangement. Robot removal is intentionally absent in this commissioning case so that finite downstream occupancy propagates upstream. The finite staging queue compresses until all seven main stations in each line are occupied and the remaining four bodies stay outside the factory.

The belts use native Isaac Sim 6.2 / PhysX CPU rigid-body contact, with explicit world-space surface velocity. Conveyor geometry can therefore have different authored lengths without multiplying the commanded SI speed by that scale. Drive speed ramps at 0.10 m/s²; candidate speeds are 0.04 m/s upstream of closure and 0.08 m/s afterward. These empty-body values do not qualify filled-container handling or spill resistance.

## Online control and independent observation

[dry_chain.py](../../sim/materialflow/dry_chain.py) is a Python commissioning controller. It has no Isaac actor, physics engine or physical-custody handle. Its typed input contains zone occupancy/tag IDs, full-body receiving indication, approach-marker indication, seated/stopped indications, belt encoder displacement/speed and receiver availability. The native adapter implements ideal geometric tagged scanners and a support indication. This is a declared ideal instrument model, not camera perception or a validated industrial sensor implementation.

An approach marker plus belt encoder displacement estimates remaining travel. Drive braking and the nest/stopped indications index the body. Receiver readiness and an empty slot permit a reservation; only then does the source release. In-transit timeout retains the item/slot obligation. A local receiver can stop the body even while its acknowledgement is delayed. Sequenced duplicate receiving requests replay one cached result rather than applying the transition twice.

Separately, the native observer reads poses, quaternions, reconstructed body bounds and filter-specific contact forces. It records departure/arrival witnesses and physical custody. This audit cannot drive the belts or correct controller belief. An admitted false instrument report could fool the commissioning controller; the trusted evaluator does not secretly repair it.

Physics advances at 1/60 second and the controller scans every 0.1 second. This is an in-process fixed-step commissioning boundary. External PLC scans, ROS2 transport, restart reconciliation and coupled OpenModelica timing are not established by this fixture.

## Predeclared cases and saved evidence

[dry_chain_commissioning_v1.json](../../configs/design/dry_chain_commissioning_v1.json) records the cases before native execution. Each run has a 360 second simulation bound and 600 second wall bound.

| Case | Only intended change | Required component behavior |
|---|---|---|
| nominal | None | The same first body traverses every main station; all fourteen main slots fill and remain stable for one second. |
| late_receipt | Delay the first IN_A → FILL_A receiving message by five seconds | Physical arrival precedes control confirmation; timeout retains the reservation and the late receipt resolves it. |
| receiver_block | CAP_A available input is false until simulation time 90 s | FILL_A waits before releasing; B progresses independently; A resumes after availability returns. |

Every run saves source/configuration snapshots and SHA-256 identities before Kit starts, a compressed 0.1 second trace, event/protocol logs, native geometry and a diagnostic screenshot. [audit_materialflow_dry_chain.py](../../setup/audit_materialflow_dry_chain.py) reconstructs bounds independently from saved pose/quaternion, checks fixed IDs/tare, clock cadence, motion continuity, sampled support/fall/overlap, final occupancy and actual witness geometry. It replays chronological physical custody and verifies that the first body follows the complete ordered main route. Case-specific checks compare message/control events with physical arrival; the audit does not accept the native completion flag by itself.

The pose/contact audit is a component consistency check at saved sampling resolution. It is not a solver-convergence study, a complete collision-force safety assessment, an industrial sensor validation or whole-factory qualification.

## Results and next integration

Results are recorded in `outputs/materialflow_dry_chain_20261026`. The complete unit/design suite passes 44 cases, including ten added sensor-driven commissioning cases. Unit witnesses remain synthetic; native observations are recorded separately.

The nominal run completed at 207.1 s with 2,071 control samples and 126 adjacent physical handoffs. Both first bodies reached PICK at 77.65 s. All fourteen main slots remained full and stopped for one second; the independent bounds/contact/custody reconstruction passed. All eighteen bodies retained their original 0.09 kg tare within floating-point mass readback tolerance. The largest saved 0.1 second pose displacement was 0.008077 m.

The five-second delayed-message run completed at 211.7 s, also with 126 physical handoffs and the same first-PICK times. A000 physically entered FILL_A at 30.1667 s; the queued control receipt was delivered at 35.6 s, including the deliberately added five-second link delay. The reservation remained in FAULT_HELD while the body was already physically inside FILL_A and control belief still said IN_A. It resolved once; it did not free the destination or duplicate custody. Independent paired readback passed with matching source/configuration identities. The unchanged first-PICK time is a valid null effect; whole-line fill-and-hold took 4.6 s longer.

The receiver-availability run completed at 260.2 s with 126 physical handoffs. FILL_A waited while CAP_A was unavailable; its first release toward CAP_A occurred at exactly 90 s. B000 reached PICK at the unchanged 77.65 s, while A000 reached PICK at 130.75 s. A recovered without a payload reset or a forced custody correction.

| Native case | First A / B physical PICK arrival | Full main-line endpoint | Independent readback |
|---|---|---|---|
| nominal | 77.65 / 77.65 s | 207.1 s | Pass |
| late_receipt | 77.65 / 77.65 s | 211.7 s | Pass |
| receiver_block | 130.75 / 77.65 s | 260.2 s | Pass |

All three actual processes exited zero and their complete saved-byte readback passed with matching source/configuration identities. Each run retained eighteen bodies and completed 126 physical handoffs with no sampled fall or overlap. Main stations stopped behind occupied downstream stations; four supported external bodies remained outside the factory. The final external staging body may still be indexing inside its supported zone at the frozen endpoint: the one-second stopped criterion applies to the fourteen **main** positions. These short finite-queue endpoints are not sustained production or stable queue-capacity qualification.

The native source identity for the frozen suite is `049a385d99e7116311c01e0baf24fcc562f2252d810506edcb7a1fd31c8e631b`. The final readback is `outputs/materialflow_dry_chain_20261026/matched_readback_v1.json`; the earlier nominal and paired readbacks remain preserved. Runtime package versions and the installed Pixi manifest/lock are retained under that evidence directory. All 26 reviewed legacy source identities remain unchanged.

To reproduce the component, run each case from the repository root with the installed Isaac/Pixi Python environment:

```powershell
& 'C:/cps-envs/robot-platform/tools/pixi.exe' run --manifest-path 'C:/cps-envs/robot-platform/pixi.toml' python sim/materialflow/native_dry_chain.py --case nominal --output outputs/your_new_nominal
```

Use new output directories for `late_receipt` and `receiver_block`, then run `python -m setup.audit_materialflow_dry_chain` with the three folders and `--output` pointing to a new readback JSON. The auditor needs only standard Python, not a live Isaac session. Its result retains the component scope and explicitly sets `whole_testbed_qualified` to false.

The next physical integration must add metered liquid transfer to the body that is actually stopped at FILL, explicit nozzle/clamp motion and protection, retained mass/inertia/contents and valve-tail/spill accounting. Finite lid ingress and actual closure must then follow the same body into checking, robot body gripping, the distinct retention-proof fixture and supported export. Sustained production, shared utility/recovered-stock/CIP coupling, robot/PLC/ROS2 and normal/abnormal recordings remain required by the full Goal. Detector training and strategy comparisons remain deferred.

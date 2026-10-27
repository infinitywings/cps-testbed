# Connected original-body unloading and supported export

27 October 2026. **The two-order native GOOD-export cycle now passes its
independent audit at 502.8 s.** See the [current qualification report and actual
English recording](NATIVE_AB_CYCLE_QUALIFICATION_EN.md). The
original-body Q502 proof now passes its independent audit at 259.7 simulated
seconds; the complete-scene unloaded sweep also passes at 215.1 s. All whole-testbed G0–G7 gates
remain incomplete, and detector/search comparisons remain deferred.

## Material and control connection

[`native_robot_cycle.py`](../../sim/materialflow/native_robot_cycle.py) is a
separately hashed producer extending the existing fill/closure/robot/Q502 path.
It starts the same finite original empty body/lid inventory, not a sealed proxy.
Following an independently admitted Q502 proof and measured fixture parking,
the actual arm re-grips the original body, rotates it upright through 90 degrees
about Z, places it on a supported receiving conveyor, releases and exits.

| Port | World body centre (m) | Physical interface |
|---|---|---|
| PICK A / B | (0.65, −0.35 / −0.75, 0.84) | Existing narrow support and actual under-base tool |
| Q502 | (0.65, 0.25, 0.84) | Body locators, actual lid probe, then same-body re-pick |
| GOOD receiving | (−0.45, 0.75, 0.84) | 60 mm central X support; rotated package gives toe access |
| REJECT receiving | (+0.05, 0.75, 0.84) | Separate finite route; rejected-product recovery still required |
| Production/export boundary | Y = 2.55 | Actual full trailing-edge passage onto the supported external dock |

Internal outgoing zones have lengths 0.6, 0.6 and 0.9 m and contiguous endpoints.
The external dock and four downstream finite storage zones retain the actors.
The control coordinate is `s = −worldY`, reusing the existing transport controller
while actual surface velocity is positive world Y. This map does not move a body.
The external floor adjoins the existing floor, so support stands remain grounded.

The existing 1 kg package and 40/50 kg/h demand remain unqualified candidates.
This finite commissioning layout is not a sustainable capacity claim.

## Handover sequence

The public control sequence is Q hover → Q lower → close → reserve destination →
commit destination → physical contact lift → clear Q → depart → rotated outbound
hover → lower onto support → soften → open → retract → return-clear waypoint →
safe pose → explicit receiving receipt. Motion completion requires the matching
token and actual encoder settling; a timed phase alone cannot release the body.

The receiving slot is bound before Q pickup and survives readiness expiry once
movement starts. Robot-grip and destination obligations remain separate. A receipt
requires the original reported tag, support load, stationarity, released gripper
and measured robot clearance. Control receipts change beliefs only. The separate
observer witnesses actual contact/geometry and never admits a second global body
at an internal interface. Partial front-edge passage is not export; an export
witness requires the complete body beyond the declared plane and actual support.

`CellControl` selects available ready tags with A/B preference and keeps all order
and inspection history. Its finite order count ends on reported receiving only;
it never infers physical export or whole-testbed completion. A new inspection job
may start only after public empty-Q and parked-fixture measurements. Actor/FMU
state and the material ledger are never reset between jobs.

## Reachability correction and admission

The first direct GOOD-retract → safe Cartesian path failed the unchanged offline
IK bounds: about 11.07 mm position and 69.61 mrad rotation residual. Both failed
diagnostics remain in `outputs/materialflow_outbound_20261027/kinematics_v1.json`
and `kinematics_v2.json`. The return after release now visits (0.65, 0.45, 1.15) m
before the safe pose, avoiding the inner workspace crossing.

The shared pure planner now solves every declared GOOD/REJECT unload segment from
the episode's saved URDF/calibration under
[`robot_unloading_v2.json`](../../configs/design/robot_unloading_v2.json) and
[`outbound_receiving_v3.json`](../../configs/design/outbound_receiving_v3.json).
The tiny endpoint residual is numerical IK accuracy, **not physical accuracy**.
These offline results cannot qualify collisions, loaded support or throughput.

The new actual unloaded sweep covers A/B loading and both receiving routes,
with unique command tokens, unchanged actual collision checks and every new deck,
stand and external floor in the robot contact filters. New producer coverage and
all source hashes are mandatory; the old Q-only admission cannot certify this
changed scene. `complete_path_v3` passes both independent complete-path and
121-sample initial-idle checks. Maximum actual robot/fixture contact is **0 N**;
reconstructed grasp FK errors are at most 9.677 µm / 25.728 µrad. These results
admit a fresh loaded episode; they are not a payload/export qualification.
The [portable admission evidence](../evidence/robot-outbound-admission-20261027/)
contains both readbacks and an explicitly empty-scene native startup frame.

## Native evidence capture

The optional recorder captures the executing native viewport, with frame SHA-256,
simulation tick/time and control context. Render completion is checked to add zero
physics steps. It does not set actor poses, replay recorded trajectories or generate
illustrative frames. A screenshot/recording alone still cannot qualify the plant.
The first admitted loaded cycle should enable capture for later English normal
segments. Abnormal/recovery recordings require separately admitted fault cases.

## Current limits

145 material-flow unit/design cases pass, including physical-handoff and native
recording counterexamples. Python syntax and shared saved-URDF IK checks pass.
The actual complete-scene unloaded sweep and its independent admissions pass;
the recorder's six startup frames pass byte/chunk/clock checks at 1280×720.
The first two capture attempts remain failed and
preserved (asynchronous PNG completion race, then timer-name shadowing). These
startup frames and the empty-arm sweep do not qualify production.
The [cycle acceptance contract](ORIGINAL_BODY_CYCLE_ACCEPTANCE_EN.md) specifies
the independent checks required before a connected export claim. Its per-body
Q502 reader accepts the original v9 bytes and still rejects the original v8
under-skirt failure; the old loading/proof audit also passes its regression.
Two original loaded GOOD exports are independently qualified in the new
502.8 s episode. Rejected lid removal/scrap receipt, jams/drops/spill fate,
full receiving recovery and repeated production remain unproven. The prepared
inlet remains finite liquid already prepared outside the executed wet recipe.
Full upstream/shared utilities/concentration/CIP, actual external PLC/ROS2 and
all remaining goal gates are still required.

The current ideal entry scanner uses an actual robot-clearance box of
0.36×0.36×0.40 m centred 0.20 m above the entry deck. The independent cycle audit
reconstructs this box, tag/load/release/stopped images and stopped entry drive
from primary data; it does not accept a public clearance flag as physical proof.
The candidate profile's separate `entry_robot_clear_margin_m` is not used by
this scanner. Parameterizing and justifying the actual clearance volume remains
a required later interface correction; this version does not claim that the
candidate margin is enforced. Changing the active sensor/scene profile requires
new matching admission rather than editing the running producer.

The closed unloaded admission and both original capture failures are retained in
a verified 182,538,567-byte archive, SHA-256
`08802c3b581e94353bfe8285b40c051cbb9b15cb99c9ee12cb7df5618aec94e4`.
RKA reassembly manifest `src_01M5ZB628AD9D1CQ4YD96MF5XG` identifies all five
required parts; reassembly from managed stored bytes and all 303 ZIP members were
verified. That archive excludes the subsequent loaded episode, whose closed
failure and diagnosis are retained separately.

## Loaded-cycle observation and next admission

The first connected loaded episode stops FAILED at 347.5 s: B000 times out in
PICK_CLEAR while A000 is physically in GOOD_02, before external export. A000's
Q502 proof and actual re-pick/supported entry handoffs pass their independent
prefix readback; no B proof or complete export is invented. The original reader
error and later explicit incomplete-cycle reports remain separate records.

The [settling diagnosis](ROBOT_SETTLING_DIAGNOSIS_EN.md) identifies different
SDK-reported versus encoder-derived velocities during this loaded hold. A new
explicit sensor profile retains the raw SDK data and all original physical
settings, limits and dwell. Its fresh 47-phase cyclic empty admission now passes
at 273.1 s, with 0 N unintended robot/fixture contact. Frozen independent path
and idle readers both pass; the path reader reconstructs 32,771 consecutive
encoder differences with zero discrepancy. This remains unloaded hardware
admission only. The separate fresh loaded `nominal_cycle_v2` has now ended at
502.8 s and passes both frozen full-cycle and recording readers, including both
original body/lid exports. The earlier 215.1 s SDK-profile
admission remains historical evidence; it cannot certify the new sensor source
or a loaded-cycle completion. See the [current diagrams and media index](CURRENT_DESIGN_AND_MEDIA_EN.md).

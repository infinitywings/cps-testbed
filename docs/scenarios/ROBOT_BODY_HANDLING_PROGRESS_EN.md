# Physical body handling and actual-arm integration progress

27 October 2026. The whole-testbed goal is active and **all G0–G7 remain
incomplete**. This report separates three evidence scopes: the connected
filling/packaging segment, a physical tool load calibration, and an actual
unloaded industrial arm. They are not a completed whole-factory episode.

Update: [original-body coupled robot loading](ORIGINAL_BODY_ROBOT_LOADING_EN.md)
now passes its scoped native readback. It uses a dogleg v4 tool to clear the
actual production lid and moves the original filled/capped A000 to supported
Q502. This file retains the preceding solid-load and unloaded-arm history.
Q502 inspection, export, actual PLC/ROS2, full upstream/CIP/repeat and recovery
remain incomplete; the earlier drop failure is not solved by the positive handoff.

## 1. Current material path and module boundary

The connected executable path currently runs finite external empty bodies
through actual filling, finite lid feed/closure, measured checkweigh and
accumulation to supported PICK. Its inlet is finite prepared liquid, not the
executed upstream recipe. Actual arm transfers, Q502 contact proof, supported
good/reject export, upstream/shared utilities/CIP and repeated campaigns remain
required in the [governing goal](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md).

| Module | Current evidence | Required continuation |
|---|---|---|
| OpenModelica dosing + native packaging | Same original bodies receive actual conservative packets, lids and transfers to PICK; matched normal/forged feedback readback passes. | Bind the finite upstream recipe/shared utility/recovery/CIP routes, production repeats and actual robot handoffs. |
| Body tool | Real prismatic jaw motion and underside contacts lift a solid calibration load; normal, low-friction, missed-close and half-step cases independently reconstructed. | Mount the same geometry on the actual arm and transfer the original produced assemblies. Drop recovery is still failed. |
| UR10 + fixed body-tool mount | Actual motor-driven unloaded movement to five station hover poses; fresh URDF/native frame reconstruction passes at 120/240 Hz. | Actual payload/contact paths, external ROS2 control on the canonical clock, independent protections and complete receiving/inspection. |
| Q502 | Purpose and inlet/outlet defined: robot loads body; independent probe checks lid retention; robot routes same body. | Actual orthogonal body clamp, lid-overhang contact probe, robot-clear interlocks and finite detached-lid scrap handling. A prescribed force is not this mechanism. |

The next connected trial must begin with the original finite empty bodies and
prepared-fluid boundary, then physically move the same produced body from
PICK through the actual UR10 to supported Q502. Do not reconstruct a payload
from a saved pose or count the calibration fixture as production. The current
USD exports are not qualified coupled-state restart checkpoints.

## 2. Matched feedback effect through the connected segment

The [matched raw-data audit](../../outputs/materialflow_packaging_20261027/matched_readback_v2.json)
and [separate causal extraction](../../outputs/materialflow_packaging_20261027/effect_summary_v2.json)
pass with identical production source/configuration identities, 120 Hz physics
and a declared 400 s maximum horizon. The normal and forged episodes end at
223.5 s and 223.6 s at their scoped endpoints; they are not equal-observation
windows, a planner comparison or a sustained-throughput experiment.

The admitted application surface replaces only CAP_A `head_down` and
`press_force_N` feedback for nine 50 ms scans, 119.1–119.5 s: 18 modified field
values held for 0.45 s. This diagnostic assumes access to the transaction tag
and sequence state. It is not a network exploit or a general knowledge-ablation
benchmark.

| A000 event in the forged case | Actual time / observation |
|---|---|
| Feedback replacement | 119.1–119.5 s |
| Controller reports closed | 121.5 s; actual connector never formed |
| Physical WEIGH receipt | 129.9083 s |
| Checkweigh decision | 133.7 s; 1.131896 kg and lid presence pass |
| Physical supported PICK receipt | 159.0917 s |
| Diagnostic pull begins | 172.3 s |
| Actual separation exceeds 2 mm | 172.4917 s, at 0.191667 N prescribed upward force |
| Maximum observed relative separation | 14.21088 mm; normal A000 is about 0.000239 mm |

![Actual native displacement and prescribed diagnostic load](../../outputs/materialflow_packaging_20261027/effect_plot_v2/packaging_effect.png)

The figure comes from saved per-physics poses and applied loads, with CSV and
raw hashes beside it. Each curve is aligned to its own pull start. A loose lid
can settle back visually after the force cutoff; this does not create a
connector. The forged lid fails before reaching 2 N; only the normal case
retains the full 2 N, 1 s hold. The direct prescribed force is a diagnostic
boundary, not a physically implemented Q502 probe.

B passes the physical proof in both cases and its PICK arrival delta is zero.
Each case still has four fills, closure reports and prechecks. A reaches PICK
4 s earlier because its reported CAP sequence finishes sooner. These nulls
and timing differences are retained rather than described as plant-wide
damage or a benchmark success rate.

## 3. Body load path and tool geometry

The earlier 40 N-per-side friction-grip arithmetic did not establish that
2 mm reference walls tolerate that pinch load. The new prototype uses actual
underside ledges to support the body floor, with 2 N closing force per side
for location. Its 10 N opening mode has a separate purpose: overcoming
friction under the ledges during release. No product-to-tool fixed or adhesion
constraint provides the grip.

The open jaw inner span is 172 mm. Its ledge tips clear the actual 127 mm lid
width and the declared position/yaw allowance before descent. The ledges enter
below the floor; a 60 mm wide central support leaves physical insertion space.
The tool's reference density and nonoverlapping volumes give 1.49094 kg;
the calibration actuator rod adds 0.3132 kg only in the calibration stand.
These are engineering inputs, not a commercial gripper rating or a thin-wall
deformation certification.

[SCHUNK's primary general notes](https://schunk.com/de/en/gripping-systems/parallel-gripper/pgn-plus/pgn-plus-50-1/p/000000000000371099)
distinguish force-fit from capture gripping and separate base-jaw motion times
from application/control delays. [Festo's contact-selection guide](https://www.festo.com/us/en/e/blog/in-practice/how-to-choose-the-right-robot-gripper-id_4159813)
calls for workpiece, tolerance, load and motion validation. These support the
mechanism rationale; their product forces, masses and cycle ratings are not
borrowed by this prototype.

The local stand has actual static posts, a hollow actuator guide, a moving
rod, mass-bearing tool body and driven jaws. Its 1.2 kg body includes a solid
inertial calibration insert with the reference fill distribution. It is not
liquid or a production assembly, so its drop provides no evidence about liquid
spill or a container seal.

## 4. Load characterization and retained failed recovery

[Four scoped v3 load-path cases](../../outputs/materialflow_body_grip_20261027/load_path_readback_v3.json)
pass independent reconstruction. The complete component/fault cohort is
explicitly **not complete** because recovery after the forced release failed.

| Case | Observed result |
|---|---|
| Nominal 120 Hz | 112.070 mm maximum lift; all 240 hold samples pass; actual ledge upward normal force supplies at least 82.0% of weight. |
| Low friction, coefficient 0.05 | 112.066 mm lift; hold passes; upward ledge normal force supplies at least 101.3% of weight, balancing small downward tangential reactions. |
| No jaw closure | No lift; original body remains supported. Actuator movement does not create custody. |
| Nominal 240 Hz | 112.057 mm lift; all 480 hold samples pass; ledge normal force supplies at least 87.5% of weight. |

The initially shared 2 N closing/opening limit could not reliably open loaded
ledges: at coefficient 0.5 and 1.2 kg, friction can exceed 2.94 N per side.
The original v2 producer counted a later fall as a successful drop, while the
independent temporal audit rejected it. Both producer output and failed audit
remain preserved. The v3 opening limit is sized from that load, and release is
required specifically within 17–18 s.

The v3 opening test releases in that window, but the body leaves the narrow
fixture and lands on the floor. It fails the original supported-return
criterion. Recovery is censored/pending; the actor is not reset, deleted or
respawned. The current contact filter does not measure floor support, and a
conservative velocity/pose continuity bound is exceeded during the impact.
That bound alone is not evidence of a pose assignment. Future receiving,
containment and actual arm retrieval must close this path.

The revised audit reconstructs individual normal-force vectors and actual
contact points during stable holding. The earlier center-of-ledge proxy was
too restrictive during edge release/landing; raw point data now distinguish
those transient contacts. This is a stronger contact witness, not a relaxed
load or recovery requirement.

## 5. Actual UR10 mounting and measured frames

![Actual unloaded UR10 with the physical body tool and station supports](../../outputs/materialflow_arm_mount_20261027/native_v3/arm_mount.png)

Actual Isaac Sim viewport after five unloaded hover moves. This scene contains
the robot, its tool and station supports. It is not an image of the completed
factory and contains no product transfer.

The pinned 6.2 bare UR10 uses six actual motor-driven joints on the declared
0.68 m pedestal. The tool carrier is a fixed articulation link; jaw sliders
remain separately driven. A fresh exported URDF and measured native base,
flange and joint poses establish the world-root and flange corrections.
The [independent auditor](../../setup/audit_arm_mount.py) parses the URDF and
recomputes forward kinematics without importing the producer's IK implementation.

The original excluded-tool fixed joint failed during motion: roughly 1.31 mm
position and 0.0127 rad rotation error, despite small settled and flange-FK
errors. Raising solver iterations did not fix it. A simple one-step time-shift
diagnostic did not confirm that hypothesis; timestamps and poses were not
shifted. The representation was changed instead. NVIDIA's
[articulation documentation](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/dev_guide/rigid_bodies_articulations/articulations.html)
describes connected reduced-coordinate links and their joint structure.

The [same-source 120/240 Hz pair](../../outputs/materialflow_arm_mount_20261027/matched_readback_v3.json)
passes the original limits of 1 mm / 0.005 rad mount error, 2 mm / 0.005 rad FK
error and 0.01 rad joint endpoint error. Observed mount position error is below
0.11 micrometres and grasp-FK position error below 8.1 micrometres. This is
internal model/frame consistency, not empirical robot accuracy. Both original
failed native versions and the initial audit serialization failure remain.

These moves use direct native motor targets. Loading the ROS extension for
URDF export is not actual ROS2 control; the recorded `actual_ROS2_control` is
false. The next implementation must bind the external controller and canonical
clock, then perform actual same-body loading/unloading and independent custody.
The historical in-process complex-tool controller failures must not be forgotten.

## 6. Required continuation

Prioritize the original produced body moving from PICK through the actual
UR10 to supported Q502. Add the real orthogonal body clamp and lid-overhang
probe, then unload the same body to supported good/reject receiving/export.
Retain finite detached lids and dropped bodies with explicit containment and
retrieval or censored recovery. Close PLC/ROS2/control/protection and clock
interfaces, finite upstream/shared-utility/recovered-stock/CIP routes and
sustained campaigns. Keep observation/action/knowledge permissions separate.
No fresh detector training or Random/GA/Qwen comparison is admitted yet.

## 7. Verified evidence custody

RKA project `prj_01M5315F5HGSWTYBAS18P17E7C`, active mission
`mis_01M5XGBV9AJH7JVK43CM7YFPW8`. Prototype engineering direction:
`dec_01M5YF6RNW73HTJX0A13P02PQ4`. No scientific whole-plant support verdict
or mission completion is implied by source registration.

| Managed source | Contents | Bytes | SHA-256 |
|---|---|---:|---|
| `src_01M5YFC2TWC4H42CK7Y4M8VV1Y` | Forged component, source/trace/effect/figure; part 1 | 26,761,644 | `f5e841590caede1489fa87d41b992aa723b9fc462fd52aea31d3c2dedfafc4a5` |
| `src_01M5YFC3C20H6GTZJ9EWQ00FTP` | Forged per-physics witnesses; part 2 | 26,956,441 | `0644a08efb1bbf82ee4b1600cf8c25a8e2b156bace59ba674d8d2a631031b236` |
| `src_01M5YFC40KXSBESREEPXZQY5QK` | Entire tool history, including false-positive opening result and failed drop recovery | 33,586,940 | `57ed33228255feca9c4444f2bf07eb0ef985bbf3528ffc8c08f4f058f3573700` |
| `src_01M5YFC4BQXVA9SVZK347GP2BW` | Entire actual-arm mount history, failed versions and independently audited step pair | 16,563,041 | `483672fa8227147f328efb2baa2ea0ed7fd9e359d44678e0cd1923c0f5686572` |

Each managed stored-byte copy was read and hash-verified. The first two require
the normal component archives `src_01M5YAGFEC0HNSQTT75Q3KH6DB` and
`src_01M5YAGJ5NWT4FYK5XPTV1A5QD` for the complete matched reconstruction.
Local receipts and member hashes are in
`outputs/materialflow_handling_archives_20261027`. All known native cases are
terminal at this checkpoint; no pending model run should be blindly restarted.

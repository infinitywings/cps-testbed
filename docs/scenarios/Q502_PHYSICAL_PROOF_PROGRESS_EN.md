# Physical Q502 inspection and outbound integration

27 October 2026. Engineering work in progress. **All whole-testbed gates G0–G7
remain incomplete.** The latest fresh original-body/Q502 episode, `nominal_v9`,
now passes its independent audit through actual retention proof and fixture
cleanup to READY_UNLOAD at 259.7 simulated seconds. This extends the earlier
loading-only result; actual unloading, supported export, recovery and the full
upstream plant remain unqualified.

The [portable native result and audit](../evidence/q502-original-body-proof-20261027/)
retain the original A000/LA000 identities. All 19 top-level independent checks
pass, including 121 consecutive 120 Hz hold samples with measured pull between
1.853427529 and 2.022566855 N, continuing support, actual geometry and cleanup.
This is one handled original body with finite prepared-liquid inlet and native
motor control; it does not establish actual external ROS2 control or a sustained
whole-factory campaign. Earlier failed attempts below remain historical evidence.

## Connected station purpose

The robot delivers the same original filled/capped body to an independent
retention-test station. Low body locators act below the lid. Separate hooks enter
under the actual lid overhang, then a short force-controlled axis pulls the lid.
The robot must leave the fixture operating envelope before inspection starts.
After a successful test the fixture returns its axes home, opens its locators and
permits subsequent unloading. This gives the station and robot distinct tasks.

The process order remains finite original body/lid ingress → liquid filling →
closure → checkweigh → PICK → actual UR10 body-gripping transfer → Q502. Planned
unloading uses that same body, rotates it upright through 90 degrees about Z,
and places it on a narrow supported entry conveyor. No receiving module creates
a replacement product or admits a second global body identity.

## Actual hardware and authority

| Component | Physical action / control boundary |
|---|---|
| X body locators | Two 2 N prismatic drives contact the body below the lid skirt. |
| Y gantry / coarse Z | Position the probe independently after robot clearance. Fixed rails and brackets must remain outside the moving crossbar sweep. |
| Two lid hooks | Close beneath the reference lid skirt while retaining a 2 mm nominal body-side gap and 1.5 mm lid overlap. |
| Fine Z | A 6 mm real prismatic joint; actuator effort acts on the head and equal/opposite carrier, with moving-head/hook gravity compensation. No force is applied directly to the lid or body. |
| Instruments | Ideal tag/depth scanner, hook contact load cell, deck load, joint encoders and conservative robot-link bounds. Control has no private bond/custody handle. |
| Independent audit | Reconstructs actual contact action/reaction, force, relative geometry, support, robot clearance and canonical time from saved native data. |

The [current fixture profile](../../configs/design/q502_retention_v7.json) declares a
**2.0 ± 0.15 N actual contact pull for at least 1 continuous second**, relative
lid displacement and rim gap no greater than 0.5 mm, body displacement no
greater than 1 mm, continuing deck support and a finite fine-axis stroke.
Minimum supported gross mass is 0.5 kg. Missing contact, a hard stop, intrusion,
lost support, body movement or timeout cannot produce a PASS.

These are reference engineering discriminability settings: the existing nominal
connector is 8 N and its weak variant is 0.5 N. They are not commercial container
strength, pressure-seal, sterility or real-plant calibration claims. The package
and throughput candidates remain subject to whole-testbed qualification.

Normal proof cleanup is implemented. A failed/indeterminate trial retains the
original body/lid in a held state for explicit recovery; lid removal to the finite
scrap tray, reject unloading and successful recovery are **not yet qualified**.
The weakened-closure case is an equipment-fault diagnostic, not an attacker
experiment. Independent observation/action/knowledge threat binding is still
required before any attack comparison on this backend.

## Preserved attempts and correction

1. `nominal_v1`: contact-view initialization failed before a proof was performed.
   New rigid actors lacked `PhysxContactReportAPI`; tensor logs identify those
   exact paths. Source, error, traceback and original native log remain retained.
2. `nominal_v2`: the new contact views worked, but the moving crossbar intersected
   its fixed rails by 20 mm. Idle gantry error was about 18.84 mm and the fine
   head oscillated. Only the verified owned native process was stopped; its
   incomplete raw stream, stop receipt and source snapshots are preserved. A
   separately identified recovered readable prefix contains 5,271 complete
   physics records. It does not replace the interrupted original or invent its
   missing tail. Last saved macro progress is 43 s; no proof/recovery is claimed.
3. `fixture_idle_v3`: fixed rails are 30 mm below the gantry datum and rear
   brackets 65 mm below it. A distinct 3 s idle-only native check passes its
   independent raw-pose audit. In the final 1 s, **121 physics samples** all meet
   the unchanged 1 mm encoder and 1 mm/s relative fine-speed limits. Maximum
   coarse-axis home error is 0.927754 mm; other maximum errors are below 1.1 µm.
   Maximum relative fine speed is 7.46e-9 m/s. No retention proof or robot delivery
   is claimed by this short check.
4. `nominal_v3`: the full fresh prefix stopped at 185.3 s with an actual
   `PICK_HOVER` motor timeout. The unloaded joint-interpolated route crosses the
   new frame: measured tool position remained near (0.264, 0.685, 0.991) m by the
   (0.35, 0.72) m support. No payload pickup/proof completed. Separately, the
   geometry-free `ee_link` has an empty USD bounding range; accepting its finite
   sentinel endpoints as corners would falsely block all robot clearance.
5. `robot_path_v4`: a distinct unloaded actual-motor sweep now tests the entire
   station path before repeating production. The inspection adapter uses
   Cartesian continuation from HOME to PICK. Empty frames are excluded only
   after native stage traversal finds zero collision shapes; the decision and
   frame identity are recorded. The sweep ended at 53.7 s: all poses were reached,
   but actual wrist/left-rail contact peaked **834.6168 N at 10.5417 s**. It is
   FAILED under the predeclared 0.1 N maximum unintended contact criterion.
   Joint guide drawings also produced invalid oversized clearance bounds when
   included indiscriminately; they are separate from actual collision geometry.
6. `robot_path_v5`: the new [v2 physical layout](../../configs/design/q502_retention_v2.json)
   raises the gantry from 1.44 to 1.80 m and the probe home from 1.26 to 1.60 m,
   placing rails above 1.7 m and moving columns from world Y=0.72 to 1.10 m.
   Proof force/displacement/dwell criteria are unchanged. The moving-work
   envelope now includes the full crossbar. Clearance bounds use enabled
   collision shapes, including invisible/instanced geometry; joint guide
   drawings are excluded. Missing physical links fail admission. A new actual
   unloaded motor/contact sweep is running; this changed physical layout must
   be qualified separately before another full original-body episode. This
   sweep ended FAILED at 53.7 s: actual upper-arm/ClampMinus contact peaked
   **369.3369 N at 0.25 s**, during the asset-default straight-arm startup.
7. `fixture_idle_v6`: [profile v3](../../configs/design/q502_retention_v3.json)
   explicitly authors consistent robot/tool HOME initial transforms and angular
   joint state **before first physics**. Product/lid actors are unchanged; no
   runtime pose reset or arbitrary-pose homing is claimed. The native 3 s check
   and extended independent audit pass: actual initial robot poses match the
   declared reset and actual startup robot/fixture contact is **0 N**. The final
   1 s has 121 valid physics samples; maximum coarse home error is 0.927615 mm.
8. `robot_path_v7`: **PASS within its unloaded scope**, 53.7 simulated seconds.
   All nine actual motor phases reach their declared goals, measured maximum
   robot/fixture contact is **0 N**, and the final operating volume is clear.
   Independent actual grasp/FK error is at most 9.54 µm / 22.69 µrad. Both the
   complete actual-path audit and separately scoped 121-sample initial idle audit
   pass with the same frozen producer sources. No payload transfer or retention
   proof is credited to this unloaded run.
9. `nominal_v7`: FAILED at 249.9 s, after original-body fill/closure/checkweigh/
   actual robot delivery and hook contact. The gain-2 force loop had a mean near
   2 N but no full-level samples in the required band, and the proof timed out.
   Its original and arithmetic-corrected audit reports remain failed and retained.
10. Separate external-reference diagnostics identified a filter-cardinality bug
    and a solver-velocity/encoder-sensing mismatch. Under corrected measurements,
    the matched gain-0 reference passes 121 raw hold samples and actual cleanup;
    gain 2 still fails. These are component tests, not production/restart evidence.
    See the [force-control diagnosis](Q502_FORCE_CONTROL_DIAGNOSIS_EN.md).
11. `robot_path_v8` passes both independent profile-v6 actual-path and initial-idle
    admissions with zero unintended fixture contact. Fresh `nominal_v8` ends at
    259.7 s with producer PASS, but independent audit FAIL: forces, material,
    support, motion and cleanup pass; the Minus hook midpoint is outside the
    frozen under-skirt range because real CAP leaves a 1.137 mm lid/body offset.
12. Profile v7 freezes the public **lid** tag centre after body-clamp settlement.
    The same 1.1373 mm offset passes the separately supplied reference proof and
    cleanup audit without relaxing geometry. Both independent `robot_path_v9`
    actual-path/initial-idle admissions pass with zero unintended contact;
    the subsequent fresh `nominal_v9` original-body episode passes the independent
    loaded proof and cleanup audit at 259.7 s. Actual unload/export and
    whole-factory qualification remain pending.

The saved native schema data resolve the oversized-bound diagnosis: the base
cylinder's authored extent is approximately ±7.5 m on two axes, while extent
recomputed from its shape attributes is approximately ±75 mm radially and ±15 mm
axially. Physics parameters were not shrunk. Clearance now uses recomputed
collision-shape extents and metric transforms, with both original and computed
data retained. OpenUSD documents the distinction between
[authored cached extent and plugin recomputation](https://openusd.org/release/api/class_usd_geom_boundable.html).
The robot-only initial-state declaration uses NVIDIA's documented
[articulation JointStateAPI](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/108.0/dev_guide/rigid_bodies_articulations/articulations.html).

![Actual declared-HOME idle fixture](../evidence/q502-commissioning-20261027/fixture_idle_v6.png)

Actual native idle/setup screenshot; it does not show a completed retention test
or a whole factory. The [portable evidence snapshot](../evidence/q502-commissioning-20261027/)
retains the passing idle audit and failed contact diagnostics.

All attempts are under `outputs/materialflow_q502_20261027/`. Normal/weak runs
must use separate fresh output directories and frozen source identities. Never
resume from a USD image/pose export as though it were a complete coupled restart.

## Outbound component prepared for connection

[`receiving.py`](../../sim/materialflow/receiving.py) reuses the existing
sensor-driven conveyor and reservation machinery. The robot reserves a finite
entry before moving; a started reservation remains held after readiness expiry
or arrival timeout. Tags alone cannot create an outbound controller product.
A declared original-body delivery needs measured support, gripper release,
stationarity and robot clearance before its control receipt releases transport.
Global physical custody remains an independent observer's responsibility.

[`native_receiving.py`](../../sim/materialflow/native_receiving.py) authors
only supported conveyor decks, stands and external floor; it creates no body or
lid. It drives +Y surface velocities and reads the existing global body registry.
It is prepared code, **not yet connected or native-qualified**.

The [outbound layout](../../configs/design/outbound_receiving_v1.json) has
GOOD/REJECT centerlines at world X = −0.45 / +0.05 m. The earlier +0.35 m reject
candidate intersects the Q502 support post at approximately (0.35, 0.72) m and is
discarded before native admission. Internal zones are continuous from Y=0.45 m,
with lengths 0.6, 0.6 and 0.9 m. The external supported receiving dock begins at
the declared Y=2.55 m production boundary. Four finite downstream storage zones
per route retain actors and enforce backpressure. This commissioning capacity
is not a sustained campaign/capacity qualification or a completed export.

## Verification and next work

One hundred sixteen material-flow unit/design cases pass. They cover proof control,
unload receipts, independent supported receiving/export and bounded message
delays. They do not substitute for native qualification. The new raw
Q502 auditor is implemented but cannot yet establish a passing complete proof;
the weak-closure full carry/rupture/recovery audit explicitly remains incomplete.

Complete and independently audit nominal Q502 first. Then test a source-matched
weak closure, implement actual lid recovery, and connect actual same-body robot
unloading to both supported routes/export with independent custody observations.
Repeat with both lines and resource backpressure. Actual external PLC/ROS2,
full finite upstream/shared-utility/CIP/phase production, repeated campaigns and
all remaining goal gates stay required; detector/search comparisons stay deferred.

The failure/preflight archive requires both hash-verified local RKA sources:

| Source | Bytes | SHA-256 |
|---|---:|---|
| `src_01M5YTM2YGKKK1Z3J7RBY4KXZ2` | 39,853,903 | `83285f6a3758e4e13fd190c611e60044fcb2f5376de353a1eb37c05a6055bf64` |
| `src_01M5YTM3KKXGJJHFK0G5HTAH6D` | 13,962,550 | `e74408f3445114dae8c86fea5a4b2b4495bbdddd4b6600efeb1bcbf1ad46603a` |

Stored managed bytes and every packaged member hash were read back and checked.
The oversized initial ZIP is retained locally and was not uploaded. This first
closed failure/preflight archive excludes `nominal_v3` and newer data.

The later terminal `nominal_v3` and `robot_path_v4` failures have a separate
175,943,716-byte archive, SHA-256
`5c91ab4f0a17702d4a419b5d222851d9c5b255a8b89bca49ec0a919b0ca34d91`.
Its verified reassembly manifest is RKA source `src_01M5YWQFARRVEH7GYAJP2A263R`;
all five byte parts are required. Reassembly from actual managed RKA bytes and
all 148 ZIP member hashes were verified. No raw stream was rewritten.

Additional managed-byte archives:

| Scope | Source | Bytes | SHA-256 |
|---|---|---:|---|
| Failed startup v5 and separately passing initial-state/idle v6 | `src_01M5YY0MF5Z6D90S4KB80B04CJ` | 36,103,127 | `69a877d9be1522f1e0739d82c5fa3c854117900b3279bef1e024ff4c10d2bb45` |
| Passing actual unloaded path and same-source idle admission v7 | `src_01M5YY8HBNV6G0AWT62BERF1QP` | 33,174,524 | `30a10b389b208d467a2ae2534b682035e41330ddf2caa9ae1ea4e13061c89d93` |

Current candidate implementation choice is `dec_01M5Z7365P352KHZXKDXCFPAEG`,
which supersedes the v6 instruction after the tolerance/load-path diagnosis. It preserves
the original-body loading observations and whole-testbed objective. New
live-run bytes are not included in the closed evidence archives; the retained
`nominal_v8` geometric failure has its own verified six-part archive described
in the force/tolerance diagnosis.

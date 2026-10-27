# Loaded-cycle stop: measured motion and settling semantics

27 October 2026. **The original normal cycle remains failed at 347.5 s.** No attack
was applied. This diagnosis and its candidate correction do not qualify export,
recovery or the whole testbed.

[Actual native recording with English narration](../evidence/robot-settling-20261027/native_failed_normal_EN.mp4)
is 89.52 s long: the unchanged indexed footage plays at 5× speed, followed by a
labelled diagnostic freeze frame. It contains no scene replay or generated
trajectory. The [English transcript](../evidence/robot-settling-20261027/narration_en.md)
and source hashes are retained with the video.

## What physically happened

The finite original A000/LA000 assembly passed through filling, capping,
checkweigh, actual robot loading, Q502 contact proof and cleanup, robot re-pick,
and supported GOOD entry reception. An independent reader reconstructs its
physical handoffs and proof from primary bytes. At the stop, A000 is in GOOD_02,
still before the external export receipt. B000 is physically held by the robot.
There are no recorded body falls/overlaps or unintended robot/fixture contacts.

| A000 event | Actual simulation time |
|---|---:|
| Physical PICK departure | 191.05 s |
| First stable robot receipt | 196.2333 s |
| Supported Q502 receipt | 212.55 s |
| Proof hold / verdict | 242.3–243.3 s |
| Physical Q502 departure | 275.3917 s |
| Second stable robot receipt | 280.5833 s |
| Supported GOOD entry receipt | 302.2 s |
| Reported receiving completion | 319.65 s |
| Actual export | **Not observed** |

B000 leaves PICK at 335.3 s and reaches its stable robot receipt at 340.9333 s.
Its `PICK_CLEAR` motion reaches the commanded pose, but the controller never
qualifies its velocity-based settling window and stops at the existing deadline.
Reported receiving completion is distinct from actual external export; neither
container is credited as exported.

![Actual native endpoint at 347.5 s](../evidence/robot-settling-20261027/failed_native_endpoint.png)

This is the executed packaging/handling segment, with the original bodies still
present. It is not footage of a qualified upstream/CIP whole factory.

## Root evidence

The saved 120 Hz stream contains 607 samples after the B motion's planned target
time, from 342.45 to 347.5 s. Maximum target error is only **23.708 µm / 26.699 µrad**.
The SDK-reported DOF velocity nevertheless remains above the existing 0.02 rad/s
gate: maximum 0.0249935 rad/s, median peak 0.0247925 rad/s, and no continuous
qualified settling interval. Consecutive actual joint positions imply at most
0.000143051 rad/s and satisfy the same gate continuously for 5.05 s. Actual tool
and body position derivatives remain below 0.173 and 0.155 mm/s in the last second.

![Unchanged saved joint and pose-derived measurements](../evidence/robot-settling-20261027/joint_settling.png)

Shifting the velocity comparison by ±1 or ±2 physics frames does not reconcile
the signals: RMS differences remain about 0.0150 rad/s. The evidence supports a
measurement-semantics mismatch under this loaded hold. It does **not** identify
an internal SDK defect or establish that solver velocity is generally invalid.

## Candidate correction and required validation

The new arm v5 profile explicitly selects a joint-encoder rate instrument. It
uses consecutive canonical position samples over their actual fixed interval,
timestamped at the interval end. The first sample is unqualified; missing or
repeated frames fail closed. SDK velocities remain unchanged in the raw stream.
There is no averaging filter, timestamp shift, state reset or velocity-state write.

The 0.02 rad/s gate, 0.3 s continuous dwell, target tolerances, motor forces,
solver settings, contact geometry and wet FMU remain unchanged. Legacy profiles
retain the old SDK measurement selection. The candidate's fresh empty-arm
admission passes at 273.1 s. A fresh original-body loaded cycle now passes its
frozen independent audit at 502.8 s; the [new report and native recording](NATIVE_AB_CYCLE_QUALIFICATION_EN.md)
keep that separate result explicit. Post-hoc
encoder calculations cannot turn the original failed episode into a pass.

New empty admission explicitly interleaves A→GOOD and B→GOOD cycles before a
separate REJECT route sweep, with unique command tokens and independent motor,
encoder, target/dwell, collision and idle readback. This is a hardware admission,
not reject recovery or production evidence. Both frozen independent readers
pass; 32,771 encoder-rate samples reconstruct exactly, and unintended robot/fixture
contact is 0 N. [Portable readbacks](../evidence/robot-encoder-admission-20261027/)
retain this unloaded-only scope. The fresh loaded `nominal_cycle_v2` is separately
qualified only for its two original GOOD-route commissioning orders.

## Original records and audit handling

The 1738 original native 1280×720 PNGs pass byte/chunk/clock checks over 0.1–347.5 s.
They record this failed normal episode; footage alone does not validate physics.
The first full-cycle reader failed on a missing export dictionary entry. It is
retained. Repaired readers report incomplete handoffs/exports explicitly and
keep the full-cycle verdict **failed**. The A proof and observed prefix can be
assessed separately without inventing a B proof or a missing export.

Audits can now execute from an immutable source snapshot, retaining their exact
code, logs, manifest and output hash during ongoing development. Source version
checks also recovered the exact earlier reader bytes; an initial hypothesis of
an intermediate hash mismatch was refuted and retained as a corrected diagnostic.
All whole-testbed gates G0–G7, sustained capacity, upstream/CIP/actual PLC/ROS2 and
fault recovery remain incomplete.

The full raw failure, all 1738 PNGs, audits/diagnosis and English video are stored
in a verified 1,083,678,070-byte archive, SHA-256
`8a7efb0769ff61dd8835d69432e1cd0909c5898a2e9b790dbe7a51c20181eea5`.
RKA reassembly manifest `src_01M5ZGYQVV85H5YFMD650ACVEE` identifies 26 required
parts; actual managed-byte reassembly and all 2227 ZIP members were verified.
The newer encoder admission and loaded candidate are excluded from this closed
archive. The stopped failed episode censors later export and recovery; the
harness abort does not establish a validated industrial emergency-stop procedure.

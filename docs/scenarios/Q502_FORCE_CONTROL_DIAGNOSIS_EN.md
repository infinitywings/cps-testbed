# Q502 force-control and instrument diagnosis

27 October 2026. This report distinguishes an original produced-package failure
from separately declared external-reference diagnostics. **All whole-testbed
gates G0–G7 remain incomplete.** Profile v6 passed force/reference and unloaded
admission, but its loaded integration failed a separate geometric check.
Profile v7 now accounts for the actual lid-centre manufacturing tolerance.

## Original coupled failure

`outputs/materialflow_q502_20261027/nominal_v7` ended at 249.9 s with
`INDETERMINATE / phase_timeout:PROOF`. Original A000/LA000 completed actual
liquid filling, closure, checkweigh, transport, UR10 loading and hook contact.
No robot/fixture collision, body fall or overlap occurred. Successful retention
proof, cleanup, unloading and export are not credited to this failed episode.

At the full requested 2 N level, 1,206 primary physics samples have mean force
1.999512 N but a 0.29265–5.30266 N range and **0% within the frozen force band**.
Actuator net effort alternates between its −1 and +3.5 N limits. The saved effort
formula reconstructs to 8.88e-16 N; this is not a display-rounding explanation.
Mean force cannot replace the required continuous 1 s measured proof.

## Separate instrument errors found during diagnosis

The diagnostic fixture supplies one initially closed, prefilled reference body
and lid at reset, using the declared 8 N reference retention joint. It reuses the
actual UR10/probe geometry and mass parameters. Its IDs are `REF_A000` and
`REF_LA000`; it is **not a coupled restart or a manufactured production unit**.

The first reference trials exposed a cardinality-dependent SDK binding rule.
When the number of flat filter paths equals the number of sensor prims, the
installed experimental `RigidPrim` wrapper assigns a different filter to each
sensor. With two hooks and two counterparties, the first hook tracked the lid
and the second tracked the body. A partial force near 1 N was therefore reported
while the independently saved inverse lid contacts summed near 2 N.

The correction preserves requested counterparties in order, adds a distinct
existing floor reference only when needed to disambiguate common filtering,
and checks actual matrix dimensions. No synthetic product, force substitution
or payload pose correction is introduced. The independent auditor joins hook
and inverse lid contacts to check action/reaction. NVIDIA documents the
[sensor/filter tensor model and impulse-to-force time-step conversion](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/extensions/runtime/source/omni.physics.tensors/docs/api/python.html).
The exact arity branch is in the installed `RigidPrim._on_physics_ready` source;
its behavior is also captured by the before/after native matrix shapes.

Rigid-body solver relative velocity also differed from actual joint-encoder
displacement speed: up to 9.78 mm/s versus 0.236 mm/s in a constant-effort
reference. Feeding the former into passive damping biased actual mean pull to
approximately 2.155 N. Fine-stage velocity is now explicitly an encoder
displacement divided by canonical physics time; original solver velocities are
retained as a separate diagnostic. This does not average/filter the contact force.

Original reference producer failures remain unchanged. The interpretation that
they established further physical force instability was superseded in RKA
after the binding/measurement confound was found. The exploratory impedance
profile and its data remain retained but are not selected for the next factory run.

## Controlled gain comparison with corrected measurements

The following two references have identical producer source hashes, geometry,
initial inventories, alignment, damping and maximum 12 s proof budget. Their
plans differ only in reaction-force feedback gain. Successful cleanup makes
total elapsed time different; the maximum proof budget is the matched quantity.

| Corrected reference | Gain 0 | Gain 2 |
|---|---:|---:|
| Full-level actual force min / mean / max | 1.98854 / 2.00016 / 2.02198 N | 0 / 1.99592 / 5.68957 N |
| Full-level samples inside 2 ± 0.15 N | 100% | 0% |
| Independent continuous 1 s raw hold | PASS, 121 physics samples | No qualifying hold |
| Actual probe cleanup | READY_UNLOAD | Held after timeout |

The gain-0 reference's independently audited hold spans 1.852267–2.021984 N,
including its accepted approach to full level. Maximum relative lid movement
is 41.72 µm, rim gap 49.72 µm and body shift 0.123 µm. The original reference
joint remains intact. Force reconstruction and action/reaction errors are zero.

![Actual primary force records](../evidence/q502-force-20261027/q502_force_diagnosis.png)

The first two panels are the matched external references. The last panel retains
the original produced-package failure as a **separate scope**. Curves end at their
actual recorded force-mode endpoint; a stopped trial is not extended with a flat
success line. These are measured tensor traces, not a rendered process video.

This comparison supports the high-gain limit-cycle diagnosis under the corrected
reference setup. It does not establish general controller optimality, a commercial
seal-strength rating, or equivalence to every plant operating condition.

## Frozen correction and next full test

[`q502_retention_v6.json`](../../configs/design/q502_retention_v6.json) retains
the raised gantry, pre-physics HOME initialization and public tag-based probe
alignment. It uses direct internal gravity/pull effort, reaction-force gain 0,
and passive damping based on the actual encoder. The required **2 ± 0.15 N,
continuous 1 s, 0.5 mm relative/rim and 1 mm body-displacement limits** are unchanged.

`robot_path_v8` passes both independent full-path and source-matched initial-idle
audits with zero unintended robot/fixture contact. Fresh `nominal_v8` executes
the finite original empty-body/lid and Modelica fill/closure/robot prefix and
ends at 259.7 s with a producer PASS, but the full independent audit is FAILED.
It passes force, material, source, support, clock and actual cleanup checks.
Its 121-sample force range is 1.850613–2.021409 N. A separate geometry check fails
and prevents production-proof qualification.

The actual lid/body relative Y offset is +1.1371–1.1375 mm, valid under the
existing CAP seating tolerance. Body-centred probe alignment leaves the Minus
hook midpoint at approximately −64.266 mm in the lid frame, beyond the frozen
allowed absolute range 61.2–63.8 mm, for all 121 hold samples. Height passes.
Force and a controller PASS alone therefore cannot establish the intended
mechanical load path.

[`q502_retention_v7.json`](../../configs/design/q502_retention_v7.json) freezes
the PUBLIC lid-tag centre after clamp settlement; it does not follow the lid
during pull. Missing tags or offsets outside the existing 1.35 mm seated domain
hold the fixture indeterminate. No body/lid pose is assigned and the midpoint
geometry criterion is unchanged. An external reference with initial X=0.6213 mm,
Y=1.1373 mm lid/body offsets now passes the independent 121-sample proof and
actual cleanup audit: 1.852108–2.021324 N, all midpoint/support checks passing.
This covers the discovered tolerance condition, not a manufactured factory unit.
Both new `robot_path_v9` admissions pass with zero unintended contact; a fresh
`nominal_v9` original-body episode is running. Its full independent audit remains
required before any produced-package proof is qualified.

The first failed full audit also mixed float64 additions with source float32
tensor additions. A separately saved arithmetic-corrected readback retains the
original tolerance and native bytes; the old factory episode still fails its
actual proof and endpoint criteria. No old failure report is overwritten.

Same-body unloading control, fair A/B order orchestration, actual-motor route
preparation and independent supported receiving/export observation now have
unit/design coverage (116 material-flow cases), but are not yet native-integrated
or qualified. Controller order completion never infers physical export. Full upstream/shared-utility/CIP,
external PLC/ROS2, both-line repeated campaigns and failure recovery remain
required. Detector training and Random/GA/Qwen comparisons remain deferred.

Current implementation choice `dec_01M5Z7365P352KHZXKDXCFPAEG` extends the
corrected force/sensor work with public lid-centre alignment and supersedes the
v6 instruction. It preserves earlier observations and the whole-testbed
objective. The older mechanism inference note is explicitly
superseded by the instrument correction, while its raw failed runs are retained.

The complete closed evidence package is 348,435,354 bytes, SHA-256
`72aca59a7306d7d9a8bbbc70f6318a9871afe583acf4f613cf6cc8fba4f7c5a9`.
RKA source `src_01M5Z4X865NPY5VYJVSX29TFM3` is its verified reassembly manifest;
all nine byte parts are required. Reassembly from actual managed RKA bytes and
all 388 ZIP member hashes were checked. It retains the failed factory episode,
all reference attempts, original/arithmetic-corrected audits, matched diagnostics
and new unloaded admissions. Later `nominal_v8` is excluded from this archive.

The retained native-PASS/independent-geometry-FAIL `nominal_v8` and separately
passing manufacturing-offset reference have their own complete archive:
233,821,174 bytes, SHA-256
`6a918484b685b20bb2050be59f770c31d9e271638c5f6bf28e6308bbbe6f00ec`.
RKA reassembly manifest `src_01M5Z71KETP9CDB3KF7WVV79WG` identifies six required
byte parts. Managed-byte reassembly and all 114 ZIP members were verified.
The [portable geometry audit snapshot](../evidence/q502-lid-alignment-20261027/)
keeps the failed full audit, measured hook-position ranges and positive offset
reference readback together without pooling their scopes.

The subsequent profile-v7 unloaded/initial-idle admission is managed source
`src_01M5Z7BACYY5F13BT2T1MKHV88`, 33,192,018 bytes, SHA-256
`37e2743b80b791f8f0574132c2e81ed8bbd3e545b263d41941caea1e57bc2aaa`.
All 76 packaged member hashes and managed stored bytes were checked. Active
`nominal_v9` is not included and remains independently unqualified.

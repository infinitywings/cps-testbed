# Finite lid ingress and native closure commissioning

27 October 2026. Component evidence; the whole-testbed goal and every G0–G7
gate remain incomplete. The governing contract is
[whole-testbed closure](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md).

## What now exists

The capper consumes persistent, separately identified lids from a finite
external supply. Two powered rails feed an escapement; a driven pusher moves
one lid onto retractable nest fingers. The pusher relieves and retracts before
the fingers open. The lid drops onto the actual hollow body, and a ring platen
presses it. A retractable body stop and passive guide rollers locate the body.
The drive targets move mechanisms; no lid/body pose or velocity is reassigned
after simulation starts.

The control adapter reads tags, position indications and press load. It cannot
create or inspect the physical connector. A separate reference material law
requires the actual body rim to lie inside the actual lid skirt, a continuous
compression history of at least 5 N for 0.3 s, and unloading below 0.2 N before
engagement. Engagement preserves the current relative pose. The single-use
connector breaks through the native PhysX joint-break event and cannot heal
from a later press or a visually reseated lid.

This is a rigid reference shell and a declared brittle retention law. It is
not a calibrated commercial snap-fit, pressure seal, hermetic closure, leak
test or sterility model. Those distinctions matter to later claims of
physical applicability.

![Native capper after the normal reference was deliberately pulled to rupture](../../outputs/materialflow_capping_20261027/nominal_v4/capper.png)

Actual Isaac Sim viewport at the end of the normal **rupture calibration**.
The external lid rails, nest, platen and calibration body are visible. This
is a paused native scene, not a production video or evidence of the complete
factory. The diagnostic pull has already broken the connector in this image.

## Package and clock identity

The fresh [reference-package-v3](../../configs/design/reference_package_v3.json)
uses a 160 × 120 × 80 mm hollow body with 2 mm walls. Its inverted-shell lid
is 167 × 127 × 3 mm with a 0.6 mm membrane. At the reference density of
900 kg/m³ the nonoverlapping shell volumes give body and lid masses of
0.1120608 kg and 0.01395846 kg. The density basis is the supplier's typical
value for [Moplen HP500N](https://www.lyondellbasell.com/en/polymers/p/Moplen-HP500N/e8c2d3bb-d271-459f-a439-629a5d85a7da).
The drawing and masses are candidate engineering parameters, with no
commercial strength or food-contact qualification.

Earlier filling-only runs used a different tare and clock and retain their
original identities. They are not pooled or relabeled. Normal capper control
scans every 50 ms; explicit physics stepping is 120 Hz, with a 240 Hz check.
Automatic timeline physics is disabled during rendering. Startup and live
frame/time guards verify that rendering adds no physics steps.

## Frozen v4 component results

All five single-A-fixture runs share the same declared source bytes and pass the separate
[saved-data audit](../../outputs/materialflow_capping_20261027/matched_readback_v4.json).
The probe starts with one **explicitly prefilled external calibration body**
and three external lids, except in the empty-source case. It does not execute
upstream preparation or filling.

| Case | Observed result |
|---|---|
| Normal, 120 Hz | Actual lid feed, seating, compression and engagement; reported closure at 23.05 s. All 120 samples of the 2 N, 1 s hold stay within 0.5 mm. Native rupture at 8.108333 N applied load. |
| Normal, 240 Hz | All 240 hold samples pass; closure at 23.00 s; rupture at 8.137500 N. |
| Weak reference connector, 120 Hz | Same control reports closure; native break occurs near 0.541667 N applied load and actual separation exceeds 2 mm. |
| Forged press feedback, 120 Hz | Nine scans replace only head-down and press-load feedback. Control reports closure at 19.10 s, but no physical connector forms; actual separation exceeds 2 mm. |
| Empty lid source, 120 Hz | Zero lid actors and zero closure claims; WAIT_LID holds for the required 5 s without creating a part. |

The [resolution check](../../outputs/materialflow_capping_20261027/resolution_readback_v4.json)
meets the prospectively recorded bounds of 0.5 N rupture-load difference and
0.5 s closure-time difference: observed differences are 0.029167 N and 0.05 s.
This checks the declared component proof invariants, not whole-plant
convergence. Connector loads are reference-model responses, not measured
hardware strength.

The pull is an explicitly prescribed external force. Its 10 mm cutoff is
sampled once per physics frame, so post-break travel can overshoot strongly
and differs between runs. Post-rupture flight and a hard stroke limit are not
qualified. The required robot-loaded Q502 tool still needs actual probe,
clamp, clearance and load-path mechanics.

## Failures retained

- `nominal_v1`: requested 120 Hz did not match `app.update()` stepping;
  145 mm nest fingers also overlapped the source rails, raising the nest and
  physically blocking lid ingress. Explicit manual stepping and a 128 mm
  finger with a positive gap fix the causes; no pose correction was used.
- `nominal_v2`: successful exploratory calibration before the strict
  integer-frame hold window was frozen; retained separately.
- The v3 four-case component suite passes its own `core_readback_v3.json`.
  Its half-step run was rejected before dynamics because reciprocal
  truncation selected 239 Hz. `matched_readback_v3.json` therefore remains
  **failed**. The corrected driver explicitly authors integer frequency;
  the complete v4 cohort was rerun, not patched into v3 evidence.

## Connected packaging integration

[native_packaging.py](../../sim/materialflow/native_packaging.py) connects
external empty bodies → actual conservative filling → the capper → measured
WEIGH → accumulation → supported held PICK. Each lane starts with nine empty
bodies, three lids and a finite 10 kg **prepared-fluid component boundary**.
It uses the previously checked dosing FMU, with new package/physics identities.

The preregistered pair compares normal operation with bounded CAP_A feedback
replacement on A000. WEIGH reads support force, body tag and geometric lid
presence, without connector truth. A loose but present lid can pass this
precheck. A downstream diagnostic pull is intended to expose that latent
defect after the same body traverses the physical stations. The pull is not
credited as a robot or completed Q502 fixture.

The first normal integrated run **failed** at 134.2 simulated seconds. Both
first bodies received 1.005859 kg. A000 formed its actual reference connector
and left CAP; B000 stalled in PUSH and entered an absorbing FAULT. There were
no recorded body falls or overlaps, and maximum material/species/declared-energy
residuals were about 3.16e-12 kg, 2.56e-16 kg and 0.00104 J. The second bodies
remain recorded work in progress, not discarded inventory. The separate
`nominal_readback_v1.json` correctly remains failed.

![Native dual-line scene paused after the retained B capper fault](../../outputs/materialflow_packaging_20261027/nominal_v1/packaging.png)

Actual failed commissioning scene: the original bodies have travelled from
the finite empty supply, received liquid, and reached the capper. This is a
partial packaging segment, not a rendering of a qualified whole factory.

The causal record shows the first B lid at signed source coordinate
0.551913 m before pusher descent. The original pusher leading face was at
0.6135 m, exactly equal to the nominal lid rear, with no descent clearance.
The approximately 1.9 mm source offset put the bar over the lid. The bar then
stalled about 3 mm above its target and applied roughly 6.6 N downward rather
than pushing behind the edge. The position indication's 3 mm tolerance could
admit that stalled height. This explains why a nominal single-fixture pass
was insufficient to establish tolerance robustness.

A fresh original-geometry B fixture without offset passes; that null is
retained. An explicit +2.5 mm first-lid reset offset, within the source-ready
window, reproduces a LOWER_PUSH timeout. The offset is applied only before
physics starts. The candidate
[capper v2 plan](../../configs/design/capping_commissioning_v2.json) adds
10 mm rear clearance and equal extra travel, preserving the final feed face,
force limits and acceptance criteria. The seven source-matched v5 tests now
pass the [independent audit](../../outputs/materialflow_capping_20261027/matched_readback_v5.json):
A and B normal, B with +2.5 mm reset offset, weak connector, forged press,
empty source, and 240 Hz A normal. All three 120 Hz normal conditions report
closure at 23.25 s and retain all 120 proof samples; the largest hold
displacement is about 3.6e-7 m. Their rupture loads are 8.116667 N. At 240 Hz,
closure is reported at 23.20 s and rupture at 8.125000 N. The
[supplemental resolution check](../../outputs/materialflow_capping_20261027/resolution_readback_v5.json)
passes with differences of 0.05 s and 0.008333 N. Nine forged scans still
produce a control claim without a physical connector, and the actual loose
lid separates. This establishes the tested component conditions, not every
possible source error or commercial closure behavior.

The [new connected plan](../../configs/design/packaging_commissioning_v2.json)
completed its fresh normal episode at **223.5 s**, with a passing
[independent audit](../../outputs/materialflow_packaging_20261027/nominal_readback_v2.json).
Its startup gate rejects the known zero-clearance geometry and requires
matching A/B/offset component evidence. Each lane completes two actual fills,
physical lid closures and measured prechecks. The same first body in each
lane travels through accumulation to supported PICK and retains all 120
samples of the diagnostic 2 N, 1 s proof. Its maximum relative displacement
is below 2.4e-7 m. All four measured prechecks pass; no body falls or overlaps
are recorded. The two completed contents per lane are about 1.005859 kg and
1.004794 kg. Additional in-process liquid and all unused dry parts remain
accounted for.

The independent auditor reconstructs 26,820 physics frames per lane and the
wet packets, mass/COM/inertia, custody and bounds, lid census, contact-derived
retention history, scale readings and per-step proof force/displacement.
Maximum balance residuals are 2.72e-11 kg, 2.93e-16 kg tracer and 0.00104 J;
recorded startup spill is 0.000398337 kg. Scale reconstruction error is zero
within the saved arithmetic, not a hardware accuracy claim.

![Native normal commissioning endpoint with filled and capped original bodies](../../outputs/materialflow_packaging_20261027/nominal_v2/packaging.png)

This is the actual paused packaging segment after its scoped endpoint. The
prepared-fluid inlet is still an external boundary, and the downstream force
is still prescribed. It is **not** completed upstream production, the actual
robot/Q502/export loop or sustained whole-factory operation. A source-matched
`forged_press_v2` episode has now completed at 223.6 s. The
[matched independent audit](../../outputs/materialflow_packaging_20261027/matched_readback_v2.json)
and [causal extraction](../../outputs/materialflow_packaging_20261027/effect_summary_v2.json)
pass. Nine scans replace only A000's head-down/load feedback. It is reported
closed and passes measured weight/lid-presence precheck, but no actual
connector forms; downstream separation reaches 14.21088 mm. B's proof passes
in both cases and its PICK arrival time is unchanged. Four fills and prechecks
per case remain as nulls. This is an application-feedback diagnostic, not a
planner or sustained production comparison. The prescribed load is not an
actual Q502 tool. See the [body/robot integration report](ROBOT_BODY_HANDLING_PROGRESS_EN.md)
for the exact timestamped path, figure and remaining work.

Raw pose/contact and wet records are authoritative for these audits. Exported
USD files preserve authored scene geometry; complete live-pose serialization
and coupled FMU/controller restart have not been qualified by these exports.

Remaining work includes a physically supported body-gripping robot and proof
fixture, good/reject/export handoffs, finite upstream recipes and shared
utilities, recovered stock and CIP/waste/repeated campaigns, actual PLC/ROS2
adapters, independent protection channels, recovery/restart and native
normal/abnormal recordings. Detector training and Random/GA/Qwen comparisons
remain deferred until whole-testbed qualification.

## Reproduction

Use the configured Isaac environment with `pixi run --manifest-path
C:/cps-envs/robot-platform/pixi.toml python
sim/materialflow/native_capping_probe.py --case nominal --output <new-folder>`.
The other cases are `weak_fastener`, `forged_press` and `empty_lid_supply`;
pass `--dt 0.004166666666666667` for the 240 Hz normal check. Existing folders
are never overwritten. Run `python -m setup.audit_capping <folders...>
--output <new-readback.json>` from the repository root.

RKA project: `prj_01M5315F5HGSWTYBAS18P17E7C`; active mission:
`mis_01M5XGBV9AJH7JVK43CM7YFPW8`. Engineering choice:
`dec_01M5Y9KP97RAPV636651YYPG7K`. It supersedes the original geometry
admission `dec_01M5Y86VA23J92RZM5FWNGH36C`, not its observations. All
observations retain component scope.

Verified managed-byte archive for the original calibration history:
`src_01M5Y8AFWGBR0NE02X1VGEXDEQ`, 47,518,454 bytes, SHA-256
`584152b8515e33587de6da6b035d18587f932ec324d6eead935db5bedc27b799`.
The failed connected run and clearance repair are later evidence, archived
separately; this source does not contain them:

| Managed RKA source | Scope | Bytes | SHA-256 |
|---|---|---:|---|
| `src_01M5Y93H15CFGXWQ05EYVT6Y32` | Original connected v1 failure, full source/raw trace, failed audit and causal contact reconstruction | 26,063,415 | `c5df2a404a9b4f495f78cc4816c2ee9c102d5d768f782383acef697a286abc36` |
| `src_01M5Y9NA9QT85FYG9YZF9V36D5` | Seven repaired v5 component cases, original mirror/offset diagnostics and source snapshots | 45,496,263 | `c1fbe5a9880d84804cdc36c297e9194ae89acdea567716c89ec0cfb285f382de` |
| `src_01M5YAGFEC0HNSQTT75Q3KH6DB` | Passing normal connected v2, part 1: macro trace, liquid transfers, source snapshots and audit | 26,593,312 | `5faa65aa53cd5da0696937efba2c1ba5ac744b1bfb98398f7418ce6498f3cd3d` |
| `src_01M5YAGJ5NWT4FYK5XPTV1A5QD` | Passing normal connected v2, part 2: all per-physics lid/contact/proof witnesses | 26,962,363 | `a8cc010ef9ab72c4e6bee59d249fc52576ac31961d5b769bff4ed2867de461fc` |

All managed stored-byte copies were read back and their hashes verified. The
last two parts must be used together for the normal connected audit. The
53,551,390-byte original combined ZIP exceeds the 50 MiB per-upload bound;
it remains local and was not uploaded. No archive here claims a completed
matched forged episode or whole-testbed qualification.

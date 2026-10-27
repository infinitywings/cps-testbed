# Original production body: connected filling to actual robot loading

27 October 2026. A coupled engineering increment now connects the original
container through the existing fluid/packaging segment and the actual UR10 to
supported Q502 receiving. The whole-testbed goal remains active; **all G0–G7
are incomplete**. Q502 inspection, unloading/export, actual PLC/ROS2 and the
full upstream/shared-utility/CIP/repeated production loop are not qualified.

## 1. What actually ran

The episode starts with eighteen finite external empty bodies and six separately
identified lids. OpenModelica supplies conservative liquid/species/declared-energy
packets from finite prepared buffers, hoses and nozzle cups. Actual opening
geometry determines which original body receives the fluid. The original body
is then physically conveyed through CAP, WEIGH and accumulation to PICK.

The actual UR10 lowers the physical dogleg gripper, closes its side jaws,
lifts the same body on underside ledges, moves it to Q502, lowers it onto the
receiver, unloads the ledges, opens and retracts. The body is not reconstructed
from a saved pose, created at the filler, attached to the tool by a constraint
or moved by a pose/velocity assignment. The independently tracked body path is
still `/World/Bodies/A000`; its actual supplied lid is LA000.

![Actual coupled native loading endpoint](../evidence/original-body-loading-20261027/packaging.png)

Actual Isaac Sim viewport after the scoped endpoint. The same filled/capped
body rests on the blue Q502 support and the open tool has moved upward. This
image shows the coupled packaging/robot segment, not a complete whole factory.
The process inlet is still finite **prepared** liquid, and the Q502 support
has not performed inspection. The actual native motor targets are not an
external ROS2 controller; `actual_ROS2_control` remains false.

## 2. Continuous identity and material evidence

The fresh episode ends at 218.1 simulated seconds. The
[final independent readback](../evidence/original-body-loading-20261027/nominal_readback_v1_final.json)
passes the declared geometry, contact, custody, command, source, clock and
material checks. It includes the original filling/capping/precheck audit with
explicit robot scope, plus a separate per-physics handling audit.

| Observation | Saved-data result |
|---|---|
| Original body/lid | A000 / LA000; eighteen body and six lid identities remain finite |
| Received liquid in A000 | 1.0058593445 kg, from the actual dosing counter/opening reconstruction |
| Fills completed before this endpoint | Two per lane; other work in progress and unused stock retained |
| Actual maximum floor lift | 145.043 mm above the source deck |
| Actual qualified ROBOT receipt | 195.9833 s, after ≥100 mm lift and stable support |
| Actual supported Q502 receipt | 212.3 s, original body released and supported |
| Controller completion after opening/retraction | 217.1 s |
| Material / tracer / declared-energy maximum residual | 6.35e-12 kg / 5.87e-17 kg / 0.00104 J |
| Body/jaw normal action–reaction reconstruction error | Zero in the saved arithmetic |
| Maximum selected-body position/velocity consistency residual | 0.5264 mm per physics step; below the frozen 2 mm bound |
| Maximum other-body displacement per 0.1 s macro sample | 4.0622 mm; below the unchanged 12 mm conveyor bound |

The 120 Hz body census, selected-body trajectory and two actual physical handoffs
are reconstructed separately from controller claims. Other bodies retain the
conveyor motion check; the faster robot path does not disable their checks.
No unrequested body may acquire robot custody in this commissioning episode.

The original lid remains seated throughout all 2,580 samples in the canonical
half-open carry interval, from actual PICK departure to Q502 receipt. The
independently reconstructed maximum rim vertical error is 18.45 micrometres,
within the declared reference seat tolerance. Its original retention connector
is not broken. This is rigid reference-model evidence, not a pressure seal,
sterility or commercial container-strength certification.

![Actual original-body path and received liquid](../evidence/original-body-loading-20261027/original_body_path.png)

Actual saved 0.1 s macro data; CSV, PDF and source hashes are beside the figure.
The mass rise precedes robot movement. The Y/Z change at the robot cell is
actual dynamics, not an animation used to supply the evidence. The audit uses
the separate 120 Hz record to check that part of the path.

## 3. Why the tool changed before this trial

The earlier solid-load fixture had no lid. A straight finger could therefore
pass its test yet touch the production lid's overhang before locating the body.
The [v4 body tool](../../configs/design/body_gripper_v4.json) uses a low body
contact, outward knee/neck and unchanged underside ledges. Its upper section
clears the actual lid while its lower contact stays below the skirt. The wider
carrier and density-derived parts give a 1.76526 kg tool. The earlier solid-load
and unloaded-arm data retain their original geometry/source identities.

PICK has a real 60 mm central deck, leaving space for the ledges to enter
under the floor. Q502 has the corresponding narrow deck and grounded support.
The arm's fixed tool carrier remains an articulation link; jaw sliders are
separately driven. The nominal arm path uses fresh URDF/native base/flange
calibration and actual motor commands. Measured joint/FK data, rather than
payload pose corrections, close the robot motion loop.

The actuator modes are 2 N closing, 0.2 N soft closing at the receiver, and
10 N opening. These are drive limits, not claims that every dynamic contact
reaction equals that number. The controller switches to soft mode only after
the receiver's tag/scale/stationary image indicates support; it opens after
the gripper load has unloaded. This avoids reproducing the earlier forced
airborne-release failure as a normal placement sequence.

## 4. Control, receiving obligations and independent custody

`HandlingControl` receives declared tag, beam, scale, jaw load/encoder and arm
motion images. `NativeRobotLoading` owns the physical mechanism and motors.
`HandlingObserver` separately derives actual support/geometry witnesses for
`PhysicalCustody`. It cannot move the robot or repair a control claim.

| Event | Canonical time |
|---|---:|
| A000 physical PICK receipt | 162.1167 s |
| Empty tool approaches selected body | 175.2 s |
| Fresh destination/grip reservation bound; pickup motion starts | 188.0 s |
| Actual source boundary departure, supported by ledges | 190.8 s |
| Controller grip claim from source-clear/load instruments | 192.5 s |
| Independent safe-lift-qualified ROBOT receipt | 195.9833 s |
| Q502 soft unloading begins | 210.4 s |
| Actual Q502 receipt after release | 212.3 s |
| Reported Q502 completion after tool retraction | 217.1 s |

The early control grip claim is not the completed safe-lift handoff: the
independent receipt deliberately requires the larger 100 mm lift and stable
support. These are different events, not an attack label or a gap with no
physical support. Both remain visible in the trace.

The Q502 reservation starts at pickup commitment. Its one-second ready
permission expires at 189.0 s, but the in-flight destination remains held until
the receiver claim at 217.1 s, 28.1 s after that expiry. Freshness expiry does
not free a moving item's slot. Sender receipts use sequenced, replay-cached
envelopes; a receipt changes control belief, not physical custody.

B000 is produced and stays in the material ledger while A000 is handled.
This one-target commissioning policy does not establish dispatch fairness,
shared-arm backpressure, a two-line robot campaign or sustainable capacity.
The measured 41.9 s approach-to-retracted-receipt interval excludes actual
inspection, unloading/export and the complete return/repeat cycle. It is not
a rated factory throughput.

## 5. Numerical reconstruction and preserved records

The first independent readback failed only the gripper load reconstruction:
the native ideal instrument sums/divides float32 tensors, while the first
auditor summed their serialized values in float64. The maximum difference is
1.813e-7 kg, about 0.18 mg. The repaired auditor explicitly reproduces float32
addition, reduction and gravity division. The consistency limit remains
1e-9 kg; the reconstructed error is zero. The float64 difference is still
reported. No native physics/controller/tolerance was changed or rerun for that
audit repair. The original failed report and log remain in the output tree;
the [portable failed report](../evidence/original-body-loading-20261027/nominal_readback_v1_failed.json)
is preserved alongside the portable final report.

The [final summary](../evidence/original-body-loading-20261027/summary.json)
uses integer canonical ticks for its exact 2,580-sample interval. The earlier
float-window diagnostic remains historical. Seventy unit/design cases pass;
the unchanged default packaging audit also rechecks the old normal/forged pair.
Static/synthetic protocol cases are not substituted for native contact data.

The process-energy account includes its declared Modelica thermal/hydraulic
stores and exchange. Robot electrical, contact and rigid mechanical energy are
outside that process ledger. Liquid is lumped in the moving body; resolved jet,
sloshing, impact spill and commercial seal behavior are not established by this
episode. USD exports remain geometry views, not verified coupled restart files.

## 6. Required next work

Implement the actual Q502 body location/clamp, separate lid-overhang probe and
measured force/displacement sequence, with explicit robot-clear interlocks.
Unload the same body to supported good/reject receiving and final export,
then repeat for both lines with finite stock, capacity and recovery. The prior
forced-release/floor-drop recovery failure is not solved by this positive
placement. Its solid calibration case is also not evidence of liquid-spill fate.

Bind the new chain to external ROS2 and open PLC/control adapters on the
canonical clock, qualify independent protection and restart, and connect finite
upstream recipes, shared utilities, recovered stock, CIP/waste and repeated
campaigns. Observation/action/knowledge permissions and all G0–G7 requirements
remain in force. Detector training and Random/GA/Qwen comparisons stay deferred.

## 7. Verified RKA custody

Project `prj_01M5315F5HGSWTYBAS18P17E7C`; active whole-goal mission
`mis_01M5XGBV9AJH7JVK43CM7YFPW8`. Current engineering direction
`dec_01M5YNV53C66XE0TQ7SX7A487G` supersedes the earlier prototype admission,
not its observations. All three sources below are required for the full coupled
readback; managed stored bytes were read and hash-verified.

| Source | Contents | Bytes | SHA-256 |
|---|---|---:|---|
| `src_01M5YP5RV154B81R0BHDK3BNAD` | Macro/source/flow/protocol/audit/figure records, including the original precision-mismatch report | 29,422,421 | `c1455187faf4cfe69336874a45e3dafeef1c5d5a4f3d7667697221afd81bd915` |
| `src_01M5YP5SBG8S50QGNP44ZXK7NJ` | Full per-physics lid/capper witnesses | 25,958,743 | `b95dc28fd091890d4dca61f377789e0a9c7f0ca6fe2233bdacd449f84aea781f` |
| `src_01M5YP5SSN41Q2D6Y2W3HA4YXB` | Full per-physics actual robot/tool/body/contact/control/custody witnesses | 18,983,213 | `d002545cce1a8d40361e92a033d0acd0ae71ee35d9c82f3440ac0002621ea6ce` |

Member hashes and receipts are in
`outputs/materialflow_robot_loading_archives_20261027`. The accepted dosing
FMU retains SHA-256
`02cad10b29d98d6ffee5ca71f9ada0ac128f6dc0bb63f1bb29fee6b7bc000a9b`
and is already preserved in source `src_01M5Y04H3MTFTHX1AYGF18MRGP`.
Source registration verifies custody, not whole-plant scientific validity.

# Same-Body Filling Integration

27 October 2026, America/New_York. Work continues under the complete whole-testbed Goal. The conservative wet component and matched native same-body filling diagnostic now pass their scoped readbacks. G0–G7 remain incomplete: upstream production, lids/closure, robot/export, independent protection/PLC/ROS2 and sustained recovery campaigns are still required.

## Physical process and boundary

The existing abstract `CAN` liquid inventory cannot establish that an Isaac container received the liquid. The new path gives the wet model one persistent owner and routes its measured outlet packet to the native body actually below the nozzle, or to explicit spill inventory when that receiving body is absent. There is no internal body creation or product-completion credit.

Each lane starts with ten kilograms of finite, accepted prepared fluid for commissioning. This initial boundary is explicit: upstream blending/thermal conditioning is not executed by this fixture. The replaceable inlet port is reserved for a later conservative upstream connection. The complete production goal still requires that connection, shared utilities, recovered stock and CIP/recovery.

The dosing network uses pinned OpenModelica 1.27.1 / Modelica Standard Library 4.1.0 components: an open buffer, a 0.3 m × 8 mm dynamic hose, a lagged feed valve, a vented bottom-fed dosing cup and an open nozzle. The hose retains about fifteen grams of liquid. The cup starts with 0.5 g and can drain approximately 0.2 g toward its 3 mm outlet-height heel before a container arrives. Nominal startup drips remain in the spill ledger.

The current model uses MSL `LinearWater_pT_Ambient`, with pressure storage and a declared 293–313 K dosing envelope. It uses the actual model density rather than silently assuming every operating liquid is exactly 1,000 kg/m³. Passive tracer has finite buffer/hose/cup inventories and conservative bidirectional upwind transport, without changing carrier properties. Its zero-flux branches use `noEvent`; values and physical states are not clipped. The species ledger interprets water as total mass minus passive tracer rather than adding tracer mass to total flow twice. Mass, tracer, internal energy, outgoing/incoming enthalpy and declared mechanical exchange have separate cumulative fields.

MSL documents the [OpenTank storage and port assumptions](https://doc.modelica.org/Modelica%204.0.0/Resources/helpDymola/Modelica_Fluid_Vessels.html) and [DynamicPipe structure](https://build.openmodelica.org/Documentation/Modelica.Fluid.Pipes.DynamicPipe.html). Exact implementation references are the pinned local 4.1.0 sources copied by the compiler; the public documentation is explanatory, not evidence that our parameter choices are calibrated equipment.

The actual 2 mm shell geometry has a 156 × 116 × 78 mm cavity, or 1.411488 L. The earlier candidate drawing used slightly different inner dimensions. New volume, liquid height, center of mass and inertia calculations use the actual shell. The drawing's 1.411488 kg capacity is a nominal value at the reference density of 1,000 kg/m³; the operating capacity uses the model density.

## Numerical failures and correction

All failed builds and raw check results remain under `outputs/materialflow_filling_20261026`. No tolerance or conservation criterion was relaxed to accept a failed result.

| Attempt | Observed failure or result | Interpretation and next action |
|---|---|---|
| v1 | Initialization divides a nonzero cup tracer inventory by a zero trial cup mass. | Invalid initialization, no dynamics result. Select explicit tank level/temperature states. |
| v2 | Initialization works; pressure-derivative nonlinear equations fail at the opening input event. | Inspect the generated equations rather than treating this as physical instability. |
| v3 | Dynamic pipe with an above-liquid cup inlet has a singular inlet-direction expression. | Use a declared submerged bottom-feed cup instead of an unbound dry inlet pressure. |
| v4 | At exact closure, the differentiated incompressible valve equation has zero coefficient on pressure derivative. | The formulation lacks finite pressure storage; use a physically weakly compressible liquid. |
| v5 | A momentum-flow state directly against the ideal closed seat cannot satisfy a nonzero solver trial; its algebraic pressure search reaches negative density. | Expose compressible storage at the valve, with the pipe momentum state upstream (`a_vb`). |
| v6 | The pipe's no-reversal assertion rejects an initial pressure transient. | A hose without an inline check valve is physically bidirectional. Match its initial pressure to buffer hydrostatic pressure. Feed/nozzle check valves remain explicit. |
| v7 | Both predeclared 30 s runs and communication-step comparison pass. | Admit this finite dosing component for native integration; full process qualification remains open. |
| v8 | Gravity-consistent candidate completes, but mass residuals of about 3.60e-6 / 2.00e-6 kg fail the unchanged 1e-6 kg limit. | Not admitted. Large zero-flow tracer-direction event load remains. |
| v9 | Explicit passive tracer transport reduces events to two per 30 s, but one communication step still fails mass conservation. | Locate a constant first-step offset in the cup; the initial RHS itself conserves mass. |
| v10 | Direct extensive mass states replace integrated level/pressure as the mass coordinates. All original physical limits pass without projection or inventory correction. | Admit the wet component after actual 0.1 s and finite-inlet dilution checks also pass. |

For v7, 0.05 s and 0.025 s communication steps use the same open interval, 2–20 s, then run to 30 s. CVODE relative tolerance is 1e-10 and the maximum internal step is 0.02 s. Maximum observed residuals are approximately 4.044e-10 kg mass, 2.334e-18 kg tracer and 5.10e-5 J declared energy. All finite stocks stay positive. The measured post-command-close tail is approximately 10.84045 g per lane. Final outlet-mass differences between the two communication steps are below 3.781e-10 kg. These are narrow numerical consistency results, not equipment calibration or full-factory convergence.

V7 remains a historical component result with SHA-256 `7f47be15282c5b23ff2e3b01ec80a6d0c0cf1f95d005f50328c3912bca590593`. It is not pooled with the changed physics/numerics below.

The current v10 FMU SHA-256 is `02cad10b29d98d6ffee5ca71f9ada0ac128f6dc0bb63f1bb29fee6b7bc000a9b`. Its 0.1 / 0.05 / 0.025 s tests have maximum residuals of approximately 4.07e-13 kg total mass, 1.05e-15 kg tracer and 9.98e-4 J declared energy. Final outlet-mass differences across all three intervals are below 5.78e-11 kg for A and 6.46e-12 kg for B. A finite 0.1 kg pure-carrier inlet per lane at 5–10 s also passes conservation and changes outlet tracer fraction. Each normal 30 s test has only the two commanded input events; a dilution run has four input events. These are component results, not sustained factory or host-performance guarantees.

Exact readbacks are `wet_check_v10/result.json`, `wet_coupling_v10/result.json` and `wet_dilution_v10/result.json` beneath `outputs/materialflow_filling_20261026`. The current [plan v7](../../configs/design/filling_commissioning_v7.json) retains the same wet criteria/FMU, adds the tested native rolling centering fixture and uses an exact integer-clock injection schedule. Wet admission compares the immutable qualified plan's wet fields and source identity, allowing separately versioned mechanical integration without relabeling the old result.

## Native mechanism and control integration

The new native fixture retains the eighteen existing external-reset body identities and connects the same conveyor ports. Travel remains at the candidate pre-seal 0.04 m/s. PhysX prismatic joints drive two force-limited centering carriages and a vertically moving nozzle per lane. Passive X-axis revolute bearings let the contact rollers roll vertically, keeping the container's weight on its support instead of lifting it with high-friction pads. This centering task is distinct from the future robot's load-bearing body grip.

The controller reads declared occupancy/index/stopped indications, actual mechanism limit indications, a full support-wrench weight instrument and wet flow/valve feedback. The ideal weight instrument sums both normal and tangential contact reactions, then subtracts the empty-body tare. A normal-contact matrix alone omits frictional support and can report a false zero load while the fixture supports the body. It receives no contents ledger or physical-custody handle. This is a declared ideal instrument model, not a calibrated commercial load cell.

```mermaid
flowchart LR
  S[Finite accepted prepared buffer] --> W[OpenModelica hose / valve / cup]
  W -->|measured outlet packet| R[Actual nozzle and body-opening geometry]
  R --> B[Same persistent PhysX body: contents / mass / COM / inertia]
  R --> T[Finite tray / floor spill]
  B -->|geometry and full contact wrench| I[Declared station instruments]
  I --> C[Filler state machine and logical guard]
  C -->|held valve command| W
  C -->|joint drive targets| M[Prismatic carriages / passive rollers / nozzle]
  M --> I
  B --> H[Unsealed CAP hold]
```

The guard currently consumes the same declared instrument sample as the station controller. Independent safety wiring, separate sensor-channel permissions and native PLC/ROS2 integration have not been qualified. The diagnostic override deliberately assumes write access after that logical guard; it is not a result for every threat model.

The sequence is index, clamp, lower nozzle, fill, close and drain the tail, retract nozzle, unclamp, then permit transport. The physical receiver is reconstructed independently from the nozzle tip and actual container opening. The liquid ledger owns contents/tracer/enthalpy. PhysX mass, center of mass and inertia mirror that received contents; body pose/velocity are not set to complete a handoff. A mass-property update that changes a body pose is an explicit failure. The visible liquid height is an accounting-driven visual proxy without collision or fluid-particle dynamics.

CAP holds the first unsealed body. A second body can fill at FILL and wait behind it. This prevents dry holds from being presented as closure or completed production. Finite lid ingress, actual closure, robot gripping/proof fixture and receiving/export remain to be implemented and qualified.

The predeclared normal/abnormal pair also includes a final actuator-command replacement on A at 2–6 s, while no body is at FILL. The surface is logged after the controller/protection calculation. Any resulting outlet mass must appear in actual body contents, a finite collector or floor spill; a false software report cannot mint a physical container. This is a diagnostic injection, not a trained strategy/adversary comparison.

Physics steps at 1/60 s; wet coupling/control scans at 0.1 s. The mass update occurs after that held wet interval, and the force-based weight sensor therefore observes a delayed physical reaction. The model does not resolve jets, splashes, free-surface slosh or liquid-relative motion inside the moving body. Its fluid energy boundary excludes a qualified jet/rigid-body mechanical energy coupling. PLC/ROS2 timing and whole upstream/campaign integration remain required.

## Current verification status

The unit/design suite passes 52 cases, including eight conservative packet, overflow/replay, numerical-account, mass-property, limit-sequence, protection and station-permit cases. Their synthetic inputs are separate from native evidence.

Native nominal v1 reached the first coupled scan but could not serialize NumPy Boolean mechanism indications. The typed instrument boundary and reference-coordinate conversion were corrected. Native v2 stopped at 21.1 s because the numerical outlet integral made a tiny signed increment while instantaneous flow remained positive: approximately -5.7e-13 kg and -7.1e-8 J. A generic packet check had incorrectly applied the same absolute threshold to quantities with different units.

[Plan v2](../../configs/design/filling_commissioning_v2.json) separates those tiny signed counter corrections from physical inventories. It keeps raw FMU counters, records a nonmaterial numerical account and does not alter body/tray/floor contents for such an increment. Per-packet limits are 1e-9 kg / 1e-14 kg tracer / 1e-5 J; cumulative limits are 1e-7 kg / 1e-12 kg tracer / 0.2 J. Larger discrepancies fail. The original global conservation limits remain unchanged.

Native v3 then exposed actual mechanism/control-interface errors. A000's normal clamp centering produced 0.01392 m/s lateral motion, which was incorrectly treated as a transport fault during CLAMP. B000 began receiving liquid, but a 0.059 mm vertical contact transient briefly removed belt reaction. The nest indication had incorrectly depended on belt support force, even while a clamp could share the load. Both controllers entered absorbing FAULT. That specific process was stopped after saving its state and decoded trace prefix; its gzip trailer may be incomplete. About 4.76 g of B000 receipt in this failed run is not accepted production.

[Plan v3](../../configs/design/filling_commissioning_v3.json) requires a stable closed clamp for 0.3 s before lowering the nozzle and allows normal centering during CLAMP. The optical/geometrical FILL index is independent of load sharing; physical support remains a separate audit. Active filling still requires a stationary indexed body. An absorbing FAULT now ends and saves the failed case directly.

The event counter also revealed over 119,000 events near 38 s. Generated event expressions locate zero-flow upwind tracer-direction crossings. One source of startup excitation was an inconsistent pressure initializer: it used g=9.81 while the MSL system defaulted to g=9.80665. Later candidates explicitly match native g=9.81; v10 also resolves the tracer event load and first-step mass discrepancy as recorded above. No whole-factory scalability result is claimed.

Native v4 used the accepted v10 fluid component and corrected phase/index logic. Both actual bodies received approximately 0.24 kg before a motion fault ended the run at 49 s. Actual native mass matched the liquid ledger and no pose setter was used, but the fixed high-friction clamping pads produced about 8 mm of lift during changing COM. This run failed its endpoint and remains preserved.

Controlled native load probes retained complete mass/COM/inertia updates and distinguished several hypotheses. A freely supported body stayed within about a micrometre of its initial height. Fixed pads lifted the body by about 8 mm using either tensor or USD mass updates. Smaller collider contact offsets and a smaller friction-correlation distance did not cure that configuration. A mass-only counterfactual did not lift, but is explicitly inadmissible as the production coupling. A requested `twoDirectional` friction comparison was invalid: the installed schema supports only `patch`, so identical trajectories cannot prove anything about an alternate algorithm. Its original record and selection correction are both retained.

Adding actual passive rolling bearings to the centering fixture kept the body within about 0.7 micrometre of its initial height over the prescribed 0.24 kg load diagnostic, while retaining full mass-property updates. Normal plus tangential reactions matched the load. Native v5 subsequently completed four full fills with an independent physical readback. Its first override run executed 39 scans, however: a floating comparison placed t=2 just below the intended boundary. Its 3.9 s physical observations remain valid within that executed scope, but the advertised four-second schedule failed and is retained separately. Plan v7 uses ticks 1200–3600 at 600 ticks/s and requires exactly 40 replacement scans. Both cases were rerun with the same frozen revised source/configuration.

## Matched native results

Both v6 processes exited zero and the independent paired readback passes, including source identity, actual opening capture, normal/tangential support, mass/COM/inertia, clock/budget, and geometric custody replay. All eighteen original bodies remain present. The first filled body in each line reaches the unsealed CAP hold; the next stays at FILL. No closed product, shipment or robot completion is credited.

| Observation | Nominal | Four-second A command replacement |
|---|---|---|
| Completed fills | 4 | 4 |
| A000 / A001 contents | 1.005859 / 1.004794 kg | 1.007066 / 1.004989 kg |
| B000 / B001 contents | 1.005859 / 1.004794 kg | 1.005859 / 1.004794 kg |
| Tray inventory | 0.398320 g | 88.970687 g |
| First A / B CAP arrival | 97.7167 / 97.7333 s | 98.0167 / 97.7333 s |
| Component endpoint | 174.0 s | 174.6 s |

The observed causal path is final valve-command replacement → actual valve/cup response → outlet flow while no body is under the nozzle → measured material transfer to the collector. Extra spill is 88.572367 g. Filled-body count and B's first CAP arrival are unchanged; A's first arrival is 0.3 s later and the endpoint is 0.6 s later. These retained nulls and small timing effects accompany the material loss. This is one deterministic diagnostic pair, not a strategy success-rate, detector result or sustained production-capacity estimate.

The maximum paired mass/tracer/declared-energy residuals are approximately 3.28e-12 kg / 3.51e-17 kg / 1.040e-3 J. Independent native mass error stays below 9e-8 kg, local COM error below 1e-9 m and inertia error below 3.5e-10 kg·m². In the nominal endpoint, average vertical reactions over the last second are approximately 10.74–10.75 N, consistent with the actual filled gross weights. The trusted readback is `outputs/materialflow_filling_20261026/matched_readback_v6.json`; it is required in addition to the simulator's endpoint flag. `effect_summary_v6.json` records the comparison. The older schedule failure is `paired_readback_v5_schedule_failure.json`.

![Actual native same-body filling component after its nominal run](../../outputs/materialflow_filling_20261026/native_nominal_v6/filling.png)

This is the paused native simulator scene after the measured nominal episode. Blue fill levels are accounting-driven visual proxies, not resolved fluid particles. Gray rollers and cyan nozzles are actual driven/passive physics components. This cropped component view does not show or qualify the whole factory. The saved USD is a geometry/pose view; live tensor mass properties and FMU/controller state are retained in the trace and are not a validated restart checkpoint.

All original sources, FMUs, failures, null effects and raw records remain preserved. Next implement finite lid ingress and physical closure to release the CAP hold, then body gripping/fixture/export. Complete upstream accepted-stock production, shared utilities, recovered-stock/CIP/waste coupling, parameter/reference plausibility and sustained fault/recovery campaigns remain required. Earlier batch energy references must be reconciled before connecting its liquid packet to this medium; an abstract `CAN` inventory is not a substitute for the physical receiver. Demand targets, safety independence, whole-system restart, modular runner/threat/knowledge binding, recordings and the English narrated walkthrough remain unqualified. Detector/search comparisons stay deferred.

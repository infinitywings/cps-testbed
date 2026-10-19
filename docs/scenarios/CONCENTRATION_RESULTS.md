# Concentration/condensation qualification — 2026-10-19

**Passed: all five frozen cases, six simulated hours, with independent property and conservation audits.**
The prerequisite base gate passed before implementation began. Source, configuration and FMU hashes are
preserved under `outputs/processnet_phase_qualification_v1`; the authoritative phase result is `audit_v2.json`.

## Results

| Case | Duration | Concentrate | Concentration | Condensate gain | Phase completion | Main-line good shipments |
|---|---:|---:|---:|---:|---:|---:|
| Module active |4800s|1.157142kg|2.001149ppm|1.710465kg|2803.8s|20.0963kg|
| Same apparatus, inactive |4800s|numerical zero|—|0.000497kg|not requested|39.1835kg|
| Half physics step |3600s|1.157040kg|2.001123ppm|1.710445kg|2803.8s|0kg at this earlier horizon|
| No heat to the module |3600s|numerical zero|—|0.000660kg|not reached|20.1056kg|
| Condenser cooling interrupted1000–1600s |4800s|1.156755kg|2.001115ppm|1.710478kg|3062.2s|19.0928kg|

The tiny inactive/no-heat collector gains come from condensation of the **initial vapour inventory** during
thermal equilibration. No-heat steam transfer is approximately3e-24kg; no concentrate is produced. This is
not a prescribed time-dependent evaporation curve. Main-line outputs are horizon-dependent batch results,
not steady-state capacity estimates or additive economic equivalents to concentrate mass.

The active/inactive physical prefix before400s is identical. Enabling the module delays B's first heating
by62.2s and gives a maximum shared cold-resource temperature difference of18.3016K against the matched
inactive control, including subsequent process feedback. Interrupting condenser cooling raises condenser
pressure by up to24.2633kPa relative to the active control and delays completion258.4s. Cooling restoration
allows the module to complete with its concentration quality intact. The phase high/low safety latch did
not trip in this case; the scheduled reset request was a logged no-op, not the cause of recovery.

Fixed controller clocks are retained while the physics step changes0.1→0.05s. Every phase transition occurs
at the same time; product mass differs0.000102324kg (about0.10g), below the predeclared20g threshold. This is
the tested trajectory's result; it is not an arbitrary-restart or universal timing guarantee.

## Independent checks

All five cases satisfy the frozen water/tracer/energy, collector, pressure/volume, custody and applicable
product-quality checks. Across them, maximum phase mass residual is2.469e-6kg, phase energy residual8.039J,
and tracer residual3.27e-20kg. The separate Python IAPWS implementation reconstructs mass/internal energy
from pressure and liquid/vapour volumes: max temperature discrepancy3.98e-13K, mass3.56e-15kg and
energy0.000203J. It also passes [IAPWS R7-97(2012), Tables35–36](https://iapws.org/technical-guidance/release/IF97-Rev.download).
These numbers establish implementation/accounting consistency, not empirical accuracy of the equipment model.

The original frozen audit calculated its checks but failed while writing a NumPy Boolean to JSON.
`audit_revision_v2` records the exact source diff and verifies every frozen source and FMU hash. Permitted
changes are native bool/float conversion and a validated versioned output filename. No equation, threshold,
experimental input or raw result changed. The original error log remains intact. Earlier compile and
initialization failures are also archived. Historical run summaries retain their pre-verification status text;
this versioned report and audit describe the subsequently verified outcome.

## Cause and recovery labels

Secondary label analysis is in `causal_labels_v2`, with its own frozen label source and declared thresholds.
For cooling loss: application1000s, removal1600s, first threshold-defined observable change in the default
four-signal view1025s, resource recovery1806s after a60s dwell, and verified module-function recovery3183s
after successful batch completion plus120s dwell. No physical high-pressure/low-liquid violation is observed.

The condenser-pressure channel crosses its own1kPa difference threshold at1059s. Adding that channel to
the default view leaves first visibility at1025s; a pressure-only timestamp is not confused with an augmented
view. These are observable-effect labels, **not detector alarms**. Module-function recovery means a completed
quality-qualified batch, not restored nominal throughput or clearance of the main-line backlog. The prior
label schema is retained alongside the clearer v2 field names.

## Current capability and limits

Observation, SP/PV/command readout, actuator writes, protection-reset access and knowledge are independently
configured. Read-only measurements cannot be admitted as silent no-op actions; absent phase controls are
not advertised by the base backend. Protection remains a separate sensor/actuation path. Twenty-nine
selected processnet and legacy plant/CIP/job component regressions pass.

The physical model uses IF97 equilibrium water vessels and steam, a ppm dilute passive tracer, and the
declared liquid approximation for shared utilities/product pump. Device parameters remain engineering
assumptions. Real-mixture VLE, empirical calibration, vacuum startup, noncondensable gases, cavitation/NPSH,
distributed boiling and native-robot/CIP operation on this new backend are not qualified. The earlier CIP
and ROS2/Isaac backend and its evidence remain available separately. No new detector or Random/GA/Qwen
ranking comparison is claimed here.

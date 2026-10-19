# OpenModelica process revision: implementation contract

2026-10-19. PI approved this stage after the HAI/NoBOOM review. Active RKA mission:
`mis_01M5AHNHFJTQJPSZTB4Y1VSYR9`. This is an implementation contract, not a passed qualification report.
The earlier low-order plant and its evidence remain separate.

## Scope and sequence

1. Actual OpenModelica supply and shared hot/cold circuits, including pressure/flow-dependent branches.
2. Explicit scan control and independent protection, normal campaigns, scoped interfaces and causal/recovery labels.
3. Frozen standalone and integrated base qualification.
4. Only after the base gate passes, concentration/condensation and its own physical/process qualification.

The new compiler runs in the isolated WSL distribution `CPS-OpenModelica-1.27.1`, installed from the
official digest-verified image; original Ubuntu/robot/GDN runtimes are untouched. Version and dependency
locks are in `configs/modelica`. The initial APT attempt timed out. The official-image path required a
current CA bundle to avoid an expired local trust-chain path; TLS/hostname verification remained enabled.
No Docker daemon or GUI is needed for this WSL installation.

## State ownership and physical boundaries

| Owner | State / boundary |
|---|---|
| Modelica supply circuit | Finite open tank, pump characteristic, filter resistance, branch valves/pipes, actuator lag/rate and minimum-flow bypass |
| Modelica utilities | Shared reservoirs, circulation pumps, parallel branch flows, finite jacket-fluid and wall heat capacity; source heat/chiller extraction and ambient exchange |
| Process model | Recipe inventories, mixing/production/CIP/effluent, product identity and custody, unless explicitly transferred to a later Modelica process module |
| Coordinator | Scan clock, cumulative flux differences, controller/protection states, campaign events and any explicitly declared inter-module transit inventory |
| Evaluator | True inventory/quality, causal effects and acceptance labels; not an automatic tester observation |

One solver owns each stored quantity. Cross-boundary material and heat are applied from **integrated
transfer counters**, with equal opposite entries and explicit clocks. Do not update a utility's energy in
both Python and Modelica. Any numerical transit buffer must be included in custody/inventory and its
delay tested under communication-step refinement. No boundary can silently discard an excess transfer.

The supply prototype uses MSL simple liquid-water equations with explicit legacy-compatible engineering
constants (rho=1000 kg/m³, cp=cv=4186 J/kg/K); these are approximations, not measured mixture properties.
Its pump has negligible fluid hold-up and a real minimum-flow return branch. Initial attempts with closed
branches and with additional pump states failed; preserve their logs rather than calling them validated.
The utility reference uses MSL IF97 water in p/h coordinates. The production qualification candidate uses
MSL constant-property water (rho1000kg/m³, cp4186J/kg/K), with independent temperature states; thermal
expansion and liquid compressibility are omitted. The prescribed-load720s comparison gives max reservoir
temperature difference0.03746K, peak-normalized flow difference2.0434% and final cumulative heat
difference0.18751%. That characterization is limited to its recorded load/pump/temperature envelope;
it is not empirical calibration or evidence for boiling. A declared100W/K pump-casing/reservoir heat path
resolves the zero-hold-up pump thermal boundary at closed branch valves. Static pipes use quasi-steady momentum/transport approximations;
water hammer and distributed pipe thermal residence are not yet qualified mechanisms.

Thermal accounting includes fluid internal energy, metal-wall energy, advected enthalpy, heat sources,
pump shaft work, atmospheric pressure-volume work and the MSL vessel port kinetic/potential terms.
These terms must be traced independently. Their inclusion verifies the selected component equations;
it is not a claim to have modeled all electrical, mechanical or chemical energy in a real factory.

## Control, protection and permissions

Preserve SP, measured PV, controller integral, unlimited output, bounded command, rate-limited command,
post-intervention/post-protection request and actual actuator position as distinct signals. Record units,
scan times, filtering and signal ownership. The PI controller has anti-windup and bumpless manual/auto
transition; physical actuator dynamics are still in Modelica.

Protection consumes its own declared sensor map, latches trips and requires an explicit reset after a
clear dwell. Controller PV modification does not implicitly modify safety sensing. Permission profiles
must independently control observation, signal/setpoint writes, control-parameter writes and protection
access. Device degradation and operator actions have separate provenance from authorized attacker actions.
The FMI wrapper is a trusted integration API, not the exposed attacker gateway.

## Campaigns and causal/recovery labels

Normal campaign specifications will include initial inventories/temperatures, demand and recipe schedules,
line staggering, benign setpoint/mode changes, planned pauses/restarts and CIP workload. A random noise
seed alone is not a different operating campaign. Preserve unreachable phase combinations as such.

Store cause application/removal, view-dependent observable response, true constraint/quality consequence,
protection actuation, resource recovery and production recovery separately. A valid intervention may have
no harmful or observable effect. Recovery means restored declared function/envelopes over a dwell;
it does not require a cyclic plant to regain exactly the same instantaneous phase as its counterfactual.
Unrecovered effects at the horizon are censored, not automatically cleared.

Matched runs keep initial state, exogenous schedules and noise streams aligned. Do not expose evaluator
labels, future quality or unrestricted internal FMI variables through a knowledge/observation profile.
The new full-plant Random/GA/Qwen comparison is not part of this base physical qualification.

## Runtime checks and qualification gates

The interactive master now uses **FMI2 Model Exchange**. Its actual analytic fixture v3 checks continuous
state/integral accuracy, discontinuous inputs, scheduled events, state events and exact reset replay.
A floating-time scheduled-event loop in fixturev1 was corrected and its failed output retained. The tested
CS network failed at84.1s in a generated dummy time-derivative system for supply pressure outputs; the same
IF97 graph completed through ME. `CoSimulation` remains a retained development wrapper, not the selected
full-plant runtime. `configs/scenarios/processnet_qualification_v1.json` freezes the base qualification
criteria; copied source/config/binary hashes accompany every formal run.

The base implementation currently couples the two legacy production recipe components and event-service
downstream to the new circuits. CIP and the native robot remain on their previously qualified backend;
their evidence is not relabelled as evidence for this backend. The third material/thermal branch is reserved
for a subsequent module. Raw concentrate is still the explicit finite-rate external boundary. The initial
process temperature gains caused prolonged HOLD after jacket-driven overshoot; the new configuration
changes heat_kp1000→2000W/K and heat_ki4→1W/(K·s). Earlier runs are retained, and formal campaigns use the
new frozen gains. A closed water valve's settling tail is delivered and counted rather than discarded.

The actual FMI fixture showed: default Euler export failed analytic accuracy; CVODE with default embedded
tolerance still failed the input-step target despite a tighter `setupExperiment` request. Embedding
`experiment(Tolerance=1e-10)` produced input-step error1.71e-9 and exact reset replay for that fixture.
The exported FMUs advertise no get/set/serialized state support. Use fresh initialization/reset only after
model-specific testing; do not invent snapshot support. ThreeTanks ran; default and modified HeatingSystem
initialization failures remain runtime compatibility evidence.

Before formal base experiments, freeze sources/configuration and criteria for independent balances,
hydraulic characteristic/pressure competition, thermal response, normal throughput/stability, negative
protection cases, functional recovery and communication-step/solver refinement. Numerical tolerances must
be justified against sensor resolution and the consequences being scored. Preserve failed criteria and
use a versioned amendment if the model or protocol changes. No concentration/condensation implementation
or new attack-timing accuracy claim precedes a passing base gate.

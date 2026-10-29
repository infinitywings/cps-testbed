# Wet-process Jacobian and FMI diagnosis — 29 October 2026

The source-loop FMI interface exports successfully, but has **not passed the
20 s physical admission**. The connected 900 s factory remains unqualified.
All G0–G7 gates and eight mission tasks remain open; detector/search work stays
deferred. The preceding [coordinate repair](WET_COORDINATE_REPAIR_20261029_EN.md)
remains valid within its tested native component scope.

## Frozen physical system

Every new execution uses `CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated`:
finite raw inventory, retained suction/pump fluid, header, bypass, two metered
retained feed paths and two finite receivers. Pump command starts at 1 s; feeds
open at 2 s and 10 s. Equations, medium, geometry, inertia, checks, actuator laws,
initial values, schedule and installed libraries are unchanged.

FMI 2 Model Exchange SHA-256:
`5639ff5a2244bde2a8ed17a16cfe81f247fea55807fb2f5ee007158d2b078dc9`.
It has 72 continuous states and 11 event indicators. The persistent owner uses
existing FMPy 0.3.32 / SUNDIALS 7.5.0 CVODE: relative tolerance 1e−9, maximum
internal step 0.02 s, output interval 0.1 s, 20,000 internal steps per output and
90 s external wall limit. Export success is excluded from physical admission.

## Six unsuccessful analytic-Jacobian compilations

| Producer | Outcome | Wall s |
|---|---|---:|
| `water_symbolic_v1` | Legacy generator rejects Jacobian A | 15.33 |
| `water_symbolic_debug_v1` | Same rejection; derivative diagnostics retained | 19.62 |
| `water_symbolic_debug_v2` | Same rejection; torn block printed | 20.05 |
| `water_symbolic_no_tearing_v1` | Same rejection with deprecated alias | 15.73 |
| `water_new_backend_symbolic_v1` | Experimental backend rejects array state-selection metadata | 13.37 |
| `water_new_backend_scalar_v1` | Scalarization exposes array-variable mapping errors | 14.18 |

The printed block involves filter and discharge-check pressure derivatives.
A manually reduced SymPy audit is affine in those two derivative seeds with
primal coefficients and outside seeds fixed. The determinant was not evaluated
at an operating point. This does not establish physical singularity, numerical
rank or a compiler defect. Other failed internal differentiation attempts do
not independently identify root causes.

The versioned [generator source](https://raw.githubusercontent.com/OpenModelica/OpenModelica/v1.27.1/OMCompiler/Compiler/BackEnd/SymbolicJacobian.mo)
rejects components classified as nonlinear. The alternative compiler backend is
experimental in the [1.27.1 release notes](https://openmodelica.org/doc/OpenModelicaUsersGuide/v1.27.1/githubreleases.html).
The installed compiler accepts its option, but these actual models do not compile.
These branches are stopped for this checkpoint: implementation failure, not
scientific refutation.

## Four unsuccessful persistent FMI integrations

| Producer | Complete output | Internal failure time s |
|---|---|---:|
| `water_me_control_v1` | Initial row only | 0.07151754 |
| `water_me_control_v2` | Initial row; exact repeat with solver statistics | 0.07151754 |
| `water_me_bdf2_v1` | 0–2.0 s, 21 rows | 2.07620910 |
| `water_me_stability_v1` | Initial row only | 0.06862198 |

All fail CVODE −1, internal work limit. Full physical endpoints and conservation
remain null. BDF2 crosses pump start and feed A opening but does not complete
feed B opening, 20 s admission or the 201-time reference comparison. Its 21.85 s
wall duration does not establish a matched-horizon speed improvement.

Baseline statistics: 20,000 steps, 31,734 RHS evaluations, 5,047 linear setups,
1,279 error-test failures and 1,328 nonlinear-convergence failures. Events and
property-domain trial rejections are zero for that interval. Neither recorded
mechanism explains this initial failure; the unique cause remains unresolved.

BDF2 changes only maximum method order five→two. Its last epoch, after the 2 s
restart, records 20,000 steps, 37 error tests and six nonlinear-convergence
failures; last step 3.26 microseconds. These cover a different interval from the
baseline. Selective stability detection restores maximum order five; 32 recorded
stability-induced reductions confirm activation, but it still fails. Neither is
adopted as a repair.

Read-only queries follow the [SUNDIALS 7.5 interface](https://sundials.readthedocs.io/en/v7.5.0/cvode/Usage/index.html).
Counters cover time since the latest reinitialization. Local-error vectors are
not interpreted after negative solver returns. Internal solver coordinates are
not accepted physical outputs.

## Initial-point probe and limits

A separate execution repeats the initial RHS and uses bounded forward trials at
relative scales 1e−6 and 1e−7, restoring coordinates after every evaluation. It
produces no physical trajectory. Three repeated RHS values agree exactly. The
bypass actuator initially moves at 5/s, so the entire initial state is not rest.

Both probes suggest lightly damped pressure/flow modes near 39,953 and
28,251 rad/s. However, complete scaled matrices differ by approximately 0.89
relatively; large negative real eigenvalues depend strongly on perturbation
scale, especially downstream feed/bypass pressure coordinates. This is not a
converged spectrum, conditioning proof or confirmed hydraulic cause. It motivates
examining pressure/flow and linearization around closed/opening valves, without
deleting inertia, checks, stocks or conservation criteria.

## Evidence and next action

The [portable index](../evidence/wet-jacobian-20261029/manifest.json) preserves
receipts, independent failed-run audits, exact readers, solver results and the
printed block. Twelve producers are terminal: six compiler failures, one
successful export, one completed point probe and four failed integrations.
The physical admission inventory has zero new passes. Ten reference/failure/
export guard tests pass. SymPy ran in the existing Windows GDN environment;
integration used isolated Linux Modelica. Exact executed sources are retained.

Full terminal archive: 4,171,423 bytes, 374 members, SHA-256
`983dcc34fb501c5ad1ace1cc520f64f167c7884d5e1535ca21e631903b187fb7`.
Managed RKA reassembly manifest: `src_01M63GN5HGYTKA3Q9GAQJDMGWA`.
All actual managed archive bytes and member hashes were verified. The preceding
mission/context is preserved separately as `src_01M63GNHNEV6MY5MT01WA84NKX`.
Operational no-promotion decision: `dec_01M63GKHQXFW4T1K834QDG7HVB`.

The new persistent source owner, bounded worker and diagnostics are not yet a
raw-source factory/robot/PLC/ROS2 integration. The English native video still
depicts the earlier prepared-inlet A/B episode.

The subsequent [transient error diagnosis](WET_TRANSIENT_ERROR_DIAGNOSIS_20261029_EN.md)
records state-wise errors, scale discrepancies and failed FMI reference checks;
a tighter native reference passes. Its next-action instructions supersede this
checkpoint's prospective localization step.

The planned localization was state-wise error during successful returns around feed opening.
Distinguish physical fast response, regularization and numerical linearization
before selecting another change. Require full 20 s source conservation and
201-time native reference checks, then stock/line controls, before another 900 s
attempt. No blanket option search or further full run is admitted here. Every
original whole-factory process, sustained campaign, CIP/recovery, control,
protection, fault and actual recording requirement remains unchanged.

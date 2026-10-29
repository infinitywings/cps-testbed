# Source transient, numerical scales and FMI equivalence — 29 October 2026

The native water-source reference remains consistent when its tolerance is
tightened tenfold. The FMI/CVODE source still fails full admission. Successful
step diagnostics localize most estimated error to pressure states; an explicit
XML-scale profile progresses further but also exposes a pressure-reference
failure and event-boundary sampling mismatch. These findings require interface
and numerical equivalence work before another whole-factory attempt.

All five producers below are terminal. The full goal, G0–G7 and all eight mission
tasks remain open. No new detector/search matrix or whole-factory video was run.
The [preceding diagnosis](WET_JACOBIAN_AND_FMI_DIAGNOSIS_20261029_EN.md) and every
original failure remain preserved.

## Frozen experiment and successful-step error observation

The same 72-state, 11-indicator source FMU is retained, SHA-256
`5639ff5a2244bde2a8ed17a16cfe81f247fea55807fb2f5ee007158d2b078dc9`.
No Modelica equation, inventory, inertia, check, actuator or physical parameter
changed. Relative tolerance remains 1e−9 for FMI executions.

| Producer | Outcome | Complete output | Wall s |
|---|---|---|---:|
| `error_window_v1` | Work limit at 0.567324 s | 0–0.5 s | 11.49 |
| `error_window_v2` | Short diagnostic completes | 0–2.05 s | 22.82 |
| `xml_nominals_bdf2_v1` | Work limit at 2.097681 s | 0–2.0 s | 30.18 |
| `xml_nominals_bdf2_v2` | Work limit at 10.177555 s | 0–10.1 s | 43.23 |
| `native_water_tight_v1` | Native source/reference checks pass | Full 20 s | 80.07 |

The first error-observation variant computes startup intervals as
target-minus-current-time. This differs at floating-point precision from the
original constant 0.1 s calls and fails earlier. The second restores the original
startup call path. Its 21 public output rows through 2 s are string-identical to
the old BDF2 prefix. An additional cached public read is present; identical
observable output is verified, not bitwise identity of every internal operation.
The first variant remains a separate failed scheduling experiment.

After 2 s, the diagnostic requests 50 outputs at 1 ms intervals through 2.05 s.
It records 72 successful solver returns in total. Error weights and local-error
vectors are queried only after a nonnegative return, following the
[SUNDIALS interface](https://sundials.readthedocs.io/en/v7.5.0/cvode/Usage/index.html).
The internal error-estimate time is recorded separately from interpolated output
time. Nothing is inferred about local-error vectors after failed solver calls.
Fine output requests change work allowance per simulated second and numerical
history, so this is not a runtime/fairness comparison or a 20 s physical pass.

Independent reconstruction confirms all 72 state weights, errors, weighted RMS
values and squared-error shares. Pressure states contribute **99.8659%** of the
mean squared-error share in the opening window: feed A upstream pressure 32.7163%,
bypass upstream pressure 29.4146% and header downstream pressure 27.4979%.
Maximum weighted RMS is 0.9771. These accepted-step observations localize the
numerical burden; they do not prove the cause of a rejected step.

The short prefix conserves primary mass/tracer/declared energy to
4.43e−12 kg / 9.42e−18 kg / 2.04e−5 J. Full physical endpoints remain null.

## Declared and runtime state scales differ

The frozen [FMU implementation excerpt](../evidence/wet-transient-20261029/fmi_interface_inspection_v1/internalGetNominalsOfContinuousStates.c.txt)
fills runtime state nominals with one. XML pressure variables declare 100,000 Pa;
some temperature and energy scales also differ. Actual CVODE metadata confirms
the runtime-scale behavior. This is a demonstrated scale discrepancy, not proof
of general FMI nonconformance or the unique failure cause.

The new optional `nominal_source="xml"` uses positive finite XML Real/declared-type
scales in exact FMI derivative/state order at initialization and existing solver
resets. Runtime scales remain the default. This explicitly changes absolute
error allocation to XML nominal × relative tolerance; it is not described as
identical numerical accuracy. No FMU state or installed runtime is patched.
The profile is scoped to the fixed-state source, not arbitrary dynamically
rescaled FMUs. XML ordering, inherited values and invalid-scale guards are tested.

The 20,000-step XML profile still fails after feed A opens. A preregistered
25,000-step control follows the observed 4.61 μs last step: roughly 21,679 steps
would span 0.1 s at that size. Its wall allowance increases from 90 to 180 s for
engineering completion. It still fails after feed B opens. The stopped epoch
contains 44,868 steps since the 10 s restart; the final call exhausts its separate
25,000-step limit. No further budget increase was made. Unequal budgets do not
support performance claims.

## Conservation alone does not establish FMI equivalence

The 102-time prefix through 10.1 s conserves primary mass/tracer/declared energy
within 3.94e−8 kg / 5.50e−18 kg / 0.00420 J. Mass, tracer, energy and flow reference
differences remain within the original limits. However, maximum pressure
difference is **16.1908 Pa at 2.2 s**, exceeding the frozen 5 Pa bound. Exact command
comparison also fails at the 1, 2 and 10 s switching boundaries. Both failures
remain visible in the independent prefix audit; full endpoints remain null.

The successful-return trace shows an output at the nominal communication boundary
followed by a localized state-event root about 2–4e−13 s later. The boundary output
therefore contains the pre-event command, while the native comparison selects
the post-event value. The generated event indicators include these time
comparisons as Boolean ±1 state indicators; they are not advertised sample timers.
This is not evidence that the adapter's near-stop snapping branch caused these
specific mismatches. No boundary observations were dropped or relabeled to pass.

The [frozen initializer](../evidence/wet-transient-20261029/fmi_interface_inspection_v1/ProcessNet_init_fmu.c)
sets the internal simulation tolerance to 1e−9. A generic explanation that the
requested tolerance was absent from the FMU's internal setup is unsupported.

## Tighter native reference

The unchanged native DASSL model completes 20 s at tolerance 1e−10. Independent
mass/tracer/energy residuals are 4.18e−11 kg / 0 / 0.000421 J, with actual receiver
gains of 1.63946 and 0.771517 kg. These are finite source receivers, not packaged
or exported product.

At all 201 common times, the tighter result matches the original 1e−9 native
reference within the frozen bounds: maximum pressure difference **0.37234 Pa**,
mass 2.76e−9 kg, tracer zero, energy 0.000431 J and flow 8.54e−8 kg/s. Commands
match exactly. This supports pairwise source-reference consistency; it is not
a universal convergence proof. The 16.19 Pa FMI discrepancy remains unresolved.

## Evidence, limitations and next action

The next concrete interface gap is callback cadence. The installed SDK confirms
`needsCompletedIntegratorStep=True`. Its `CVodeSolver.step` uses `CV_NORMAL`,
which can accept many internal steps before returning. The project master calls
the completed-step callback only after that return. The
[FMI 2.0 specification, pp.81–82](https://fmi-standard.org/assets/releases/FMI_for_ModelExchange_and_CoSimulation_v2.0.pdf)
requires notification after each completed integrator step when requested,
following state-event localization. The frozen FMU callback updates algebraics,
pre-values and nonlinear-solver history. These facts identify a protocol gap;
its numerical effect is not yet tested. Exact installed source and capability
evidence are in the [master contract record](../evidence/wet-transient-20261029/fmi_master_contract_v1/readback.json).

The [portable index](../evidence/wet-transient-20261029/manifest.json) includes exact
readers, successful-return vectors, raw partial source outputs, implementation
excerpts and independent audits. An initial audit's tautological baseline
immutability check is preserved with a limitation annotation; the corrected
reader binds the before/after baseline SHA. Initial unit tests hit sandbox temp
permissions; after using the workspace fixture directory, the relevant tests
pass. These environment failures are not physical outcomes.
The persisted final verification passes 29 numerical/interface/failure tests;
all tested source hashes remain unchanged during that verification.

Final raw archive: 7,596,737 bytes, 373 members, SHA-256
`5f27bd6af2f670ead82d8888116388f085a5afc9458bb3d4331f5c06e2d4354b`;
managed reassembly `src_01M63KMBZVVVJAPYMX6Y1BC12F`. All stored archive bytes and
member hashes were verified. The earlier archive remains preserved. Exact
preceding mission/context: `src_01M63K4ZBDAS22NZZ11DFQCNJ7`.
Operational no-promotion decision: `dec_01M63K3TYJR3887GYZYE6X3PTR`.
The copied SDK's [FMPy license](../../third_party/licenses/FMPy.txt) is retained.

The [subsequent native-transport checkpoint](WET_NATIVE_TRANSPORT_20261029_EN.md)
implements the accepted-step notification repair and preserves its still-failed
numerical control, diagnoses an out-of-domain Radau Jacobian probe, and admits
the unchanged native DASSL source through a scoped step/read interface. Its next
integration gates supersede the prospective callback-repair instruction below.

The planned next step was notification at accepted internal steps, with root
localization before notification, explicit input/communication stop times,
termination/state-change handling and a bounded total work count. Preserve the
original master and failures as separate profiles. Then repeat the unchanged
source/reference checks and define canonical event-boundary observation phases.
Do not claim this protocol repair fixes the numerical failure until measured.
Preserve physical equations and strict admission bounds. Do not
resume budget increases, another full 900 s attempt, detector/search comparisons
or whole-factory media on the strength of these prefixes. Shared thermal/CIP/
recovery, continuous native packaging/robot handoffs, actual PLC/ROS2, repeated
campaigns, fault recovery and actual normal/attack recordings remain required.

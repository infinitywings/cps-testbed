# Native source-to-line control and numerical diagnosis — 29 October 2026

The physical preparation hardware is now separate from its controller. The
original cold controller still passes its complete 20 s idle experiment and
original-reference checks. New single-line and dual-line native input wrappers
compile with 200 / 320 physical states and 10 / 16 top-level inputs.

The coupled 20 s input experiment remains **unqualified**. Its best retained
baseline reaches 2.5 s, consumes two commands and transfers 0.034565 kg of real
water into the mixing section before its wall budget expires. Stock charging
at 10 s, complete recipes, thermal release and whole-factory campaigns are still
unverified. The full Goal and all G0–G7 gates remain open.

## Hardware and control boundaries

[`PreparationLineHardware`](../../models/materialflow/CPSWetProduction.mo)
contains the original tanks, pipes, pump, connections, finite inventories and
public instrument dynamics. `PreparationLine` retains the original embedded
cold recipe as a subclass. Its 1,927 parameters and 120 selected states match
the original retained PT line. Independent 201-time comparison finds maximum
mass / energy / pressure / flow differences of 1.44e−8 kg / 0.001514 J /
0.002473 Pa / 1.98e−11 kg/s, within the original limits.

[`CPSNativeLine.mo`](../../models/materialflow/CPSNativeLine.mo) connects the
original finite water and traced-stock supplies to that hardware. The pilot
has one line and a blanked second header branch. The dual wrapper connects
both header branches to two lines; it has been compiled, without a new whole
plant run. Each line exposes six commands: water inlet, stock inlet,
recirculation, mix-to-reactor, reactor-to-buffer and buffer-to-receiver.
Two additional commands drive the shared supply pumps.

```mermaid
flowchart LR
    W[Finite W101 water] --> WP[Pump / filter / retained header]
    S[Finite S102 traced stock] --> SP[Pump / filter / retained header]
    WP --> AI[Line A metered inlet pipes]
    SP --> AI
    WP --> BI[Line B metered inlet pipes]
    SP --> BI
    AI --> AM[Two-zone preparation / recirculation / equalizer]
    BI --> BM[Two-zone preparation / recirculation / equalizer]
    AM --> AR[Reactor vessel] --> AB[Buffer] --> AC[Temporary commissioning receiver]
    BM --> BR[Reactor vessel] --> BB[Buffer] --> BC[Temporary commissioning receiver]
    T[Shared hot/cold circuits] -. pending fresh coupling .-> AR
    T -. pending fresh coupling .-> BR
    AB -. pending trace-aware dosing link .-> P[Same-body filling / closure / robot / supported export]
    BB -. pending trace-aware dosing link .-> P
```

Solid edges describe the compiled liquid network. The executed prefix covers
one line's initial water charge. Temporary commissioning receivers are not
finished packages or final good/reject exports. The older qualified native
packaging/robot episode remains a separate prepared-inlet result.

The typed latch uses actual model epochs, consumption times and applied command
outputs. Separate local level/temperature switches constrain effective commands.
These are ideal switch prototypes; activation and recovery have not been
qualified. A high-temperature safety limit does not implement recipe
temperature/hold/cooling release. Heat ports are available, while shared thermal,
CIP, drains/waste and phase/recovered-stock return still require connection and
fresh qualification.

## Startup transport failure resolved

The first three source-line attempts stop during node lookup. A browse snapshot
contains only 4,325 entries and lacks `water.raw.mass`, although its canonical
`water.raw.stock.m` is present. A later read-only run of the same binary finds
both, with equal values. This refutes the initial permanent-missing-alias
interpretation.

The stock server starts its service thread before registering all variables and
aliases. A connected socket therefore does not establish namespace readiness.
The separate bridge now emits a post-registration marker; the owner waits for
that signal before resolving nodes. XML-declared canonical read bindings preserve
types, signs and external names. They are a representation feature; they alone
are not the demonstrated root fix. The [versioned server source](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/opc/ua/omc_opc_ua.c)
and actual before/after namespace records are retained.

The final source regression passes all seven actual consumption/motor/replay
checks using the normal bridge. The final relevant Linux suite passes 69 tests.
Cleanup also holds a new invariant: an unresolved step request cannot trigger
another graceful step. Such runs stop their owned process and retain uncertain
endpoints. Earlier cases retain their original cleanup behavior and timing.

## Actual material-flow prefix

![Actual native startup observations](../evidence/wet-native-line-20261029/startup_plot_v1/partial_startup.png)

The plot uses 26 accepted public observations through 2.5 s. It is a native-data
chart, rather than a viewport recording. Model consumption occurs at 1 / 2 s;
the first public receipts arrive at 1.1 / 2.1 s. Every timestamp and publication
phase remains unchanged.

The observed path is pump command → actual RPM → header pressure → metered
water flow → mixing-section inventory. The stock header remains unloaded during
this prefix while the water header responds to charging. Mixing inventory gain
agrees with the physical inlet-transfer integral. Independent sums include all
24 fluid stocks and retained pipe/pump contents. Maximum prefix M/T/E residuals
are 3.02e−11 kg / 5.07e−18 kg / 0.000298 J. All 26 public rows agree with complete
same-run native CSV rows. Full 20 s endpoints remain null.

The two source pumps and inlet command are a fixed commissioning program. They
do not constitute a completed recipe controller, external PLC/ROS2 loop or
sustained production campaign. The local permission registry is a qualification
boundary; future attack execution must preserve intended/delivered command and
receipt distinctions without terminating a valid attack merely as a validator
error. Strategies must receive their configured public interface, not the
owner's private audit namespace.

## Preserved controls and failures

| Profile | Actual outcome | Interpretation |
|---|---|---|
| Legacy idle refactor, 1e−10 | 180 s timeout; last complete row 0.7 s | Tight profile fails completion |
| Legacy idle refactor, original 1e−9 | Complete 20 s; primary audit and original 201-time comparison pass | Legacy behavior preserved in its tested scope |
| Source-line input, 1e−10 | Timeout; public prefix 0.4 s | No full physical result |
| Source-line input, 1e−9 | Timeout; public prefix 2.5 s; actual water charge | Partial verified flow, no 20 s admission |
| Matching source-line reference, 1e−9 | Timeout; last complete row 1.6 s | No complete independent line reference |
| Normally-open bypass candidate | Input/reference both time out; public prefix 0.5 s | Not adopted as a numerical repair |
| Private OpenBLAS line input/reference | Both time out; input prefix 2.2 s | Not adopted as a plant-performance fix |
| Same source binary with private OpenBLAS | Complete 20 s; all checked 201-time metrics equal the original source | Source-scoped runtime consistency only |

The bypass candidate changes only the initial position of valves permanently
commanded open. Hardware dynamics and state counts remain. Its completed source
screen stays within original bounds, but cannot qualify the coupled line.

The optional compute experiment uses an exact Ubuntu Jammy LP64 package, extracted
inside project outputs. System libraries and alternatives remain unchanged.
One-thread configuration, package hashes, actual mapped libraries and a `dgesv_`
loader binding are recorded. [OpenBLAS documents the LP64/ILP64 distinction](https://www.openmathlib.org/OpenBLAS/docs/build_system/).
The runtime also contains internal `_daskr_dgefa_` / `_daskr_dgesl_` routines;
external BLAS substitution does not establish replacement of all DASSL kernels.
No comparative speed claim is made. The exact-source comparison covers the
declared physical metrics, not bytewise identity of every CSV field.

Immediate termination can leave an incomplete buffered native CSV tail. The
OpenBLAS and preopen last public frames lack complete independent CSV rows, so
their complete readback checks fail. Original bytes and failed audits remain;
no row is manufactured or silently repaired. The zero-step alias diagnostic has
no emitted native CSV data row, and likewise cannot certify CSV agreement.
Windows temporary-directory/import failures, an incorrect auxiliary reader path
and a transient unexecuted approval-capacity failure remain explicitly recorded.
The supported Linux checks and correct-path identity readbacks subsequently pass.

## Numerical evidence and the next diagnostic

A one-second logging-only replay of the original reference records 546 nonlinear
system calls, reaching a logged time around 1e−9 s. Small vessel-port and
filter/check-pressure systems report solutions. Logging changes overhead; these
counts are not CPU attribution or a physical endpoint.

A separate passive bridge records the first 1,000 actual ODE callbacks. It adds
no model evaluations or state perturbations. Eight calls repeat exactly the same
recorded state/time/input/mode bits; six have different returned derivatives.
The largest observed difference is 0.0012000 in derivative slot 11, whose XML
state is a circulation-pipe pressure. The capture spans internal trial calls
through approximately 0.0696 s. It includes Newton/Jacobian trials and cannot be
interpreted as accepted physical motion, pressure damage or attack evidence.
Other internal solver context was not frozen. This is evidence to investigate
inner-solve/history effects, rather than a unique root-cause verdict.

The [native DASSL source](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/c/simulation/solver/dassl.c)
and installed ABI expose its actual Jacobian callback. The callback produces
the unshifted matrix before the caller subtracts `cj*I`.
The [hybrid nonlinear solver source](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/c/simulation/solver/nonlinearSolverHybrd.c)
has its own convergence and fallback tolerances. Next passively capture a small
fixed number of actual native Jacobians and inspect scaling, variability and
stiffness before choosing a targeted precision/stability change. Do not treat
trial-matrix eigenvalues as validated physical poles.

No blind full 900 s retry, physical model reduction, further solver-flag grid,
new detector training or Random/GA/Qwen comparison is justified by this
checkpoint. Whole material/thermal/CIP/recovery, actual PLC/ROS2 and packaging
coupling, repeated feasible campaigns, required faults/recovery and native
whole-factory recordings remain required. [Portable evidence](../evidence/wet-native-line-20261029/manifest.json)
and full raw archives preserve this scope and every unsuccessful producer.

Full raw archive: 99,854,502 bytes / 4,206 members, SHA-256
`b3bafd40edf17423ad3b12e7a34e338b7d0437dfe6a9165d2f8dd0799b13442b`.
Managed reassembly `src_01M64APXKYHWDENJKT47N2K630` requires all three registered
parts; stored bytes, reassembly and every member were verified. The portable
selection contains 284 exact payloads / 12,439,547 bytes. Exact preceding mission
and stale project-status snapshots are preserved as `src_01M649K6WYBXZ5XVRT0MV9BK05`
and `src_01M64APMMG6JAAQ6Z2N8QHAQT7`. Scope decision:
`dec_01M64AEM4ZKNSDYMDKHKYEDXG4`.

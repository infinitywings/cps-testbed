# Mover coordinates and connected cold commissioning — 29 October 2026

The idle mixer and complete idle preparation line now pass their 20 s independent
audits after changing the mover's integration coordinates from mass/internal
energy to pressure/temperature. Active water and stock sources also pass, with
matched original reference trajectories. Connected **900 s v16/v17** attempts
remain unsuccessful or incomplete. The complete cold graph and the whole factory
remain unqualified.

This follows the [retained v15 failure and startup diagnosis](WET_STARTUP_DIAGNOSIS_20261029_EN.md).
The earlier native English video still shows the prepared-inlet A/B packaging,
robot and GOOD-export milestone, not this new wet graph or a whole-plant campaign.

## Causal localization

The v15 full graph exhausted its 1,800 s wall budget with a complete CSV prefix
through 7.6 simulated seconds. Exact sparse/dense IDA controls did not qualify it.
This investigation used the actual v15 equipment configuration instead of relying
on the older, different mixer-rest result.

| Source-matched diagnostic | Physical stocks | Result |
| --- | ---: | --- |
| Complete idle preparation line | 14 | Original coordinate profile exhausts 90 s wall budget |
| Mixer and circulation/return loop | 6 | Original profile also exhausts 90 s |
| Closed transfer chain with upstream zone | 7 | Completes 20 s; independent mass/tracer/energy residuals all zero |
| Mixer loop with PT coordinates | 6 | Completes 20 s; independent audit passes |
| Complete idle line with PT coordinates | 14 | Completes 20 s; independent audit passes |

The loop and transfer cuts overlap at the upstream mixer zone **in separate
diagnostic executions**. Their inventories must never be added together as a
factory ledger. The production line still has one instance of every physical
stock. Unused diagnostic ports are sealed with actual zero flow. The complete
idle-line cut retains the original inlet valves and finite pipes; pressure
boundaries behind those closed valves transfer no material. These diagnostic
boundaries are not eligible replacements for finite production sources.

Compiled parameter comparisons cover 1,927 values for the full line, 873 for the
loop and 776 for the transfer cut, with no missing parameters. The sole declared
full-idle-line difference is `startDelay: 2 → 1000 s`, keeping commands idle over
the diagnostic horizon. The subcuts have no allowed parameter differences.
Calculated parameters absent from XML were read from the actual retained
executables at verified time zero; missing values were never accepted as equal.

This localizes a sufficient idle failure configuration to the mixer loop. It does
not prove that the entire connected graph has no other numerical or control issue.

## The implemented correction

The original compiled mover integrates `dynBal.m` and `dynBal.U`, then recovers
pressure and temperature from the fluid equations. The surrounding pipes and
open inventories already use pressure/temperature/level states. For the declared
compressible liquid, pressure recovery from extensive coordinates is a potential
conditioning problem near stopped flow. This is a numerical hypothesis supported
by the controlled coordinate experiment, not a claim of a general solver defect.

[`CPSWetBuildings.PTMedium`](../../models/materialflow/CPSWetBuildings.mo) inherits
the existing `CPSWetMaterial.Medium` fluid and transport functions. It changes only
the `stateSelect` metadata of inherited `BaseProperties.p` and `.T`. The mover now
has a replaceable medium/state profile, and the pump has a replaceable mover model.
Original profiles remain selectable. No installed library is edited.

The candidate retains the same Buildings balances, passive-tracer transport,
0.5 L pump volume, nominal pressure support points, efficiency, actuator, discharge
check, suction/circulation/return geometry and initialization. It removes no mass,
energy, momentum or trace equation. The idle-line compiler metadata confirms
120 selected states in both profiles: mover `m/U` states are replaced by `p/T`,
while conserved tracer mass remains a state. All 1,927 compiled parameter
specifications and resolved values match apart from the declared idle schedule.

The native compiler still reports an alias/nominal warning and that the generated
helper `$DER.medium.p` cannot itself be a state. These warnings are retained.
Independent XML inspection confirms that `medium.p` and `medium.T` actually are
selected. This is not an instruction to suppress physical assertions or events.

The change affects numerical error allocation even at the same global tolerance.
It therefore requires renewed conservation, reference and convergence checks.
It is specific to this single-phase liquid model; it does not establish a suitable
state choice for a two-phase evaporator or a universal speed improvement.

## Completed independent checks

All new physical cuts use 20 s and tolerance 1e−9. The frozen residual limits are
1e−5 kg mass, 1e−10 kg tracer and 5 J declared energy. Independent readers sum the
individual physical inventories and actual energy inputs, and check commands,
zero boundary transfer where applicable, artifact hashes and the complete horizon.

| PT experiment | Maximum mass residual, kg | Tracer residual, kg | Declared-energy residual, J |
| --- | ---: | ---: | ---: |
| Idle mixer loop | 2.22e−16 | 0 | 2.91e−11 |
| Complete idle line | 2.04e−14 | 1.97e−40 | 5.47e−9 |
| Active water source | 2.54e−11 | 0 | 8.11e−5 |
| Active stock source | 3.85e−11 | 5.21e−17 | 1.34e−4 |

Both active sources are also compared with the previously completed original
coordinate runs at all **201 common 0.1 s observations**. The comparison covers
individual stocks, cumulative transfers, mechanical/pump energy terms, source
pressure and branch flows, with identical actual commands.

| Maximum difference | Water | Stock | Frozen limit |
| --- | ---: | ---: | ---: |
| Mass, kg | 1.71e−8 | 4.87e−9 | 1e−5 |
| Tracer mass, kg | 0 | 1.02e−14 | 1e−10 |
| Energy, J | 0.00199 | 0.000510 | 5 |
| Pressure, Pa | 0.512 | 0.890 | 5 |
| Flow, kg/s | 1.13e−7 | 1.02e−7 | 1e−4 |

Both comparisons pass. This is source-experiment equivalence over 20 s, not
whole-factory, native-body or long-horizon equivalence. Missing observation times
and nonfinite values must fail the comparison; six failure/reference guard tests
pass. The original source simulations still cost about 60 native wall seconds,
so the idle-loop improvement cannot be generalized to the entire plant. The new
idle loop's native simulation takes 0.120 s; its original run was censored at the
90 s build-inclusive budget. Those are different measurements, not an exact
speedup ratio.

## Preserved implementation and measurement failures

Nine diagnostic producers are terminal: five complete physical cuts pass, four
are unsuccessful or incomplete. All source versions, compiler logs, executables,
metadata and interrupted CSVs are retained. The two first PT builds failed due to
a protected `dynBal` modification and then a declaration syntax error. The legal
inherited-medium metadata wrapper is a separately identified execution.

The first parameter checker failed on missing calculated XML values. Its original
reader and failure record remain. Two attempted initialization-only readbacks used
an unsupported `-override=stopTime=0` form, which this runtime ignored; they timed
out and printed no parameters. They are explicitly invalid. Corrected readbacks
use the runtime-verified `-stopTime=0`, require actual printed time zero and all
requested values, and verify unchanged original executable/XML/CSV hashes.
These zero-duration readbacks are parameter inspection, never production evidence.

The [portable evidence index](../evidence/wet-coordinates-20261029/manifest.json)
contains all nine producer readbacks, the exact readers, parameter/state checks,
native parameter values, source-reference checks and invalid-attempt annotations.
Full terminal evidence: 16,483,776 bytes, 930 members, SHA-256
`e543dac45c9dfbd2254871a4ac60dd2cb2d8d3dfa466200fcf622b3873840418`;
RKA managed reassembly manifest `src_01M6365WSYM6BXF1EMY90Z00V4`. All actual
stored bytes and member hashes were verified. This archive excludes the live v16
trajectory. Its exact preceding mission context is separately preserved as
`src_01M63660BV146337K8266SEXHP`.

## Connected v16/v17 outcomes and remaining scope

The [v4 cold admission](../../configs/design/wet_production_cold_admission_v4.json)
selects `CPSWetBuildings.PTColdReference` explicitly using
`run_wet_production_bounded.py --pt-buildings-pump`. It retains the original full
38-stock graph, 900 s horizon, tolerance 1e−9, geometric/positive-inventory/mixing
criteria and at least 5 kg plus 1e−6 kg tracer receiver gain per lane. Its owned
wall budget remains 1,800 s. Independent compiler metadata confirms pressure/
temperature states in all four movers and 320 selected states in total, matching
v15. The default v16 run exhausted 1,800.0096 wall seconds; its final complete
prefix is 117 rows through 11.2 simulated seconds. The independent full-horizon
audit remains inconclusive with null receiver gains and global endpoint residuals.
The partial residuals are 6.42e−11 kg / 1.51e−16 kg tracer / 0.000326 J; these do
not qualify the missing horizon. An exact-binary IDA/KLU pilot also exhausted its
90.0216 s wall budget.

The subsequent v17 compiles the same physical source in fully implicit DAE mode.
[OpenModelica's guide](https://openmodelica.org/doc/OpenModelicaUsersGuide/latest/solving.html#dae-mode-simulation)
describes passing algebraic loops directly to IDA rather than using the default
ODE reduction. In this experiment KLU setup fails at initialization. The same
executable with a dense/internal-numerical Jacobian also exhausts its 90.0221 s
pilot budget. This does not prove that KLU alone causes the problem. All four
attempts are terminal; none has a complete physical outcome.

Generated-code inspection now provides a narrower next question. The ODE
Jacobian A has dimension 320, 2,550 structural nonzeros and 20 colors, but only
sparsity metadata, not generated analytic values. Its RHS structural matching
rank is 242; adding the integrator identity gives 320, so the lower RHS rank is
not evidence of missing equations. The DAE pattern has dimension 618, 3,510
nonzeros and a full structural matching of 618, independently cross-checked with
SciPy. Structural matching does not establish numerical rank or conditioning at
the actual initial operating point. The subsequent
[Jacobian/FMI investigation](WET_JACOBIAN_AND_FMI_DIAGNOSIS_20261029_EN.md)
preserves failed compiler builds and source integrations. Next localize transient
numerical error before another full attempt. No physical equation, inertia,
inventory, check or acceptance limit was
removed to force completion.

The [closed full-attempt evidence index](../evidence/wet-full-pt-20261029/manifest.json)
preserves all four failed/incomplete audits, ownership receipts, compiled state
choices, partial observations and the exact structural reader. Full archive:
19,580,719 bytes, 521 members, SHA-256
`eaaa901dda7dc2b8f1c0dc4c83ac215c26b099bcd8421006a9ae232c250cc718`;
managed manifest `src_01M63AJAD0PB7XWCB5RCGGBHFG`. All actual managed bytes and
member hashes were verified. The earlier archive preparation is retained locally;
the registered version also includes the supporting producer wrapper and log files.

All original whole-goal requirements remain: qualified thermal release and shared
hot/cold circuits, CIP/rinse/waste and repeated stock recovery, trace-aware dosing
into the same native bodies/lids, actual PLC/ROS2 and causal clocks/protection,
repeated campaigns/capacity, supported GOOD/REJECT export and fault recovery,
convergence/reference checks, actual normal/abnormal/attack-propagation footage
and English delivery. Detector training and Random/GA/Qwen matrices remain deferred.

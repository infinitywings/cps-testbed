# Finite accepted feed → dosing: hydraulic integration progress

27 October 2026. **Candidate implementation; not qualified.** This step replaces
a prescribed inlet fixture with actual finite source hydraulics. It does not
complete upstream blending, thermal treatment, utilities, CIP or native factory
integration. All whole-testbed G0–G7 gates remain incomplete.

## Physical connection

Each line has a finite 20 kg accepted-liquid stock, an actuated inlet valve,
a 1 m long / 8 mm diameter pipe falling 0.4 m, and an outlet check valve.
The existing dosing circuit retains its finite 10 kg prepared inventory,
buffer, hose, cup and nozzle. These initial prepared stocks are declared
component boundaries; they are not produced by an upstream recipe in this test.
Geometry and nominal valve parameters are engineering candidates, not identified
commercial equipment.

The source outlet sees the **actual dosing inlet pressure**. Its computed mass
flow, stream enthalpy and physical passive-tracer fraction drive the dosing
inlet in the same Modelica model. The interface has no artificial inventory.
Source stock and pipe debits must equal actual dosing credit, and receiver
pressure changes can reduce upstream transfer. There is no prescribed flow
override, invented pump-work credit, energy correction or stock refill.

The independent reader joins source and dosing mass, physical tracer and stored
internal energy, cumulative outlet/inlet enthalpy and declared vessel/pipe
mechanical-exchange terms. Pipe liquid and post-command valve tails remain in
their actual physical inventories. Passive tracer in the source pipe is a
declared lumped scalar transport model; this is not resolved species CFD.

## Frozen validation

The [v1 plan](../../configs/design/finite_feed_dosing_v1.json) declares 600 s
normal and receiver-blocked cases at 0.1 and 0.05 s communication intervals.
The feed valve opens during 5–450 s; normal dosing opens during 2–300 s.
The blocked case leaves the dosing valve closed. Required evidence includes:

- Source and combined residuals below 1e−6 kg, 1e−11 kg tracer and 2 J.
- Matching pressure, mass-flow and enthalpy interfaces and cumulative packets.
- Positive finite stocks, retained closing tails and actual source debit.
- At least 0.1 kg less source transfer in the matched blocked case.
- At most 0.01 kg change in transferred mass between communication intervals.
- A 300 s wall budget per case; timeout is incomplete evidence, not zero effect.

Later profiles preserve these schedules, horizons and numerical criteria, while
explicitly identifying different pipe states and initialization. Results from
changed physical/discretization versions are not pooled.

## Retained failures and candidates

| Version | Observation | Interpretation |
|---|---|---|
| Original one-node `a_vb` pipe | FMU builds; all four cases fail in initial discrete iteration, before a primary sample | Implementation failure, no physical test result |
| Two-node `av_vb` endpoints | Initialization succeeds; first communication interval exceeds 300 s and is stopped by an owned-process deadline monitor | Interrupted/inconclusive; remaining cases were not executed |
| Cold hydrostatic initialization | Initial source outlet flow is zero; all four cases reach their respective 300 s wall limits | Full FMI matrix incomplete/inconclusive; independent reader rejects qualification |

The original generated C code exposes the first cause directly: it divides the
pipe's inlet momentum-state flow by the exact-zero valve area to solve valve
pressure drop. At closed initialization that is 0/0. The
[v2 source](../../models/materialflow/CPSFiniteFeedV2.mo) retains total geometry
and ideal closure, but uses compressible endpoint pressure states so valve flow
can be solved forward. It adds no leak or clipped opening.

That first amended initialization also retains upstream-stock pressure in an
isolated downstream pipe: its recorded initial discharge is 0.09464 kg/s despite
the closed feed valve. This is a prepressurized startup, outside the earlier
0.05 kg/s inlet API envelope. The exact cause of its computational stall remains
unproven. The separate [cold-start v3 source](../../models/materialflow/CPSFiniteFeedV3.mo)
initializes pipe pressure at the receiving hydrostatic boundary and accounts for
the declared 0.4 m elevation change. It changes no state during a running case.

The current [bounded producer](../../setup/check_finite_feed_bounded.py) runs
each case in a dedicated child. The parent enforces the frozen deadline even
when an FMI call does not return, retaining partial data and a distinct external
stop result. It cannot label an unfinished case as physically passed. The
[independent reader](../../setup/audit_finite_feed.py) reports missing or
interrupted cases explicitly. The executed older reader bytes were recovered
and hash-matched after a result-file handling extension; original readbacks
remain unchanged.

A visible prefix at 340.2 simulated seconds has only three total input/state/time
events, unchanged since 300.1 s. It therefore does not support an event-restart
storm as the cause of slow advancement. A separate same-physics
[callback-timing diagnostic](../../setup/diagnose_finite_feed_solver.py) records
RHS/root evaluations and their C-call time without changing their arguments or
return values. Its first observations exceed 200,000 RHS calls by approximately
2.3 simulated seconds; numerical stiffness and solver work need further analysis.
This instrumented diagnostic is separate from the frozen qualification matrix.

The closed 300 s diagnostic ends with its last completed interval at 361.4 s:
5,517,760 RHS evaluations and 2,096,858 root-function evaluations, but only three
actual events. Measured C calls consume 143.35 s for RHS and 59.29 s for root
evaluation. The remaining time includes the integrator, Python and logging; it
cannot all be attributed to Python. The full 600 s target was not reached.

![Closed solver-work diagnostic](../evidence/finite-feed-solver-20261027/solver_work.png)

[Portable source records and hashes](../evidence/finite-feed-solver-20261027/)
retain the instrumented data and termination. A separate
[`CPSFiniteFeedReference`](../../models/materialflow/CPSFiniteFeedReference.mo)
binds exactly the same physical v3 model and input schedules for an OpenModelica
native-solver reference. Its first normal run reaches 600 s, but independent
readback rejects it: root external inputs remain zero instead of executing the
bound schedules. Only the initial cup tail leaves the nozzle, and source
transfer is approximately 7.87e−12 kg. Conservation passes, while the required
process does not occur. This original fixture and failed readback are retained.
The separate [reference v2](../../models/materialflow/CPSFiniteFeedReferenceV2.mo)
contains the plant and drives its inputs with explicit equations. It is being
checked separately; neither compilation nor a completed reference alone would
qualify the unfinished FMI matrix.

The corrected normal and blocked native references now both pass their frozen
600 s command/conservation/interface readers. A paired raw-data check also
passes. At 250 s, both source valves remain fully open: receiver blockage raises
inlet pressure from 102.863 to 104.435 kPa and lowers source flow from 0.018091
to 0.014335 kg/s. Per-lane source transfer falls from 7.943014 to 6.573806 kg over
the full case, a 1.369209 kg reduction. Closing tails of 0.003404 kg normal and
0.002373 kg blocked remain accounted for. These are component native references,
not a completed FMI or whole-factory qualification.

The same-physics Co-Simulation candidate fails all four cases in early CVODE
integration. Its native log reports relative tolerance 1e−9 despite a requested
1e−10 setting; the independent reader rejects that mismatch. A new separately
registered Model Exchange study extends only the external per-case wall budget
from 300 to 1800 s, keeping the full 600 s horizon, physical model, commands,
1e−10 solver tolerance and all physical/reference criteria. Original timeouts
remain unchanged. Obtaining a result with more compute does not qualify
benchmark scalability; numerical performance still needs improvement.

Under the separate extended budget, the complete 0.05 s normal Model Exchange
case passes physical checks and a frozen native-reference comparison at all
6000 common observation times. Maximum source/dosing cumulative mass differences
are 1.55e−9 / 1.06e−8 kg and energy differences 0.000195 / 0.001331 J. Its combined
balance residuals remain below 5.09e−10 kg, 4.65e−16 kg tracer and 0.000397 J.
The 0.1 s normal case instead reaches CVODE's internal work-step cap at
452.299867 s, before its wall deadline. The blocked 0.1 s case also hits the
work cap at 452.480964 s; its 0.05 s counterpart completes and passes its
full-case/native comparison. The complete older matrix remains failed because
both 0.1 s cases are incomplete.

The new v6 numerical adapter explicitly sets a positive, bounded internal work
allowance of 20,000 steps using `CVodeSetMaxNumSteps`, retaining all equations,
error tolerances, maximum step size, commands and physical horizons. This option
is distinct from step size and tolerance; SUNDIALS documents that it survives
reinitialization. [SUNDIALS 7.5.0 CVODE guide](https://sundials.readthedocs.io/en/v7.5.0/cvode/Usage/index.html#c.CVodeSetMaxNumSteps).

Both fresh normal cases now complete 600 s and pass frozen physical/native
comparisons. For 0.1 s, maximum dosing-counter differences are 1.41e−8 kg and
0.001769 J, below the original bounds. Every initial/primary record confirms
the requested/applied work limit and successful API return. Blocked cases and
the full step-convergence matrix still need completion; no original failure
is relabelled. See the [whole wet realization](WET_PRODUCTION_REALIZATION_EN.md)
for the next material graph and its still-unqualified scope.

## Integration boundary and next action

The original native `nominal_cycle_v2` uses its unchanged older dosing FMU.
These finite-feed candidates were not substituted into that now-closed episode.
The native original-body cycle, its raw capture and its later independent audit
remain separate evidence.

Next, finish and audit the whole 600 s matrix; diagnose any numerical timeout
without shortening the horizon or treating a prefix as success. Then connect
actual upstream recipe/thermal/quality acceptance and finite replenishment to
this hydraulic source, followed by shared-resource and cleaning paths. Full
production, physical package export, recovery and external PLC/ROS2 control
still require their own qualification. New detector/search comparisons remain
deferred.

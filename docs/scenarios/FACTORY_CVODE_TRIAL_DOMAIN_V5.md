# CVODE trial-state domain repair

The v4 normal-data attempt is retained without replacement. Seeds 192015 and
192017 failed in clean warmup at 71.4 s; all six training and eighteen completed
calibration records remain available. Nine RKA archive parts contain the full
original attempt, 372,732,270 bytes, with actual managed-copy hashes verified.

## Reproduced cause

Both seeds reproduce the same FMI derivative error in separate 180 s runs.
The last accepted evaporator pressure is 7283.240118815831 Pa. A subsequent
CVODE trial at 71.4000008684289 s proposes -238.2964798367384 Pa. The unchanged
FMU declares a continuous pressure-state range of 611.657 to 1e8 Pa. IF97 tsat
evaluation at the negative trial pressure fails; the old master maps every
callback exception to fatal RHS=-1. The production pressure trajectory has not
reached that negative value. At failure the B-line supply valve is requested
open; at the last integer sample both supply valves are closed. Seed-dependent
control switching exposes a common coupled numerical path, rather than a
Qwen request or attack-constraint violation. Exact substep switch causality is
not inferred from these integer samples.

The installed SUNDIALS callback accepts +1 for an illegal recoverable trial.
An exploratory process-local FMI-error-to-+1 diagnostic allowed both seeds to
finish 180 s. That variant is rejected for production: FMI 2 requires reset or
saved-state restoration after fmi2Error, so blindly continuing an errored FMU
instance is unsuitable.

## Implemented correction

The master derives finite positive two-sided continuous-state property domains
from the actual FMU XML, in ModelStructure derivative/state order, including
inherited type attributes. Before changing FMU time or states for an RHS trial,
it checks those domains and returns recoverable RHS=+1 for an invalid trial.
CVODE controls its internal step reduction and retry. No state value is clipped,
projected, or passed to the FMU outside the guarded domain. Any actual FMI,
programming, deadline or event-root error remains fatal under the original
exception handler. A finite rejection count and bounded first-trial diagnostics
are retained privately by the master.

An initial diagnostic applied all metadata bounds, including cumulative mass
>=0, and stalled at initialization on signed near-zero numerical roundoff; its
coordinator also failed to serialize infinite diagnostic bounds. That failed
attempt remains preserved. Production guards finite positive two-sided property
domains and leaves zero-initialized accumulated quantities under the existing
model/conservation tolerances. It is not a general guarantee that every FMU
property domain can be inferred from metadata.

## Validation and admission

Four unit checks cover state order/type inheritance, zero-accumulator handling,
rejection without projection, and finite JSON diagnostics. Independent readback
of actual production runs verifies both original failures reach 180 s with one
pre-evaluation rejection each, zero FMI errors, valid sampled pressures and
unchanged balance bounds. Their accepted prefixes exactly match the failed
baselines. Previously passing seed 192014 has no rejection and its entire 180 s
trace is exactly equal to the old-master baseline.

Full admission still requires complete 9000 s regressions for 192015/192017 and
the original 94000/94001 pump-stop cases, full physical-control/replay gates,
new normal data, refitted detectors, locked calibration before fresh holdout,
and the full matched-budget matrix. Original partitions and all failed worlds
must remain accounted for; a failed simulator run is never a zero-effect attack.
The FMU, dt, tolerances, controllers, protection, action authority and objectives
are unchanged by this repair. Runtime identity changes and requires a new
explicit study attempt and qualification; old data/model results are not pooled.

Primary references: [SUNDIALS CVODE callback contract](https://sundials.readthedocs.io/en/v7.2.1/cvode/Usage/index.html#c.CVRhsFn)
and [FMI 2 status semantics, section 2.1.3](https://fmi-standard.org/assets/releases/FMI_for_ModelExchange_and_CoSimulation_v2.0.pdf).

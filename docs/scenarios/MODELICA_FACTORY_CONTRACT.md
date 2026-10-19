# Combined FMU, CIP and native robot contract

This configuration extends the qualified base and concentration backends; it
requires its own experiments. Previous failures and accepted evidence remain
under their original output paths. Neither a compiled FMU nor a legacy robot
success establishes qualification of this configuration.

## Physical ownership and topology

The Modelica `FactoryNetwork` owns the water reservoir, pressure/flow network,
pumps, actuator dynamics, shared utility reservoirs, four jackets and their
metal walls, and the IF97 evaporator/condenser. Branches 1 and 2 serve the two
production lines, branch 3 serves concentration, and branch 4 serves CIP.
The Python process adapter owns production vessels, persistent residual films,
CIP day tank and waste tank, product queue and packaged-product custody.

Branch 4 discharges into a 6 kg vented CIP day tank. Refill hysteresis is 2–4 kg;
closing-valve flow remains in this tank and is never clipped or discarded.
The original 0.2 kg/s metered CIP charge, 2 kg wash/rinse charges, 45 °C target,
60 s circulation, 20 s rinse, 12 kg waste tank and 0.03 kg/s waste discharge
remain declared engineering assumptions. Each equipment film remains a 30 g
two-volume exchange proxy, not a cleaning efficacy or sterilization model.

CIP uses indirect heat transfer. Its recirculation contact controls the effective
conductance up to 100 W/K and requested power up to 1500 W; actual heat is the
integrated FMU output, including transient wall storage and signed exchange.
Both utility jacket/wall stores exist. The CIP cold branch has no commanded
circulation in normal operation; its stagnant thermal storage remains part of
the signed heat exchange and whole-factory ledger. Modelica utility fluids do
not mix with wash liquid. The legacy wastewater-to-utility replacement path is
explicitly absent in this topology. No recovered-water credit is reported.

All four packet fields retain their meanings: total mass, B tracer mass,
sensible energy, qualified-history mass. The last field is a label and is not
treated as a conserved species. Phase tracer is audited separately. Process
drains transfer into finite CIP waste; only measured final waste discharge is
an external loss. Initial films, all utility/wall stores, phase inventories,
day tank, queue and active robot payload contents belong to factory inventory.
Dry packaging has a separate mass ledger. FMU energy includes source, ambient,
pump work and vessel mechanical exchange with consistent reference enthalpies.
This energy boundary covers the process liquids, utility circuits, phase vessels
and their declared thermal stores. Sealed packages carry their recorded sensible
energy through downstream custody without heat exchange. Isaac validates rigid
body mass, motion and contact; robot motor electrical power and contact/damping
heat are not instrumented or coupled into the liquid thermal ledger. Consequently
process energy closure is not a claim of total plant electrical/mechanical energy
closure. Adding motor-current or thermal-contact studies requires additional
measured work/heat boundaries.

## Control, protection and recovery

Recipe scan is 0.2 s, utility/protection scan 0.1 s, phase scan 0.2 s, and CIP
control/film/drain/waste exchange scan 0.1 s. Physical coupling is 0.1 s with a
0.05 s refinement experiment; actual temperature boundaries update every physical
step. The original fine run also accelerated CIP scans and is retained as a
composite-step diagnostic; the corrected fixed-clock pair has its own frozen
source and verifies the unchanged default path. CIP leases prevent a failed or
incomplete clean from releasing equipment to production. A timeout appends an
immutable failed-cycle record. `reset.cip` is a separate operator/protection
capability; an attacker must have explicit permission to use it.

Retry requires at least one wash charge of waste capacity, supply level above
0.2 m, and utility temperature above the CIP target plus 5 K. It preserves the
actual equipment liquid, film and historical failure. A recovery drain precedes
a complete new wash/rinse sequence. Repeated requests cannot enqueue duplicate
attempts. Resource restoration, retry acceptance, completed cleaning and resumed
production are separate observable events.

## Native boundary

A persistent WSL Python process owns the Linux FMU. Windows Isaac uses a local
stdin/stdout JSON transaction bridge; there is no additional network service.
Each transaction has a monotone sequence, bounded wait and explicit result.
The last response is cached for identical replay; altered or stale requests are
rejected. Native FMU diagnostics go to stderr, separate from protocol data.

The prefix is a fresh FMU simulation with event-service handling. Native handoff
requires no active service job, a full product queue, two completed CIP cycles,
and active CIP. Prefix jobs never count as native deliveries. FMU state snapshot
support is not assumed; each independent episode reruns the prefix.

The native cell keeps the existing ROS2 Jazzy external ros2_control/JTC and
Isaac UR10 surface-gripper configuration. Package mass comes from actual FIFO
contents plus dry tare. Only the physical arrival/hold/lift/process/release/
stable-output/mass oracle may commit a delivery. Actor recycling is allowed
only after that commitment. Clock lag must stay within one process step, with
no process clock ahead of physics beyond floating-point tolerance.

An infeed fault recovery restores the conveyor drive through an explicit ROS2
operator service after a detected timeout. The same active actor and product
custody remain; no pose reset fabricates recovery. A subsequent physically
accepted delivery establishes functional recovery for that task window, not
sustained factory capacity or a certified robot safety claim.
The first repair attempt restored surface velocity but left the settled payload
stationary. A separate native contact fixture diagnoses sleep/wake behavior.
The revised repair calls the documented PhysX simulation `wake_up` operation on
the existing body and records sleep state and pose before/after; it applies no
pose, velocity, mass or gripping-force override. The full episode must still
pass the physical oracle and continuous-position audit. API basis:
[Omni Physics simulation interface](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/extensions/runtime/source/omni.physx/docs/api/python.html).

## Evidence gates

Freeze code, configuration, FMU and thresholds before qualification runs.
Require completed campaigns, valid custody, no false clean releases, finite
stocks, maximum sampled relative mass/B-tracer residual ≤1e-6 and energy
residual ≤1e-5, phase tracer residual ≤1e-10 kg. Absolute residuals must also
be reported. Nominal production and phase completion must occur; at least four
successful CIP cycles must be present. Fault campaigns must retain real failed
attempts and distinguish removal, safe retry, cleaning and production recovery.
Use matched no-retry and downstream-stop controls, and report censored recovery.
Refinement compares conserved quantities, completed cycles and phase timing;
any failed gate remains in its original directory and changes require a
versioned rationale and fresh audit.

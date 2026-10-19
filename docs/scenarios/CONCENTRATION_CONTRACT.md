# Concentration/condensation module contract

Implemented after the verified base gate v2. The five-case frozen phase qualification has passed;
see [results and exact scope](CONCENTRATION_RESULTS.md). Its evidence remains separate from the base qualification.

## P&ID and ownership

```mermaid
flowchart LR
  W[Shared supply / third valve] --> E[5 L equilibrium evaporator]
  H[Shared hot loop / third jacket] --> E
  E --> V[Compressible check-valved steam restriction]
  V --> C[10 L equilibrium condenser / collector]
  C --> K[Shared cold loop / third jacket]
  E --> P[Liquid product pump]
  P --> R[Atmospheric product receiver / custody ledger]
  A[Recipe line A] --- H
  B[Recipe line B] --- H
  A --- K
  B --- K
```

The third supply branch now connects physically to the evaporator. Its flow is internal to the monolithic
Modelica network, so it is not also counted as an external drain. The receiver's measured mass/energy/tracer
counters are the only new product-out boundary. The condenser retains its finite collected inventory;
condensate is not silently returned to the supply tank. Two different physical thermal ports couple the
evaporator and condenser to the hot and cold jackets.

Each vessel instantiates MSL `EquilibriumDrumBoiler` with IF97 saturation properties, dynamic mass/internal
energy, pressure and liquid-volume states, and2kg metal at500J/(kg·K). The initial liquid volume is1L in each;
initial pressures are20/15kPa absolute. These are prepared vacuum initial conditions. Finite jacket/wall
energy is initially at25°C and can exchange heat during idle; the preparation is not an unmodelled state reset.

The steam valve uses its documented compressible/choked-flow formulation, nominal1g/s at5kPa drop and20kPa
inlet pressure, with saturated-vapour nominal density. Its flow is solved from physical pressure and opening.
The product pump has a prescribed speed/flow-head characteristic and shaft work in the ledger; the
single-phase water approximation is used for this liquid component after a zero-flow IF97 initialization
failed. Cavitation, NPSH margin, vacuum preparation work/noncondensable gases and distributed boiling films
are not established by this prototype. The hydraulic transfer approximation assumes suitable suction
conditions; it is not an equipment-selection or installation guarantee.

## Material and thermodynamic assumptions

The charge contains3e-6kg of a nonvolatile passive tracer, initially a few ppm and diluted to about1ppm by
fill. The target is2ppm. The water-like carrier's properties neglect the tracer's effects on density, heat
capacity, boiling point and phase equilibrium. This dilute approximation is explicit; the old fictitious
recipe ingredient B is not used as real thermodynamic data. There is no multicomponent VLE claim.

The standard drum includes metal mass in `m` and absolute-temperature metal energy in `U`. Fluid inventory
subtracts constant metal mass; energy uses a consistent273.15K metal reference offset. Tracer advection
is counted in a separate conserved ledger; it is not merged with the recipe-B tracer.

The property audit uses a separate Python implementation (`iapws1.5.5`, hash-locked) and reconstructs fluid
mass/internal energy from pressure and liquid/vapour volumes. It verifies the published IAPWS table points,
then the simulated saturation states. See [IAPWS R7-97(2012), Section8, Tables35–36](https://iapws.org/technical-guidance/release/IF97-Rev.download).
The original PDF is archived under `outputs/processnet_reference_sources`, SHA256
`c92f887e989cbf074af1fa982083dc54195d57691eab4fbc950ef6098d4cf1f4`.
This verifies numerical/property consistency, not empirical process accuracy.

## Controller and I/O

Sequence: IDLE → FILL → CONCENTRATE → READY → DRAIN → COMPLETE. Fill closes at3kg measured liquid;
actual valve-closing tail is conserved. Concentration stops at2ppm; after5s, the product pump drains to
0.35kg heel and then stops with its physical tail. The nominal pressure regulator targets20kPa. Independent
protection uses true pressure/liquid inventory, latches above40kPa or below0.2kg, closes heat/feed and stops
the product pump. Explicit reset only succeeds after the safety conditions clear. It can request steam
discharge to the condenser; that path is not a certified relief system.

| Signal / interface | Unit | Layer / availability |
|---|---|---|
| phaseP, phaseCondP |Pa absolute|Ideal declared pressure observations; selectable by profile|
| phaseT, phaseCondT |K|Ideal temperature observations|
| phaseX |kg tracer/kg liquid|Optional ideal concentration observation; absent from the default view|
| command.phaseSteam, command.phaseDrain |0–1|Process actuator requests, before independent protection|
| command.hotValves[3], command.coldValves[3], command.waterValves[3] |0–1|Shared resource branch requests|
| reset.phase |0 or1|Separate protection permission; fractional values rejected|
| phaseM/E, liquid volumes, receiver/tracer counters |kg/J/m³|Trusted accounting/evaluator state, not automatically attacker-visible|

The base backend does not advertise absent phase controls. Observation and action profiles are independent
of the knowledge dictionary. Recipe and phase controllers scan at0.2s; utility/protection controllers at0.1s.
These clocks remain fixed in the0.1/0.05s physical-step comparison. Protection transitions and reset pulses
are recorded at their scan time; general telemetry remains1Hz.

## Qualification and retained failures

The predeclared `concentration_qualification_v1.json` covers active/inactive matched runs, fixed-clock
refinement, no-heat negative control and condenser-cooling-loss recovery. Criteria include independent
factory/phase/tracer/collector balances, property reconstruction, pressure/volume domain, concentration
quality/custody, positive pump work, and cross-line heating/cooling effects.

Development v3 and the matching frozen active case complete at2803.8s and give1.157142kg product at2.001149ppm, with1.710465kg condensate gain.
Its maximum phase mass/energy residuals are1.77e-6kg/3.03J; independent property reconstruction errors are
about3.55e-15kg and9.90e-5J. The complete frozen-study results are linked above. Earlier compile,
initialization and JSON-serialization failures are preserved. The auditor's scalar-conversion correction
changes JSON representation only; the frozen equations and acceptance thresholds remain unchanged.

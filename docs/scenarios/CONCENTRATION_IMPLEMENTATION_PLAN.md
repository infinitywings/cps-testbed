# Gated concentration/condensation implementation plan

2026-10-19. Historical plan written before the base gate passed. The gate has since passed and the module
is implemented under separate qualification; [the implementation contract](CONCENTRATION_CONTRACT.md)
supersedes this plan's provisional status and parameters. No empirical fidelity claim is made here.

## Selected mechanism and boundaries

Use `Modelica.Fluid.Examples.DrumBoiler.BaseClasses.EquilibriumDrumBoiler` with MSL `StandardWater` for
an evaporator and a condenser. The installed MSL source was read in full: two-phase equilibrium, states
pressure and liquid volume, saturated liquid/steam port enthalpies, finite metal heat capacity, dynamic
total mass/internal energy, and subcritical-domain assertion. Its cited drum-boiler literature is provenance
for the library component, not a claim that this project reproduced that paper's experiments.

The two components connect by a check-valved steam restriction. Evaporator pressure sets the saturation
temperature; insufficient condensation raises condenser pressure and reduces steam throughput. A vacuum
initial condition is explicitly prepared before the campaign. No noncondensable-gas ingress, vacuum-pump
efficiency, detailed film boiling or multicomponent VLE is implied. The initial condition is not evidence of
a simulated atmospheric-to-vacuum startup.

The initial prototype is an interchangeable processing module on the reserved third water/hot/cold
branches. It competes with both existing production lines. This allows qualification of its effects without
changing the already frozen recipe semantics. A later recipe adapter can substitute it for a line's thermal
processing stage. Its hot and cold load temperatures must be distinct: evaporator and condenser temperatures
are not the same physical port.

Use a dilute, nonvolatile passive tracer in the aqueous charge, at ppm concentration. Water properties
remain the explicit dilute approximation; tracer has no boiling-point, density or heat-capacity effect.
The old fictitious recipe ingredient B is not reinterpreted as a real volatile chemical. Keep a separate
tracer-conservation ledger and label concentration quality as model-defined, not measured chemistry.

## Provisional equipment and controller

- Evaporator:5L vessel with about1L initial liquid; fill to about3kg, then evaporate about half of the water.
- Condenser/collector:10L finite vessel with about1L initial liquid. Collect condensate in inventory.
- Initial evaporator/condenser pressures:20/15kPa absolute (about60/54°C saturation), allowing heat from
  the existing75°C loop and heat rejection to the20°C cooling loop. Final values must be frozen before tests.
- Dynamic wall and utility-jacket capacity, actual steam valve, pressure-dependent flow and product pump.
- Sequence:FILL → CONCENTRATE → READY/DRAIN → COMPLETE. Independent low-liquid and high-pressure/temperature
  protection closes heat/feed and stops inappropriate transfers. Explicit reset is distinct from process control.
- The physical product pump is required to discharge from vacuum to an atmospheric receiver. Do not prescribe
  an unexplained pressure-uphill liquid flow or omit its work/advected energy from the accounting.

The original standard-library drum's `m` includes metal mass and `U` includes absolute-temperature metal
energy. Subtract the constant metal mass when reporting fluid inventory; use a consistent energy-reference
offset. These are accounting definitions, not removal of physical thermal capacity.

## Required validation after implementation

Freeze the detailed model/configuration and independently verify water/tracer/energy balances, positive
liquid/vapour volumes, pressure/saturation-temperature consistency, accumulated steam versus condensate,
concentration ratio and transfer custody. Verify a no-heat negative case, a blocked-steam or cooling-loss
case, a paired shared-resource run, recovery/censoring and communication/solver refinement. Separate
pure-water thermodynamics, dilute-tracer approximation and uncalibrated device coefficients in every report.

The base gate is a prerequisite. If phase-change experiments fail, retain them and repair the physical or
numerical cause; do not silently substitute a prescribed evaporation-rate curve.

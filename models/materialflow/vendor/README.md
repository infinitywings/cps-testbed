# Private MSL vessel adaptation

`CPSTraceVessels.mo` derives from Modelica Standard Library 4.1.0
`Modelica/Fluid/Vessels.mo` (Modelica Association and contributors, 1998–2025).
The original is licensed under BSD-3-Clause; see `LICENSE_MSL.txt`.
Original UTF-8 source SHA-256:
`5ff678db1858fd31004b12dfdb2ed1027a296439222323a1a709713b9374affc`.

The copy has its own package name, explicit parent-package imports and internal
BaseClasses references. Its sole
equation change encloses the **complete product**
`ports[i].m_flow * actualStream(ports[i].C_outflow)` in `noEvent`.
The upwind trace flux, transport in both directions, stock equations, geometry,
momentum, physical valve/level events and zero initial tracer remain unchanged.
No flow threshold, leakage, smoothing or concentration clipping is added.

The original connected model's bounded event log identified repeated sign events
at the two passive mixer returns near 1.06e-8 s. Generated C specifically shows
these events in the tank trace-flux equation, while the pipe uses `semiLinear`.
The product is continuous at zero flow. Modelica Language Specification 3.6
[section 15.3](https://specification.modelica.org/maint/3.6/stream-connectors.html#actualstream)
explicitly permits `noEvent` around the whole flow-times-actualStream product.
This is a candidate numerical adaptation requiring fresh physical validation,
not evidence of a general compiler defect or equivalence to earlier native runs.

The installed MSL and `CPSWetMaterial.mo` remain unchanged. The wrapper subclasses
in `CPSWetProduction.mo` separately allow zero `mC_scaled` metadata bounds for
initial pure water, without injecting trace mass.

`CPSTraceMachines.mo` analogously derives from MSL 4.1.0
`Modelica/Fluid/Machines.mo` under the same license. Its original/adapted digests
are in `machines_provenance.json`. Only package/import names and `noEvent` around
the complete continuous advective enthalpy/component/trace flux products change.
The later exact-executable diagnostic identifies pump trace-flux sign events
after the vessel events were removed. Pump curve, power, finite volume, state
balances and shaft-speed semantics are retained. Neither private copy changes
the installed MSL or removes physical level/check-valve/controller events.

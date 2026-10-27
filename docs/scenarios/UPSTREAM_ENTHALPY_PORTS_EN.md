# Upstream-to-dosing energy and species interface

27 October 2026. **Component checks pass; whole-plant/native integration is still
pending. All G0–G7 gates remain incomplete.** This work does not change the wet
model used by the retained native robot episode.

The subsequent [finite accepted-feed integration](FINITE_ACCEPTED_FEED_PROGRESS_EN.md)
adds actual source-tank/valve/pipe hydraulics with receiving-pressure feedback.
Its original initialization failure and later timeout remain retained; the new
cold-start candidate still needs a complete independent qualification. The
passing enthalpy fixture below does not qualify that changed hydraulic system.

## Why temperature alone is insufficient

The legacy upstream stock uses constant-property water with cp=4186 J/(kg·K)
and sensible energy relative to 0 °C. The admitted dosing carrier is MSL 4.1.0
`LinearWater_pT_Ambient`, whose reference properties come from IF97 at 25 °C and
101325 Pa. These are different water-property approximations. At equal
temperature their specific enthalpies need not match. Passing temperature and
crediting the source's joules would therefore introduce an unrecorded boundary
energy discrepancy.

[`CPSLiquidPorts`](../../models/materialflow/CPSLiquidPorts.mo) composes the
unchanged conservative dosing hydraulics. It inverts the receiving medium's
enthalpy function at the **actual connected inlet pressure**, then supplies that
temperature to the existing mass-flow source. The source transports the supplied
specific enthalpy itself. It adds no correction heater, energy clipping or stock
reset. Assuming atmospheric pressure would miss the submerged inlet's pressure
contribution.

## Measured component results

The independently read property grid contains 15 actual points: 20–40 °C at
100, 103 and 106 kPa, using the pinned OpenModelica 1.27.1 / MSL 4.1.0 runtime.

| Quantity | Maximum observed difference | Frozen bound |
|---|---:|---:|
| Upstream enthalpy vs IF97 | 0.354043% | 1% |
| Dosing-carrier enthalpy vs IF97 | 0.019955% | 1% |
| Declared upstream density vs IF97 | 0.783727% | 1% |
| Dosing-carrier density vs IF97 | 0.098591% | 1% |
| Mapping temperature difference | 0.0727415 K | 0.25 K |
| Enthalpy inverse/forward roundtrip | 1.019e−10 J/kg | 1e−6 J/kg |

The upstream density is the declared 1000 kg/m³ constant in the hash-verified
compiler snapshot, compared with actual IF97 outputs; it is not an additional
CSV observation. These approximation bounds apply only to the declared liquid
envelope and do not certify an industrial formulation.

Separate fresh FMI runs use 0.1 and 0.05 s communication steps for 30 s. Each
lane receives a finite prescribed 0.1 kg packet carrying 2e−7 kg passive tracer
and 10465 J during 5–10 s. The actual FMI inlet counters match that independently
integrated source: maximum energy-packet error is 2.692e−10 J and actual inlet
specific-enthalpy error is 1.164e−10 J/kg. Maximum global mass/tracer/declared-energy
residuals are 7.07e−13 kg, 1.414e−16 kg and 3.234e−7 J. The outlet-mass difference
between communication steps is below 4.3e−11 kg.

Both runs pass the unchanged 1e−6 kg / 1e−11 kg / 2 J stock-conservation limits.
The compiled candidate FMU SHA-256 is
`cfdb20e16566bc12aabfb7c1076dbf45e29b90d42a007430fd15c95bf6c58c82`.
The [portable component readbacks](../evidence/enthalpy-ports-20261027/) retain
the source/plan identities and both results.

## Species and provenance remain separate

Physical species are water and passive tracer T. The accepted B stock is a dilute
2 ppm aqueous source; a 30% B-feed share yields 0.6 ppm T. B-feed origin, batch
origin and thermal-history labels remain separate bookkeeping. The old inventory
channel representing B-feed mass cannot be passed directly as physical tracer.
`LiquidInlet` rejects a feed-share value such as 0.3 in the ppm-species field,
and rejects temperature substituted for J/kg.

The API's broad numerical input bounds do not qualify every admitted input.
Physical acceptance remains limited to the tested property envelope and source
fixture; a future upstream stock controller must enforce its own measured
temperature/composition/acceptance conditions before transfer.

The initial 10 kg/lane is still declared prepared component inventory. The test
source is a finite prescribed boundary fixture, not an implemented upstream
recipe or stock receiver. Complete integration must debit the exact same packet
from finite accepted upstream stock, retain pipe/pump/valve-tail inventories,
apply actual backpressure, and connect recovered B302 stock through S102 to both
production lines. Shared utilities, CIP, repeated recovery and actual PLC/ROS2
control remain required.

## Preserved reference-fixture failure

The first static property fixture compiled successfully but omitted 45 required
CSV columns after parameter optimization. Its observability audit remains failed
and inconclusive; successful compilation did not establish the reference result.
A separate zero-shift runtime-input fixture makes all quantities observable while
retaining the same grid, media and numerical criteria. Both original and repaired
build directories are preserved. The component checks neither reclassify that
first result nor qualify the native whole factory.

Managed source `src_01M5ZGWG7YWTWBKTTCSM8E547Y` preserves the complete original
and corrected component records: 2,152,061 bytes, SHA-256
`645334ec95447493a2bd4edf27b415c31c061938dc94572601b23e1003d0bf86`.
All 47 ZIP members and the stored artifact bytes were verified.

# Whole wet-process realization and connection contract

27 October 2026. **Design under implementation, not a qualified whole plant.**
This realizes the existing [material chain v2](MATERIAL_CHAIN_V2_EN.md) and
[whole-testbed goal](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md). The current native
two-order prepared-inlet commissioning evidence remains separate. Configuration:
[`wet_production_realization_v1.json`](../../configs/design/wet_production_realization_v1.json).

## Continuous process graph

```mermaid
flowchart LR
  W[W101 finite water / pump / filter / shared header] --> WA[Metered water A]
  W --> WB[Metered water B]
  S[S102 finite accepted aqueous B stock] --> BA[Metered B A]
  S --> BB[Metered B B]
  WA --> MA[Two-zone mixer A]
  BA --> MA
  WB --> MB[Two-zone mixer B]
  BB --> MB
  MA --> RA[Heat / hold / cool A]
  MB --> RB[Heat / hold / cool B]
  RA --> A[Accepted buffer A / dosing]
  RB --> B[Accepted buffer B / dosing]
  A --> P[Original bodies / lids / closure / checkweigh]
  B --> P
  P --> R[Shared UR10 / Q502 / supported receiving / export]
  RA --> RW[Finite RW103 rework]
  RB --> RW
  RW --> E[E300 evaporation]
  E --> BC[Finite cooled B302]
  BC --> S
  E --> C[C301 / finite condensate / external non-product water]
  W --> CIP[Finite CIP601 / isolated wash and rinse]
  CIP --> MA
  CIP --> MB
  CIP --> RA
  CIP --> RB
  CIP --> A
  CIP --> B
  MA --> X[Finite WASTE602 / supported external waste receipt]
  MB --> X
  RA --> X
  RB --> X
  A --> X
  B --> X
```

The shared hot circuit serves both reactors, E300 and CIP. The shared cold circuit
serves both reactors, C301 and B302. Indirect heat ports preserve fluid separation;
utility water is not product or wash liquid. Metal-wall and fluid stores, pump
work and declared mechanical terms remain in the energy boundary.

## Equipment choices and corrected legacy placeholders

- **Raw receiving and metering:** W101 and S102 are the finite bulk inventories.
  The old four 100 kg local feed pots had no distinct purpose for a 20 kg mixer;
  replace those legacy placeholders with actual metered valve/flow/pipe branches.
  This retains preparation and makes shared-header constraints physically visible.
- **Mixing:** use two finite connected zones and driven recirculation, with a
  physical return. Pure perfect mixing independent of agitator state would make a
  mixing actuator attack ineffective by construction. Exact exchange hardware,
  hold-up and mixing-time acceptance still require qualification.
- **Thermal conditioning:** retain 30 L vessels for the 20/18 kg candidate batches,
  direct heat ports and public heat/hold/cool state machines. These are synthetic
  thermal procedures, without a pasteurization or biological validation claim.
- **Accepted buffer/dosing:** distinguish 24 L geometric capacity from the
  admitted 10 kg operating inventory. The existing valve/hose/cup/nozzle assembly
  is the metering stage; an extra 2 kg pot cannot be added merely by counting the
  legacy D tag. Reactor discharge pauses on measured buffer headroom while its
  remaining liquid stays physically in the reactor.
- **Rework:** the old 20 kg receiver cannot accept a complete 20 kg bad batch on
  top of retained stock. A 30 kg geometric / 27 kg usable candidate is based on
  batch, residual, phase-transfer and freeboard allowances. Reservations and real
  pressure/headroom must still prevent unaccounted overflow; no capacity is yet
  validated by this design note.

All changed geometry/media require new component and native admissions. The
earlier configurations and results are not rewritten.

## Material, energy and quality authority

[`CPSWetMaterial`](../../models/materialflow/CPSWetMaterial.mo) adds common MSL
fluid ports, a finite tank, a retained valved pipe and a real heat port. Physical
water/passive-T use MSL trace-mass `mC` transport. B-feed share, batch origin,
thermal history and reported controller acceptance remain separate labels.

The primitive 60 s reference transfers actual fluid from 20 kg at 2 ppm to a
5 kg water inventory through an initially water-filled pipe, with 1000 J supplied
through the heat port. Independent readback finds maximum global residuals
3.34e−12 kg, 7.02e−18 kg tracer and 5.79e−5 J. Actual receiver tracer gain is
7.15e−7 kg. Eighteen property points cover 20–65°C and 97–108 kPa: adding passive
trace leaves the base water EOS unchanged, with maximum IF97 density/enthalpy
differences 0.636% / 0.032%. These are primitive and property checks, not complete
process, empirical equipment or native-equivalence results.

MSL warns that a zero initial pure-water tracer is below its scaled-mass epsilon
metadata bound. The raw warning is retained. No fictitious tracer floor, clipped
state or added chemical mass is applied; the independently read physical trace
inventories are nonnegative within the frozen numerical tolerance. Resolve the
zero-trace state-domain metadata explicitly before claiming general FMI robustness.

The new nC=1 medium cannot directly borrow nC=0 native dosing admissions. Either
qualify an explicit medium/port adapter or construct and qualify trace-aware
dosing with unchanged mechanical geometry. Verify concentration-front and rinse
transients as well as steady mass/energy; do not transport tracer twice.

## Public procedure and protection boundaries

| Procedure | Public measurements and commands | Independent required evidence |
|---|---|---|
| Charge/mix | FIT totals, level/weight, zone analyzers; metering and recirculation drives | Actual raw-stock debit, zone composition spread and all pipe/valve tails |
| Heat/hold/cool | Temperature/level, elapsed declared hold, utility commands | Actual temperature history, heat-port transfer, wall/utility stores and separate treatment labels |
| Accept/discharge | Analyzer/temperature/readiness and measured valve feedback | Actual grade, retained reactor/buffer inventory, pressure/flow and finite capacity |
| CIP/rinse/restart | Isolation/presence, supply/return temperature and analyzers, drain/wash drives | Same physical path, heels/films, finite wash/waste, measured residual and successful restart |
| Recovery | RW103/B302/S102/condensate levels, grade/temperature, pressure and valves/pumps | Incoming tracer advection, nonvolatile split, latent/sensible energy, finite destinations and repeat without reset |

Controller belief may be wrong. Actual product grade/treatment and material
custody belong to the evaluator, and must not secretly control pumps, belts or
readiness. Protections use their own declared signals and remain configurable
independently of attacker observation/action/knowledge privileges.

Initial conditions contain finite ingredients and explicitly budgeted water
heels, films and pipe contents. They contain no credited finished product.
Startup priming, formulation adjustment and recipe-change purges must follow
actual metered paths to rework/waste. Bottom drains must have physically declared
heights; a real heel cannot be erased because a CLEAN timer expires. Normal
campaign yields and order counts must include these losses before qualification.

The production/cleaning state sequence is charge → mix → transfer → heat → hold
→ cool → measured accept/quarantine → discharge/hold-for-headroom → drain/rinse
→ cleaning qualification → restart. Parallel lines retain their own states,
while shared utilities, raw stocks and robot/receiver reservations couple them.
Physical stock and cumulative counters never reset at a recipe transition.

## Implementation and freeze order

1. Finish the fixed full-horizon numerical/resource checks and trace-aware port
   qualification; preserve all old failures and wrong-input fixtures.
2. Implement raw shared supply, two mixing zones, reactor and accepted buffer as
   one connected material graph. Validate startup water, recipe grade, thermal
   history, actual actuator effects, pressure/heat coupling and receiver blocking.
3. Add physical CIP/drain/waste and recovered-stock/condensate routes before
   sustained whole campaigns. Freeze nonvolatile phase behavior and finite
   external receipts; no fixed tracer recharge or implicit infinite sink.
4. Connect the actual PLC/ROS2/control/protection/clock adapters and existing
   original-body cell under fresh source-matched admissions.
5. Freeze whole-campaign stocks, orders, demand, horizon and acceptance before
   at least two full cycles per line, recipe changes, cleaning/recovery and the
   required phase repeats. The proposed 40/50 kg/h remains unqualified; two
   deliveries cannot establish or justify a sustainable demand.

The property study above covers density and enthalpy; it does not qualify every
transport coefficient or abnormal operating point. Before pressure/flow or
thermal-attack conclusions, freeze and check viscosity/transport sensitivity,
actual world/port elevations and the complete actuator-permitted domain. An
out-of-domain or incomplete simulation is censored evidence, not physical harm.

The whole-factory gates, fault/recovery requirements and deferred detector/search
policy remain unchanged.

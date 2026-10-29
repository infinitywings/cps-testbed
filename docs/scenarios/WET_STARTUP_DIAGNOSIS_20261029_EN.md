# Wet-process startup diagnosis — 29 October 2026

The water and aqueous-stock startup cuts now complete 20 simulated seconds and
pass independent primary mass, passive-tracer and declared-energy audits. The
connected 900-second cold graph is under commissioning. **The whole factory is
not qualified**, and detector/search experiments remain deferred.

This checkpoint extends the [28 October report](WET_PRODUCTION_PROGRESS_20261028_EN.md).
The previously qualified native A/B video is still a prepared-inlet packaging and
robot run. It does not show this new wet graph, thermal production or external
ROS2 control. No new whole-factory footage is claimed.

## What the experiments actually establish

There are 46 terminal owned diagnostic executions: 32 reached their wall budget
and 14 returned from the native toolchain. Independent readers find five complete,
passing cuts and 41 incomplete or unsuccessful producers. A toolchain return is
not itself physical success. Missing physical endpoints remain **null**, not zero.

| Passing cut | Simulated horizon | Maximum mass residual, kg | Maximum tracer residual, kg | Maximum declared-energy residual, J |
| --- | ---: | ---: | ---: | ---: |
| Isolated resting inventory | 20 s | 0 | 0 | 0 |
| Resting transfer train | 20 s | 1.78e−15 | 0 | 1.87e−10 |
| Resting mixer with explicit momentum connections | 20 s | 5.11e−15 | 0 | 5.53e−10 |
| Corrected water source, two receiving branches | 20 s | 1.89e−11 | 0 | 1.55e−4 |
| Corrected stock source, two receiving branches | 20 s | 4.29e−11 | 7.67e−17 | 1.48e−4 |

The water source delivered 1.639460238 and 0.771517363 kg to its two finite
receivers. The stock source delivered 1.611575685 and 0.759765161 kg. The source
pump command changes at 1 s, branch A opens at 2 s, and branch B opens at 10 s;
these actual commands are checked in the raw native CSV.

The original stock build exhausted its 90-second build-inclusive wall budget at
17.9 simulated seconds. An additional execution reused the exact executable and
initialization XML, changed only the resource budget to 180 seconds, and enabled
solver statistics. It completed in 80.31 wall seconds. The original timeout remains
in the record; it was not overwritten, discarded or relabelled a pass.

These are source-local tests. They do not establish circulation start/stop,
complete recipe mixing, 900-second stability, thermal validity, spatial/temporal
convergence, empirical equipment accuracy, or legacy-pump/native equivalence.

## Causes identified from equations and primary traces

### A check constraint cannot accept an independent negative flow state

One attempted header topology placed integrated momentum directly beside an
ideal one-way discharge check. Generated nonlinear system 1903 in that candidate
then sought a nonnegative check-law output for a negative target flow of about
−8.48e−10 kg/s. That scalar equation has no root in the check's permitted domain.
The small magnitude does not make the inconsistent equation solvable.

The corrected connection exposes pressure storage next to the switching check,
so check flow follows its algebraic law. Real inlet pipes and passive return
momentum remain finite and accounted for. This avoids prescribing an independent
incompatible flow across the ideal constraint. The original failed topologies,
generated equations, initialization and raw trajectories are retained.

Opening the bypass initially, removing the discharge-check constraint for an
explicitly ineligible counterfactual, changing state selection alone, switching
DASSL/IDA/KINSOL, and experimental internal scaling did not qualify the source.
The production candidate retains its actual discharge checks. No residual
tolerance was loosened to accept the negative-flow equation.

### Approximate hydrostatic initialization excited an uncommanded flow

A feed pipe's initial pressure guess used 997 kg/m³ while its actual downstream
density was 997.047560645 kg/m³. The measured pressure imbalance was
0.1866279706 Pa and its initial uncommanded flow derivative was
1.8319e−5 kg/s². Substituting actual density reduced this inconsistency, but a
remaining derivative showed that an approximate continuous head formula alone
did not satisfy the discretized pipe equations.

For two-node `av_vb` metered pipes, the new initializer anchors receiving-end
pressure, fixes initial internal flow and momentum derivative to zero, and solves
the other pressure from the actual discretized model. Initial trace fractions
are explicitly fixed too. This operates before time zero; it adds no runtime
stock reset, state correction or evaluator control.

### A numerical floor had also become a physical port transition

The original vessel setup had `use_Re=false`, so its tiny `m_flow_small=1e−7`
kg/s also controlled the laminar/turbulent port transition. With the existing
8 mm port, water viscosity 0.00089 Pa·s and the library's Reynolds threshold
4,000, the viscosity-based transition is about 0.02236814 kg/s. The new candidate
uses the library's `use_Re=true` rule, keeping geometry and the numerical flow
floor. It adds no leak or arbitrary damping. Hot-fluid transport and viscosity
accuracy still require qualification.

The passing source configuration combines these changes with the recognized
Buildings mover and explicit finite suction pipes. The sequential diagnostics do
not prove that any one change alone is sufficient or that the causes exhaust
all connected-graph problems.

## Recognized mover model and full-text basis

The candidate uses **Modelica Buildings 14.0.0**, loaded in the isolated compiler
without changing the installed Modelica Standard Library. The official release
archive is pinned by size and SHA-256, and all 7,549 `.mo`, `.order`, `.c` and `.h`
source files were verified against that archive. The bootstrap is
[`prepare_buildings_library.py`](../../setup/prepare_buildings_library.py), with
the release pin in [`buildings_14_0_0.json`](../../configs/modelica/buildings_14_0_0.json).

Michael Wetter's 2013 paper, *Fan and pump model that has a unique solution for
any pressure boundary condition and control signal*, was read in full: all eight
pages were extracted and rendered, with equation and figure inspection. Equations
3–5 and Figures 2–3 discuss affinity-law/zero-speed pathologies; Equation 12 and
Remark 1.2 state conditions for the proposed pressure/flow solution. These are
not a proof for every hybrid dynamic network with ideal valves. The current
release's Hermite/low-speed transition and internal resistance were also inspected;
it is not a literal reimplementation of the 2013 transition.

Primary sources: [full paper](https://simulationresearch.lbl.gov/modelica/releases/v14.0.0/Resources/Images/Fluid/Movers/UsersGuide/2013-IBPSA-Wetter.pdf),
[Buildings mover guide](https://simulationresearch.lbl.gov/modelica/releases/v14.0.0/help/Buildings_Fluid_Movers_UsersGuide.html),
[official release](https://github.com/lbl-srg/modelica-buildings/releases/tag/v14.0.0).

The adapter retains a real 0.5 L fluid volume, nominal pressure support points,
0.65 hydraulic efficiency, actuator dynamics and downstream check. It exposes
actual stored mass, tracer and internal energy. Its declared process-energy input
is the library's actual fluid-energy source; electrical consumption is recorded
separately. Low-flow electrical power must not be substituted for fluid input.
The spline, true-zero-speed behavior and inlet-side volume location differ from
the legacy pump. Neither numerical equivalence nor new pump-model novelty is
claimed.

## Connected candidate and unchanged admission

`CPSWetBuildings.ColdReference` connects both finite source systems to both
two-zone mixers, actual circulation/return loops, reactors, buffers and finite
cold commissioning receivers. Every optional suction pipe is present in the
candidate and in the independent **38-node** stock reconstruction. All downstream
heels start as declared water; only the stock source carries initial tracer.

The preregistered [v3 admission](../../configs/design/wet_production_cold_admission_v3.json)
retains 900 s, tolerance 1e−9, residual limits 1e−5 kg / 1e−10 kg / 5 J,
positive inventories, geometric capacity, actual mixing gates and at least
5 kg plus 1e−6 kg tracer gain per lane. Its owned wall budget is 1,800 s.
The new topology and pump are identified separately from all legacy attempts.

Reproduction, using the isolated Linux runtime after the dependency bootstrap:

```text
python setup/run_wet_production_bounded.py --buildings-pump \
  --output outputs/wet_production_20261028/NEW_CASE --wall-seconds 1800
python setup/audit_wet_production_cold.py outputs/wet_production_20261028/NEW_CASE \
  --plan configs/design/wet_production_cold_admission_v3.json --output outputs/NEW_AUDIT
```

Each execution requires a fresh directory. Never rerun into an earlier failure.
The whole-graph result must be read from its terminal receipt and independent
audit; an advancing CSV or successful compile is only progress evidence.

## Evidence and next work

The complete terminal-cut inventory, frozen per-cut readers, exact source copies,
executable/setup controls, generated equations and losslessly compressed raw CSVs
are under `outputs/wet_startup_cuts_20261028`. The independent inventory is
`all_cuts_frozen_audit_v1/inventory.json`. Protocol versions v1–v13 preserve the
sequence of hypotheses; they are not a balanced factorial experiment. Changed
physical models and solver/resource controls must remain distinct.

The [committed evidence index](../evidence/wet-startup-20261029/manifest.json)
contains all 46 readbacks and their hashes, the exact executed reader and the
stock resource-extension receipt. Full cuts archive: 55,010,935 bytes,
SHA-256 `456e750af4580367c60d0b0b42fd8b9ef9c3c6d9921b5913e7df71b0641efa08`,
2,351 members, two required parts, RKA reassembly manifest
`src_01M6302GCG0R987TQE3E6S9ATB`. Pinned library and full-paper archive:
184,968,005 bytes, SHA-256
`596101b7b74386fe5c1fd332bc125d7ffd6871d1babee0b0db2740abb756d413`,
58 members, five required parts, manifest `src_01M6301AEVZWGQMBVFZVAQCFH2`.
All actual managed parts, reassembled archives and member hashes were verified.
The terminal-cut archive excludes the live whole-graph candidate.

After cold commissioning, the original whole goal still requires finite shared
hot/cold circuits, heat/hold/cool release, CIP/rinse/drains/waste and repeated
recovery, connection to the same native bodies and lids, actual open PLC/ROS2,
clock/restart/protection, repeated campaigns and capacity, supported GOOD/REJECT
exports and fault recovery. Actual native normal/abnormal and attack-surface to
physical-propagation recordings follow physical qualification. The 1 kg packages
and 40/50 kg/h demand remain candidates until capacity is demonstrated.

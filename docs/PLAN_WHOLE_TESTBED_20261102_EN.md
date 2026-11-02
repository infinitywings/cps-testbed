# Whole-testbed work plan — 2 November 2026

This plan covers the work from the passed cold active-transfer gate to the
G0–G7 completion gates in `GOAL_TESTBED_CLOSED_LOOP_V1_EN.md`. The PI asked for
one overall plan with every foreseeable decision raised at the start, so that
execution can continue without stopping for each step. The decisions and their
recorded answers are listed in the last section.

## Starting point

| Area | Qualified now | Not yet present |
|---|---|---|
| Wet supply and lines | Finite water and stock supplies. Single and dual source-to-line 20 s gates. Single-line 40 s cold transfer through recirculation, mix → reactor → buffer → receiver. | Closing commands, trip response, asymmetric dual commands, long horizons |
| Thermal | Reactor heat port exists but is unconnected (adiabatic); 70 °C protection switch exists | Jackets, hot and cold utility circuits, heat/hold/cool |
| CIP, waste, concentration | Nothing in the new backend. There are legacy Python CIP and legacy Modelica `ThermalCircuit` / `VacuumConcentration` models, with a different medium. | All of it |
| Filling and discrete chain | Native Isaac chain: two original bodies fill → cap → weigh → UR10 → Q502 → GOOD export, fed by 10 kg of *prepared* liquid per lane | Coupling to the new wet process; reject path; sustained runs |
| Control and clock | Native I/O owner with epoch/receipt transactions on a 0.1 s tick | Recipe controller, OpenPLC/ROS2 on the new chain, a causal clock across OpenModelica and Isaac |

## Phases and gates

Every gate follows the same procedure:
1. Preregister in RKA before the first run, with frozen criteria.
2. Run once in a bounded way.
3. Audit independently.
4. Write an English report, a PROGRESS entry and an RKA finding.
5. Commit locally.

Failures and censored runs are preserved. Physics revisions get new model
identities. Frozen bounds stay: mass 1e-5 kg, tracer 1e-10 kg, energy 5 J,
pressure 5 Pa, flow 1e-4 kg/s. Thermal gates add a temperature bound; see
decision D2.

### Phase A — cold line hydraulics complete (G1, part)

- **A1. Closing and trip gate, single line.** Close transfers in sequence. Drive
  one low-level trip on purpose: drain the buffer with its inflow closed until
  the buffer-low switch cuts buffer → receiver. Check the physical response
  after the trip: no flow, no chattering, and conservation through the
  closures. Reference and receipts as before.
- **A2. Dual line, asymmetric.** Two lines on different schedules share the
  supplies, which tests shared-supply coupling. Run the dual transfer as well.
- **A3. Long-horizon cost check.** One 300 s cold run on the line to measure
  wall cost per simulated second before the thermal and recipe horizons are
  fixed. The steady-momentum remedy is reconsidered only if this cost is
  prohibitive (D9).

### Phase B — thermal treatment (G1)

- **B1. Jacketed reactor.** Wall and jacket on the reactor heat port in the
  new nC=1 medium, ported from the legacy `CPSProcess.ThermalCircuit`.
  Preliminary gate: an analytic heat-up check against a lumped
  UA·ΔT reference.
- **B2. Finite hot and cold utility circuits.** Shared hot 9 kW and cold 3 kW
  (legacy sizing, D2) serving both reactors, with indirect heat only. Energy
  balance includes utility heat, pump work and wall storage.
- **B3. Heat/hold/cool gate, one line.** Recipe R1: 55 °C, 180 s hold,
  release at ≤ 36 °C, under fixed-programme commands with a reference.

### Phase C — closed recipe control (G1 + G3, part)

- **C1. Replaceable recipe controller.** A Python soft-PLC over the native I/O
  path that reads only public measured channels and commands through
  epoch/receipt transactions. Independent local protections stay in the plant.
- **C2. Full batch on one line.** Charge 20 kg → mix → transfer → heat → hold
  → cool → measured accept/quarantine → discharge to buffer.
- **C3. Both lines run R1/R2 with staggered starts on shared utilities.**
  Resource contention is visible.

### Phase D — cleaning, waste and repeat (G1 + G4, part)

- **D1. Drain/heel and water/thermal rinse CIP.** Finite CIP tank and finite
  waste (D4).
- **D2. Repeated cycles.** Two complete batch + CIP cycles per line without a
  state reset.

### Phase E — concentration route (G1, if kept)

- **E1. Implement or revise the concentration role.** The candidate route is
  RW103 → E300 → B302 → S102, with condensate to COND304. Adapt the legacy
  `VacuumConcentration` to the new medium, or revise the route (D3).

### Phase F — filling and discrete chain coupling (G2)

- **F1. Trace-aware filler dosing in the nC=1 medium**, fed from the new
  buffer/receiver instead of prepared liquid.
- **F2. Couple OpenModelica to Isaac on one causal clock.** Package fill mass
  then comes from the actual wet inventory. Add a reject path and supported
  reject receiving.
- **F3. Resolve the open chain items.** Settle the load-path config conflict
  (v4 ledge carry vs the v2 40 N friction grip) and add crash/restart
  reservation reconciliation.

### Phase G — external control and clock (G3)

- **G1. External control.** OpenPLC (Modbus) and ROS2 drive the new chain
  through declared adapters, with signal/layer maps, transaction traces and
  restart/epoch handling.
- **G2. Clock alignment witnesses.** Physics 1/60 s, process tick 0.1 s, PLC
  scan. Add command-to-physical-response witnesses.

### Phase H — qualification campaigns and delivery (G4–G7)

- **H1. Sustained campaign.** At least two complete production cycles per line
  with changeover/CIP and planned stops. Capacity comes from measured cycles
  (D5).
- **H2. Fault and recovery set.** Receiver blockage, utility/CIP interruption,
  no-container fill, bad closure, jam/drop, false ready, lost receipt, full
  reject/waste. Matched references; censoring preserved.
- **H3. Interface modularity (G6).** Versioned contracts; separate
  observation/action/knowledge privileges.
- **H4. Evidence package (G7).** Frozen identities, run commands, native
  recordings, English walkthrough, independent audit and RKA hash verification.

### Phase V — visual representation of every component (runs alongside all phases)

PI instruction (2 November 2026): the whole process and every component must
be visible, not only the packaging chain. Liquid stages must not stay
invisible inside the simulator.

**Current state.**
- The Isaac packaging chain renders containers, conveyors, lid feeds, the UR10,
  Q502 and per-container liquid blocks scaled by the actual received mass.
- The upstream wet plant has no 3D representation: supplies, pumps, pipes,
  valves, mix tanks, reactor, buffer, receiver, utilities, CIP and
  concentration.
- The Blender MCP server is configured but only reaches a Blender GUI that has
  its add-on enabled. Headless Blender 5.2 (CLI) is available and is the
  repository's preferred route.

**Work items.**
- **V1. Wet-plant 3D build from the model itself.** A headless Blender build
  script (`models/wetplant/build.py`, the source of truth) reads the vessel
  areas and heights, pipe lengths, diameters and rises, pump and valve
  placement, and supply sizes from the compiled model's parameters. The 3D
  layout then cannot drift from the simulated plant. Output: `.blend` plus
  USD.
- **V2. State-driven replay.** The actual gate recordings (`native_res.csv`)
  drive:
  - liquid level and tracer colour in every vessel (transparent shells);
  - flow direction and magnitude markers along every pipe;
  - valve opening, pump speed, protection-switch state, and later jacket and
    utility temperatures.

  Each qualified gate gets a rendered English-captioned replay video. Visuals
  are read-only consumers of recorded state. They never feed back into physics,
  and they are not resolved free-surface/CFD flow (disclosed).
- **V3. One Isaac Sim stage.** The wet-plant USD sits upstream of the existing
  filler, with a visible buffer → filler connection. From Phase F the same
  state drives it live on the shared clock, so a single scene shows source →
  lines → thermal → buffer → filling → robot → export. Thermal, CIP and
  concentration assets join the same build as Phases B, D and E add them.

The order is A → B → C → D, with E after D. F starts once C2 provides real
product. G follows F. H is last. Detector training and Random/GA/Qwen
comparisons stay deferred until G0–G7 pass.

## Operating rules during execution

- One native owner at a time. No duplicate workers. No WSL-wide restarts. The
  shared LAN Qwen model is never unloaded.
- The executor makes routine engineering decisions within these rules and
  discloses them in reports and RKA. It stops to ask only for the items in the
  next section or for something that would change scope, frozen bounds,
  security or publication.

## Decisions raised at the start (D1–D10)

Recommended defaults are listed. The PI's answers are recorded in RKA and
appended below when given.

- **D1. Autonomy.** The executor may adopt a candidate that passes its
  preregistered gate as the new default, and may make declared physics
  revisions (new model identity, disclosed), without asking each time.
  *Default: yes.*
- **D2. Thermal targets.** Freeze the synthetic recipes R1 (20 kg, 55 °C,
  180 s, release ≤ 36 °C, stock share 0.3) and R2 (18 kg, 60 °C, 240 s,
  ≤ 36 °C, 0.6), the 9 kW hot / 3 kW cold utilities and a reference
  temperature bound of 0.05 K. *Default: yes.*
- **D3. Concentration route.** Keep the route in scope and implement it after
  Phase D, or revise or drop it. *Default: keep, after D.*
- **D4. CIP.** Water/thermal rinse at 45 °C with no cleaning chemistry, and a
  documented film/residue proxy. *Default: yes.*
- **D5. Packages and demand.** Keep the 1 kg package candidate and derive
  capacity from measured cycles instead of fixing 40/50 kg/h. *Default: yes.*
- **D6. Controller order.** A Python recipe soft-PLC first, then OpenPLC/ROS2 in
  Phase G. *Default: yes.*
- **D7. Preopen wrapper.** Retire it as legacy-only; no smooth-check port.
  *Default: yes.*
- **D8. Pushing.** Push local commits to the private `cps-testbed` remote at
  each phase milestone. *Default: ask before the first push, then at
  milestones.*
- **D9. Compute.** Individual bounded runs of up to 2 h of wall time in the
  background, one at a time. The steady-momentum remedy may be tested,
  preregistered, if A3 shows long horizons are prohibitive. *Default: yes.*
- **D10. Isaac Sim.** The executor may launch headless Isaac Sim and ROS2 runs
  on this machine (RTX 3090) from Phase F on. *Default: yes.*

## PI answers (2 November 2026)

PI reply: "都按照你推荐的设置来" ("use all of your recommended settings"). RKA
records it as `jrn_01M6F00037QKCG5A4XBRNE1DCP`. Every recommended default for D1–D10
is adopted. For D8, the branch was pushed once, after a secrets check
(`337264f..96ab00d`); later pushes happen at phase milestones.

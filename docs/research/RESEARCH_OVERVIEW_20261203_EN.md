# PlantArena: research overview

Written 3 December 2026. One document that collects the research design, motivation,
intended contributions, roadmap, expected results, development history and current
status of PlantArena. It summarizes; the binding texts are the
[goal](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md), the
[plan](../PLAN_NEXT_STEPS_20261109_EN.md), the [roadmap](../../ROADMAP.md) and the
dated [progress log](../PROGRESS.md). Where this page and those differ, they win.

**Status in one line.** The control and clock gate (G3) has passed. The wet loop (G1)
and the discrete loop (G2) are partly qualified. The design-freeze gate (G0) is in
progress. Sustained operation, faults and recovery, interfaces and the release package
(G4–G7) have not started. No detector or AI-tester study has begun; that study starts
only after all eight gates pass.

---

## 1. Summary

PlantArena is an open testbed of a small factory in which the physics, the control
software and the clock are real and causally closed.
- **The process.** Two wet lines mix and react a liquid product on shared hot and cold
  utilities, with clean-in-place (CIP). The product is gravity-dosed into containers,
  which are capped, weighed, handled by a UR10 robot, checked for lid retention and
  exported on a GOOD or REJECT route to a supported dock.
- **The rule.** Stocks are finite, and no part is ever teleported, respawned or reset.
  Material crosses the testbed boundary in two places only: empty containers enter at
  the filler, and finished packages leave at a customer collection point.
- **The purpose.** To evaluate anomaly detectors and adversarial testers, including
  AI testers, against a plant in which every effect has a physical cause, so that
  "harm" and "detected" are judged by independent physical readers, not by labels.

The project's primary outcome is the qualified testbed itself. Detector training and
attacker comparisons are downstream uses; they cannot substitute for qualification of
the plant.

---

## 2. Motivation

### 2.1 The problem

Industrial control security research needs to answer two questions together: *did an
attack or fault physically harm the process*, and *did a defence notice before the harm
was done*. Existing benches usually answer only one well.
- **Real controllers, thin plant.** Many testbeds run real or soft PLCs against a
  scripted or low-order plant. Detection results can then rest on effects the plant
  could never produce, and "damage" is often a binary flag.
- **Detailed plant, no controllers or clock.** Simulation benchmarks such as C-Town
  (BATADAL, epanetCPA, DHALSIM) model a large water network well, but on a
  quasi-steady hydraulic step, with emulated control logic and labelled attack
  periods. They ask whether a detector finds manipulation in SCADA data, not what the
  manipulation physically did.
- **Datasets.** Real lab traces (SWaT, WADI, HAI) carry physical truth but are fixed;
  an adaptive attacker cannot re-run the plant to see the consequence of a new attack.
- **Adaptive attackers break static evaluation.** Urbina et al. (CCS 2016) showed that
  an attacker who adapts to the detector makes plain ROC curves misleading. A fair
  evaluation must re-simulate each candidate attack against the live plant and score
  physical consequence and alarm separately.

### 2.2 Why a factory with discrete parts

Harm in production often appears only through batch chemistry, heat, timing, finite
stock and discrete handling: off-spec batches, short production, stalled lines, lost
or mis-routed parts. A process-only plant cannot show that. PlantArena joins a
continuous wet process with a discrete packaging chain and a robot cell, so a test can
follow a single container from filling to the customer.

### 2.3 Early evidence that the gap matters

Two exploratory stress tests on the qualified wet slice (not gate evidence) already
showed effects that a label-based benchmark would miss:
- **Q2 (19 November):** an LLM-guided search (Qwen) found a plan that drove about
  18 kg of off-spec product past a GDN detector with no alarm, on two fresh
  confirmation worlds (17.99 and 18.01 kg). Random and GA searches found no such plan,
  and a MinMax detector, scored post hoc on the same telemetry, alarmed at 610 s,
  before any off-spec mass existed.
- **Q1 (21 November):** two single actuator faults caused silent harm on line 2 while
  the PLC reported normal completion: a forced cold jacket stalled the line at 8 of 16
  packages, and a forced stock inlet produced 4–5 packages, all off-spec, followed by
  "all lines done".

Both are engineering pilots on one plant slice, not rankings of detectors or search
methods.

### 2.4 Link to the PI's research programme

PlantArena is the executable counterpart of the PI's NSF CAREER draft, *Capability-
Conditioned Evaluation of Cyber-Physical Defenses Against Adaptive, Process-Grounded
Adversaries*. Its core claim is that whether a detector "works" depends on the
attacker's declared capabilities (for example, revising after observing the plant,
validated process relationships, or a validated predictive model). Matched comparisons
vary one capability at a time, report physical consequence and alarm separately, and
confirm selected attacks on fresh episodes. Such comparisons need a plant that is
re-executable, physically closed and judged independently; PlantArena provides it for
a manufacturing process.

---

## 3. Research questions

### 3.1 The testbed question (current work)

*Can a whole factory, with continuous wet processing, discrete parts, robot handling
and a customer boundary, be run as one causal loop of physics, IEC 61131-3 control,
ROS 2 and a shared clock, and qualified so that every claimed effect can be recomputed
from raw traces by an independent reader?*

This is answered by the eight completion gates G0–G7 (section 6).

### 3.2 The first study (after all gates pass)

PI decision of 30 November 2026 ([plan §5b](../PLAN_NEXT_STEPS_20261109_EN.md#5b-after-g7-the-first-study-tester-agents-and-defence-blind-spots)):

*Can a tester agent find and substantiate blind spots of a frozen industrial defence,
and how many independently confirmed findings and avoided false accusations do process
knowledge and run-to-run feedback add over strong non-AI baselines, at the same budget
and with the same visible information?*

A null result is a valid outcome. The study runs on the whole plant: both wet lines,
the dry chain, the robot cell and the customer boundary.

### 3.3 Longer-term questions the platform is built to support

- How do attacker information and action permissions, and the fidelity of the
  execution model, change measured physical consequence and defence rankings?
- How should reference (exact) executions be allocated so that comparative claims are
  reliable at a known cost (the earlier "capability-conditioned evaluation" design in
  [RESEARCH_DESIGN](../RESEARCH_DESIGN.md))?
- Which defences (learned detectors, invariant or physics monitors, PLC alarms) catch
  harm that appears only through discrete handling and timing?

---

## 4. Intended contributions

What prior work already covers, and what PlantArena must add with evidence
([literature survey](../LITERATURE.md)):

| Not new (cite and build on) | What PlantArena adds, to be shown with evidence |
|---|---|
| A whole factory with PLCs (CoFacS, LCN 2025) | A **causally closed** plant joining continuous batch chemistry and heat with discrete parts, robot handling and a customer boundary, with persistent body and lid identities and no internal spawning |
| AI agents causing physical outcomes through PLCs (PLCBench) | Real **IEC 61131-3** programs on OpenPLC and a UR10 under **ROS 2 / ros2_control**, all stepped on **one causal clock** with restart and epoch handling |
| Closed-loop judging of PLC software (PLCWorld) | **Independent physical oracles**: readers that recompute mass, energy and custody balances, protections and handoffs from raw traces, not from controller claims |
| Agents that write scenarios and read logs (AutoSimTest) | A **pluggable experiment layer** with separate observation, action and knowledge permissions for detectors, testers, faults and oracles |
| Adaptive evasion of process detectors (Urbina; Erba et al.) | **Evidence practice**: every gate preregistered, run fresh, read independently, with every failure kept beside its declared revision |

Planned artefacts:
1. **The qualified testbed** (code, frozen configurations, runtimes pinned for Windows/
   WSL2 and Linux) with normal and abnormal native recordings and an English
   walkthrough (G7).
2. **Versioned interface contracts** for testbed, controller, detector, evaluator,
   threat profile and knowledge (G6), so outside groups can plug in their own.
3. **Independent readers** (`setup/audit_*.py`, `setup/check_*.py`) that any user can
   run on any recorded episode.
4. **The first study** (section 3.2), with planted-defect defence versions, a stronger
   defence than GDN/MinMax, a reference tester on a pinned open model, and a
   test-report contract between tester and judge.

---

## 5. Design

### 5.1 The plant

**Wet process (OpenModelica 1.27.1, MSL, Buildings 14).**
- Finite supplies; two mix/reactor lines on shared hot and cold utilities; buffer;
  CIP with return and waste; gravity dosing into containers.
- Metered pipes, pumps and valves with hold-up, spill and valve tails; continuous-time
  mass, energy and composition with thermal dynamics.
- Independent level and thermal trips (for example `inletHigh`, mix-low) protect the
  plant separately from the recipe control.
- Concentration/condensation (the PI's D3 route, as stock recovery) is declared but
  integrated only after S1 (step S0-5).

**Dry chain (Isaac Sim 6.2, PhysX CPU at 120 Hz).**
- Rigid-body containers (0.16 × 0.12 × 0.08 m body, filled assembly about 1.13 kg)
  and lids with contact, from filling through capping and checkweighing (WEIGH).
- A UR10 picks each body with a **ledge grip** under the body (not through the lid),
  places it on **Q502**, a fixture that proves closure retention by pulling the lid,
  then lifts it again and lowers it onto a GOOD or REJECT outbound conveyor.
- Rejected bodies lose their lid at Q502; scrap lids go to a scrap tray that is
  exchanged physically.
- **Outbound dock:** per route, internal zones to the export plane (y = 2.55 m), then
  1 + 4 powered 0.6 m zones on a supported floor. A package that has rested 60 s on
  the last zone is recorded as shipped and leaves the model (the customer
  collection). A full dock refuses the next reservation, and that back-pressure
  propagates upstream.
- **Drop recovery (S0-2, in progress):** a static catch tray under the pickup-to-Q502
  corridor receives a body dropped mid-carry; the cell controller detects the grip
  loss and reconciles the body into the tray.

**Control.**
- Recipe, CIP, filling and the dry-cell supervisor run as IEC 61131-3 programs on the
  official OpenPLC runtime (compiled with STruC++), over Modbus/TCP and OPC UA.
- The UR10 runs through ROS 2 Jazzy and ros2_control (Zenoh middleware).
- Receiver-slot reservations survive message expiry once a transfer begins: a timeout
  can only move a transfer to `FAULT_HELD`, and a hold ends only on a physical
  witness (`reconcile_held`, S0-6).

**One causal clock.** Every participant steps in lockstep through declared bridges.
The dry cell runs at 600 ticks per second; physics at 120 Hz; the control period is
0.05 s. Restarts and epochs are handled explicitly (gate C3), so a command and its
physical response can be traced end to end.

### 5.2 Architecture and boundary

```text
            outside the testbed boundary
  ┌──────────────────────────────────────────────────────────┐
  │ experiment runner · detectors (GDN, MinMax, …) ·          │
  │ testers (Random, GA, LLM) · fault profiles · oracles ·    │
  │ independent readers                                       │
  └───────────────▲──────────────────────────┬────────────────┘
        telemetry │ (operator-visible only)   │ bounded actions
  ┌───────────────┴──────────────────────────▼────────────────┐
  │ PLC programs (OpenPLC)  ·  ROS 2 / ros2_control (UR10)     │
  │            one causal clock, typed bridges                 │
  │ wet process (OpenModelica)  ⇄  dry chain (Isaac Sim)       │
  └────────────────────────────────────────────────────────────┘
   empty containers in ──►                   ──► shipped packages out
```

| Component | Built on | Code |
|---|---|---|
| Wet plant | OpenModelica, MSL, Buildings | `models/materialflow`, `sim/processnet` |
| Dry chain | Isaac Sim 6.2, PhysX | `sim/materialflow` |
| PLC programs | OpenPLC runtime, STruC++ | `plc` |
| Robot control | ROS 2 Jazzy, ros2_control | `sim/robotcell`, `configs/robot` |
| Clock and bridges | OPC UA, Modbus/TCP, Zenoh | `sim/processnet`, `sim/materialflow` |
| Experiment layer | Python, PyTorch | `sim/runner`, `sim/detectors` |
| Readers | Python | `setup/audit_*.py`, `setup/check_*.py` |

### 5.3 Separation of truth, observation and action

- **Physical custody** (`PhysicalCustody`) records who holds every body, from
  observer witnesses derived from native poses and contacts only. Controller claims
  and reservations are recorded separately and never substitute for custody.
- **Detectors** see only operator-visible telemetry (possibly tampered). Ground-truth
  harm is computed by oracles the detector never sees.
- **Testers** act only through declared interfaces (setpoints, commands, sensor
  overrides within limits), with independent observation, action and knowledge
  permissions.

### 5.4 Harm oracles

Harm is judged physically, not by labels: off-spec product mass, production shortfall
(missing packages), time above unprotected limits, and silent stalls (a line that
never finishes while nothing alarms). Detection is scored separately, with a fixed
false-alarm budget (for example 0.25 runs per hour and at most 5 % occupancy in Q2).

### 5.5 Evidence practice

Every step follows the same cycle: **declare → freeze → run fresh → independent
readers → report → progress log → research-memory (RKA) record → commit → push.**
- Acceptance criteria are written before any run, in a dated declaration.
- Each gate is read by a reader that recomputes it from raw streams.
- Every failure is kept, with its outputs, beside the declared revision that answers
  it. A failed or interrupted numerical run is inconclusive, never a zero-effect
  result.
- Changed physics or control gets a new data identity; versions are never pooled
  without qualified equivalence.

---

## 6. Completion gates

The project is complete only when all eight gates pass ([goal](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md)).

| Gate | Required result | Status (3 December 2026) |
|---|---|---|
| **G0** Process rationale | Every procedure has a purpose, typed inlet/outlet, finite source/receiver; the six known design issues are resolved; design frozen | 🟡 In progress: S0 closed apart from S0-5 (after S1); freeze proposed, awaiting PI review |
| **G1** Wet material and energy loop | Finite stocks through blend, treatment, cooling, buffer, filling, CIP, waste; independent balances | 🟡 Partly qualified; concentration/condensation open |
| **G2** Continuous discrete loop | The same body from external ingress through filling, closure, checking, robot handling and supported export; every lid has a source and identity | 🟡 Partly qualified; dock sink and filled grip pass; container ingress open |
| **G3** Closed control and clock loop | Sensors drive PLC/ROS 2 commands through declared controllers and protections on one clock, with restart/epoch handling | 🟢 Passed (19 November) |
| **G4** Sustained operation and capacity | Both lines, at least two complete production cycles each, with CIP, changeovers, planned stops and restarts | ⚪ Not started (S1) |
| **G5** Coupling, faults and recovery | Receiver blockage, utility/CIP interruption, no-container fill, bad closure, jam/drop, false ready, lost receipt, full stocks; each with matched references | ⚪ Not started (S2) |
| **G6** Usable, replaceable interfaces | Versioned contracts with separate observation/action/knowledge privileges | ⚪ Not started |
| **G7** Reproducible evidence | Frozen identities, normal and abnormal native recordings, walkthrough, raw-data audit, RKA hash readback; Linux replication | ⚪ Not started |

The six design issues behind G0 and their resolutions (declared 24 November):

| # | Issue | Resolution | State |
|---|---|---|---|
| S0-1 | External support of exported bodies | Native powered dock with a boundary sink and back-pressure | ✅ Passed natively, 3 December |
| S0-2 | Load path of the 1.10 kg assembly | Body ledge grip with a locked hold; filled lifts and forced-release drop recovery | ✅ Passed natively, 3 December |
| S0-3 | Station purpose | WEIGH checks; Q502 proves closure retention | ✅ Accepted on existing evidence |
| S0-4 | Timing and capacity | Capacity from measured native stage events | ✅ Robot cell is the bottleneck at 23.1 packages/h; S1 demand frozen at 18.5 packages/h |
| S0-5 | Concentration role | Keep the D3 route as stock recovery; integrate after S1 | ⬜ After S1 |
| S0-6 | Reservation lifetime | A hold ends only on a physical witness | ✅ Code (24 November) and PLC wiring (S0-6P, 3 December) |

---

## 7. Roadmap

| Phase | Content | Gate | State |
|---|---|---|---|
| **R** | Dry chain under PLC and ROS 2: R1 UR10 through ROS 2; R2 cell supervisor on the IEC PLC; R3 PLC-to-ROS 2 handoff; R4 every dry controller on the PLC | G3 | ✅ |
| **C** | Wet and dry on one clock: C1 one PLC and clock; C2 dosing requests and grants; C3 restarts and epochs; Gate C dual-line campaign with causal trace | G3 | ✅ 19 November |
| **Q** | Exploratory stress tests (not gate evidence): Q2 adversarial search, Q1 single bounded faults | — | ✅ |
| **H-fix** | Wet-line plant fixes from plan H (mix-low hysteresis, isolating recirculation valve) and wet requalification | G1 | ✅ 1 December |
| **S0** | Design resolutions and freeze (current goal): S0-1 ✅, S0-2 ✅, S0-6 ✅; G0 review package and design freeze proposed, awaiting PI review | G0 | 🚧 |
| **S1** | Sustained campaigns at 18.5 packages/h on both lines, with CIP, changeovers, planned stops and restarts | G4 | ⬜ |
| **S0-5** | Concentration/condensation integration | G1 | ⬜ after S1 starts |
| **S2** | Fault matrix with matched references | G5 | ⬜ |
| **G** | Interface contracts and release package | G6, G7 | ⬜ |
| **L** | Linux replication: L1 install, L2 wet cross-machine, L3 native dry cycle, L4 remove Windows-only launch code | G7 | ⬜ (scripts and locks prepared) |
| **Study** | Tester agents and defence blind spots on the whole plant | — | ⬜ after G7 |

**Current goal (Goal 1, set 30 November).** Close S0 and the wet-line fixes, requalify,
and freeze the design so that S1 can start. S0-2 ([#7](https://github.com/infinitywings/plantarena/issues/7))
and S0-6 ([#8](https://github.com/infinitywings/plantarena/issues/8)) passed on 3 December. The remaining
item is the G0 review package ([#9](https://github.com/infinitywings/plantarena/issues/9)): it is
assembled, and the [design-freeze record](../scenarios/G0_DESIGN_FREEZE_20261203_EN.md) awaits
the PI's review.

---

## 8. Expected results

These are the outcomes each step is built to produce, stated before they exist. Any of
them can fail; failures are reported, not hidden.

### 8.1 Testbed qualification

- **G0:** a reviewed process graph, station-purpose table, support and clearance
  drawings, gripper and load-path choice, event-level cycle chart and reservation/
  timeout semantics, recorded as a design freeze.
- **G1/G2:** closed independent balances (mass, species, declared energy, dry parts)
  over full campaigns; uninterrupted native trajectories of every body from ingress to
  the customer, with no spawn or reset.
- **G4:** both lines sustaining 18.5 packages per hour (0.8 of the measured robot-cell
  bottleneck) over at least two complete production cycles per line, with measured
  stage times, actual capacity, and backlog and stock trajectories, and no orders or
  inventory removed to make a campaign finish.
- **G5:** for each fault case, a full timestamped causal path to an actual destination
  (reject lane, scrap, held stock, drop tray) and a controlled recovery, compared with
  a matched reference; nulls and censored recoveries kept.
- **G6/G7:** a release that an outside group can install on Linux, run, and read with
  the same readers, with Windows/Linux readbacks agreeing within reference bounds.

### 8.2 The first study

- **Primary measure:** independently confirmed defence blind spots per tester, and
  avoided false accusations, at a fixed run budget, against planted-defect defence
  versions (each with a valid fix and an acceptable alternative) and naturally found
  defects.
- **Comparisons:** an LLM tester with and without process knowledge and with and
  without run-to-run feedback (crossed design for one model), against a fixed expert
  suite, stratified random legal workloads and a specification-driven classical
  sampler, with the same visible information.
- **Defences:** GDN, MinMax, at least one stronger physics/invariant monitor, and the
  PLC's own alarms.
- **Expected shape, not a promise:** the Q1/Q2 pilots suggest that discrete and timing
  harm (stalls, short production) can be silent to all current defences, and that
  process-informed search can find concealed off-spec plans that random and GA search
  miss within a small budget. Whether that holds on the whole plant, against stronger
  defences and baselines, is exactly what the study tests; a null result is reportable.

---

## 9. Development history

### October 2026: prototypes and the benchmark tiers

- **PLC-Lab 3D / Blender / MQTT soft-PLC** (`models/conveyor_demo`): a working conveyor
  station with a Python soft-PLC. Lesson: an I/O log looked fine while parts were being
  lost, which is why the benchmark needs a physical damage oracle. The PLC-Lab trial
  licence ended on 30 October; this tier is historical.
- **Two-tank station** (`sim/twotank`): numpy ODE plant, PLC, attack genomes, damage
  oracle; GDN ported to torch 2 / PyG 2 and given a baseline.
- **Hybrid search tiers:** Isaac Lab 3.0 on the GPU (about 18.8 k episodes/min) to
  propose candidates, MuJoCo C on the CPU (about 2 k episodes/min, bitwise replays) to
  confirm. On 1,000 sequences the Spearman agreement was 0.84, equal to Isaac's own
  replay agreement, but top-50 overlap was only 28 %, so every reported number comes
  from the exact tier.
- **OpenModelica factory FMU benchmark** (`sim/processnet`, `sim/runner`): dual recipe
  lines with finite CIP and downstream custody; 9,000 s effect, coverage and replay
  gates passed; GDN and MinMax clean qualification passed in v3, and a 24-cell matched
  search pilot was run. These results stay valid within their declared scope and are
  not pooled with the current chain.

### 26 October 2026: the objective is revised

The PI made the **complete, physically plausible whole-factory testbed** the primary
outcome, and deferred detector training and attacker comparison until it is qualified.
The six known design issues were written into the goal.

### November 2026: control, clock and first stress tests

- **Native discrete cycle:** F2 (3 November) and F2-R reject path (4 November): the
  same bodies and lids through fill, cap, weigh, UR10, Q502 and GOOD/REJECT export.
- **Wet line qualified on SLM-2b:** RQ, DC1 (dual CIP), TR (trips), H (high trips),
  P (wet line under an IEC PLC, tick-locked).
- **Phase R (R1–R4):** UR10 through ROS 2/ros2_control in the native cycle; cell
  supervisor and then every dry controller on the IEC PLC.
- **Phase C (C1–C3, Gate C, 19 November):** wet and dry chains on one PLC and clock,
  dosing requests and grants, restart and epoch handling. Gate C ran 817.7 s simulated
  in 2 h 05 min of wall time, 73 ROS 2 goals, four orders exported on supported
  receivers with no falls or overlaps. A native startup crash (a mixed C++ stack of
  ros2_control versions) was found and fixed on the way. **G3 passed.**
- **Q2 and Q1** stress tests (section 2.3).
- **S0 resolutions declared (24 November);** S0-3 accepted, S0-4 cycle chart (robot
  bottleneck 23.1 packages/h, S1 demand frozen at 18.5), S0-6 reconciliation coded and
  unit-tested, S0-1 boundary sink coded (25 November).
- **30 November:** the first study after G7 was decided by the PI; Goal 1 set.

### December 2026: design freeze work

- **H-fixes and wet requalification (30 November – 1 December):** mix-low switch on the
  combined mix with hysteresis, isolating recirculation valve and inlet-high
  hysteresis; all eight wet gates passed again on the revised plant (RQ-HFIX, 8/8),
  including a four-way concurrent run whose traces were byte-identical to sequential
  runs.
- **S0-1N boundary sink, native (3 December):** after preserved failures v1–v4b, each
  answered by a declared revision, acceptance v5 passed: 12 packages shipped, 6 per
  route; 30 `dock_full` refusals while collection was paused, with no fault; a 60 s
  hold; removals only from the last zone after rest; both readers pass. About 2,196 s
  simulated in about 18,175 s of wall time.

---

## 10. What has been achieved

- **A running whole-chain plant.** Finite wet supplies to dosed containers, capping,
  weighing, robot handling, closure-retention inspection, GOOD/REJECT export, a
  supported dock and a customer boundary, with persistent body and lid identities and
  no internal spawning.
- **Real control on one clock.** OpenPLC IEC 61131-3 programs for the wet line and the
  dry cell, a UR10 under ROS 2/ros2_control, independent protections, restart and
  epoch handling: gate G3 passed.
- **A qualified wet line** on the revised plant (eight gates, including trips and dual
  CIP), with independent balances and determinism under concurrency.
- **Physical custody and reservations** that separate controller claims from physical
  truth, and a hold that ends only on a physical witness.
- **Measured capacity:** the robot cell limits the plant at 23.1 packages/h; S1 demand
  frozen at 18.5 packages/h.
- **First evidence of the research gap:** silent off-spec past GDN under LLM-guided
  search (Q2) and silent single-fault harm under a PLC that reported success (Q1).
- **Evidence infrastructure:** about 180 material-flow unit tests, 96
  readers and checks (`setup/audit_*.py`, `setup/check_*.py`), every gate declared before its run, failures preserved, a
  research-memory project in RKA, and a public repository kept fast-forwarded.
- **Portability groundwork:** a Linux install script and a solved Linux ROS 2 lock with
  the same versions as Windows; the script's check step passed inside WSL.

---

## 11. Current work in detail: S0-2N filled grip and drop recovery

Declared 3 December before any code
([declaration](../scenarios/S0_2_FILLED_GRIP_20261203_EN.md),
[parameters](../../configs/design/drop_recovery_v1.json)).

- **Acceptance as written.** In native lifts of filled assemblies at the production
  physics rate, the ledges carry at least 80 % of the weight through lift, carry and
  place; tool-to-lid contact stays below 0.1 N; placements stay within tolerance; and a
  forced mid-carry release ends with the body in a declared destination, never lost.
- **Design input.** A read-only scan of the S0-1N v5 run showed that the whole-jaw
  upward force averages 0.96–1.14 of the weight, but alternates between about 0 and
  about 2 of the weight on consecutive frames in accelerating segments (a period-two
  contact oscillation of the solver at 120 Hz). The criterion is therefore declared on
  impulse over each 0.05 s control period, with a 1 mm bound on body motion in the
  tool.
- **Implemented:** jaw point-contact and lid-contact instruments; a static drop tray
  under the pickup-to-Q502 corridor; a forced actuator release (as an air or power
  loss) of which the controller is not told; controller detection of the grip loss,
  reconciliation of the held Q502 transfer into the tray, return home, and the next
  order on the other lane; a new reader (`setup/audit_filled_grip.py`); and declared
  revisions of the cycle and boundary readers. All 14 S0-2N unit tests pass, and the
  revised readers reproduce the stored S0-1N v5 boundary readback exactly.
- **Development smoke (3 December, in progress, not evidence).** After two start-up
  errors were fixed (a syntax error, and a robot-to-tray contact view built on a link
  without a collider), the forced release fired as declared. The body hung on the
  ledges about 0.4 s while the jaws opened, then fell. The grip load dropped below
  0.1 of the weight 0.8 s after release, and the controller detected the drop after
  0.9 s, within the 1 s criterion but with little margin. The body landed in the tray
  (272 N peak) and came to rest on its side, carried by the tray at its full weight,
  and custody moved to the tray.
- **Next:** finish the smoke readout, record the pre-run amendments, freeze, and run
  the preregistered acceptance (fresh preflight with the tray, six orders with A001
  dropped, three verdict readers). Then S0-6 PLC wiring and the G0 review package.

---

## 12. Risks and limitations

- **Wall cost.** Native lockstep runs cost about 8 s of wall time per simulated second
  for the dry chain; a 12-order acceptance takes about five hours. One Isaac instance
  runs at a time.
- **Modelling limits declared, not hidden.** The liquid in a container is rigid mass
  (no slosh or spill); jaws and walls are rigid; 120 Hz contact shows solver
  oscillation; a numerical ledger does not establish empirical plant accuracy. Each
  limit is stated in the report that relies on it.
- **Scope of claims.** Exploratory results (Q1, Q2) are pilots on one slice, not
  rankings. Event-service and native results are never pooled.
- **Prior work.** A whole factory with PLCs and AI agents acting through PLCs both
  exist; PlantArena's contribution must rest on causal closure, discrete handling,
  independent physical judgement and the study design, not on novelty of the parts.
- **Platform.** Results so far ran on Windows 11 with WSL2 (RTX 3090 and RTX 4060).
  Linux replication is prepared but not yet run. No project-wide license has been
  chosen yet.

---

## 13. Where to read more

| Topic | Document |
|---|---|
| Public overview | [README](../../README.md) |
| Goal and gates | [GOAL_TESTBED_CLOSED_LOOP_V1_EN](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md) |
| Current goal and phases | [ROADMAP](../../ROADMAP.md) |
| Every step with criteria and results | [PLAN_NEXT_STEPS_20261109_EN](../PLAN_NEXT_STEPS_20261109_EN.md) |
| Dated results | [PROGRESS](../PROGRESS.md) |
| Literature and positioning | [LITERATURE](../LITERATURE.md), [RELATED_WORK](../RELATED_WORK.md) |
| Earlier research design (capability-conditioned evaluation) | [RESEARCH_DESIGN](../RESEARCH_DESIGN.md), [FRAMEWORK_ARCHITECTURE](../FRAMEWORK_ARCHITECTURE.md) |
| AI-tester direction review | [AI_TESTER_DIRECTION_20261130_ZH](AI_TESTER_DIRECTION_20261130_ZH.md) |
| Stress tests | [Q2](../scenarios/PLANT_Q2_ADVERSARIAL_V2_20261119_EN.md), [Q1](../scenarios/PLANT_Q1_FAULTS_V3_20261121_EN.md) |
| Installation and running | [INSTALL](../INSTALL.md), [RUNNING](../RUNNING.md) |

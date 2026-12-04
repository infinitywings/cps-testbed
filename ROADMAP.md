# PlantArena roadmap

PlantArena is complete only when all eight gates of the
[goal](docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md) pass. This page is the short, public
view of the order of work. Each step's preregistered gate, criteria and result is in
[PLAN_NEXT_STEPS](docs/PLAN_NEXT_STEPS_20261109_EN.md); dated results are in the
[progress log](docs/PROGRESS.md). Work items are tracked as
[GitHub milestones](https://github.com/infinitywings/plantarena/milestones) (one per gate)
and [issues](https://github.com/infinitywings/plantarena/issues).

Legend: ✅ done · 🚧 in progress · ⬜ not started

## Current goal: design freeze (G0) with the wet-line fixes

**Goal 1, set 30 November 2026.** Close the open design issues S0 and the two wet-line
plant defects found in plan H, requalify the wet line on the revised plant, and freeze
the design so that sustained operation (S1) can start.

Done when all of these pass, each by its own preregistered reader. The two H-fixes passed their gates HF0–HF2 on
30 November ([report](docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md)), and all eight wet gates passed again on the revised plant
on 1 December ([report](docs/scenarios/WET_HFIX_REQUALIFY_20261130_EN.md)). S0-1 passed natively on 3 December
([report](docs/scenarios/S0_1_BOUNDARY_SINK_20261201_EN.md)). S0-2 (filled grip and drop recovery) and S0-6 (PLC
reconciliation wiring) passed on 3 December ([S0-2](docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md),
[S0-6P](docs/scenarios/S0_6_PLC_RECONCILIATION_20261203_EN.md)). The G0 review package is assembled and the
[design-freeze record](docs/scenarios/G0_DESIGN_FREEZE_20261203_EN.md) awaits the PI's review.
- [x] **H-fix: mix-low switch** ([#1](https://github.com/infinitywings/plantarena/issues/1)) reads the combined mix inventory with hysteresis; a
      driven drain to the switch shows no chatter.
- [x] **H-fix: isolating recirculation valve** ([#2](https://github.com/infinitywings/plantarena/issues/2)); a stopped recirculation passes no flow
      above the isolating-closure limit used for the other cuts.
- [x] **Wet requalification** on the revised plant ([#3](https://github.com/infinitywings/plantarena/issues/3)): the RQ, DC1, TR and H readers pass
      unchanged or with declared revisions.
- [x] **S0-1 boundary sink, native** ([#6](https://github.com/infinitywings/plantarena/issues/6)): at least 6 bodies per route reach the sink,
      support contact on every zone transit, no removal before the last zone, and
      back-pressure with collection paused.
- [x] **S0-2 filled grip, native** ([#7](https://github.com/infinitywings/plantarena/issues/7)): filled 1.10 kg ledge-grip lifts and forced-release
      drop recovery.
- [x] **S0-6 PLC wiring** ([#8](https://github.com/infinitywings/plantarena/issues/8)): FAULT_HELD reconciliation in the dry-line PLC program.
- [ ] **G0 review package** ([#9](https://github.com/infinitywings/plantarena/issues/9)): process graph, station purposes, support and clearance,
      gripper and load path, cycle chart, reservation and timeout semantics; then the
      design freeze is recorded.

Concentration and condensation (S0-5) stay in G1 but start after S1, as declared on
24 November; so G1 closes after this goal, not with it.

## Gates

| Gate | Status | Milestone work |
|---|---|---|
| G0 Process rationale | 🚧 | S0-1 ✅ (native, 3 December), S0-2 ✅ (native, 3 December), S0-3 ✅, S0-4 ✅, S0-5 (after S1) ⬜, S0-6 ✅ (PLC wiring, 3 December), review package 🚧 (freeze proposed, awaiting PI review) |
| G1 Wet loop | 🚧 | Lines, CIP, filling and switches ✅; mix-low hysteresis ✅ (HF1); isolating recirculation valve and inlet-high hysteresis ✅ (HF2); requalification ✅ (RQ-HFIX, 8/8); STAG-OPEN ⬜; concentration and condensation ⬜ |
| G2 Discrete loop | 🚧 | Fill to GOOD/REJECT export ✅; external container ingress ⬜; supported dock and boundary sink (S0-1) ✅; filled grip and drop recovery (S0-2) ✅ |
| G3 Control and clock | ✅ | R1–R4, C1–C3, Gate C (19 November) |
| G4 Sustained operation | ⬜ | S1 campaigns at 18.5 packages per hour on both lines, with CIP, changeovers, planned stops and restarts |
| G5 Coupling, faults, recovery | ⬜ | S2 fault matrix with matched references: receiver blockage, utility and CIP interruption, no-container fill, bad closure, jam and drop, false ready, lost receipt, full stocks |
| G6 Interfaces | ⬜ | Versioned contracts for testbed, controller, detector, evaluator, threat profile and knowledge, with separate privileges |
| G7 Reproducible evidence | ⬜ | Frozen identities, normal and abnormal native recordings, walkthrough, raw-data audit, RKA hash readback; Linux replication L1–L4 |

## Phases

- ✅ **R: dry chain under PLC and ROS 2.** R1 UR10 through ROS 2; R2 cell supervisor on
  the IEC PLC; R3 PLC to ROS 2 handoff; R4 every dry controller on the PLC.
- ✅ **C: wet and dry chains on one clock.** C1 one PLC and clock; C2 dosing requests and
  grants; C3 restarts and epochs; Gate C dual-line campaign with causal trace.
- ✅ **Q: exploratory stress tests** (not gate evidence). Q2 adversarial search, Q1 single
  bounded faults.
- 🚧 **S0: design resolutions and plant fixes** (current goal).
- ⬜ **S1: sustained operation** (G4).
- ⬜ **S2: faults and recovery** (G5).
- ⬜ **G: interfaces and release package** (G6, G7).
- ⬜ **L: Linux replication** (L1 install, L2 wet cross-machine, L3 native dry cycle,
  L4 remove Windows-only launch code).

## After the gates: the first study

Can tester agents find and substantiate blind spots of a frozen industrial defence,
judged by independent readers, on the whole plant; and what do process knowledge and
run-to-run feedback add over strong non-AI baselines at the same budget? Design and
requirements: [plan section 5b](docs/PLAN_NEXT_STEPS_20261109_EN.md#5b-after-g7-the-first-study-tester-agents-and-defence-blind-spots).
Related work: [literature survey](docs/LITERATURE.md).

## Working rules

Every gate is preregistered before it runs, run fresh, read by an independent reader,
and every failure is kept beside its declared revision; see
[CONTRIBUTING](CONTRIBUTING.md).

**Tiered acceptance (from 3 December 2026).** S0-1N took seven launches over three days.
Most of its failures were reader or tooling defects, and each one cost a full native rerun
of several hours. Rigor is therefore matched to what a result is used for. Every failure
is still kept and every revision is still declared before it is applied.

- **Tier A: gate evidence.** Applies when a gate (G0–G7) closes, for example the G0 design
  freeze or the G4 campaigns. Tier A runs are preregistered, long, native and fresh, and
  are read by independent readers. A gate's long run exercises all the sub-phase
  behaviours together, so it re-checks every Tier B result.
- **Tier B: sub-phase engineering.** Applies to items such as S0-x and individual S2
  cases. The work is declared first. The native run is the shortest one that exercises
  the behaviour, for example two or three orders rather than twelve shipped bodies.
  - **Reader-only faults.** If physics and control ran as declared and only a reader is
    wrong, the fix is a declared reader revision and a re-read of the stored run. The
    physics is not rerun.
  - **Thresholds.** Pass/fail criteria cover only what later gates and the study rely
    on. Finer quantities are reported, not judged.
- **Reader rehearsal.** Before any native run longer than 30 minutes, every reader is run
  on a short smoke run of the same configuration.
- **Parallel work.** Python, PLC and reader work proceed in a separate worktree while
  native runs are in progress.

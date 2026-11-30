<p align="center">
  <img src="docs/figures/banner.svg" alt="PlantArena: a physically closed factory testbed for evaluating anomaly detectors and attackers on industrial control" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-research%20preview-orange" alt="Status: research preview">
  <img src="https://img.shields.io/badge/OpenModelica-1.27.1-1f6feb" alt="OpenModelica 1.27.1">
  <img src="https://img.shields.io/badge/Isaac%20Sim-6.2-76B900" alt="Isaac Sim 6.2">
  <img src="https://img.shields.io/badge/ROS%202-Jazzy-22314E" alt="ROS 2 Jazzy">
  <img src="https://img.shields.io/badge/OpenPLC-IEC%2061131--3-a35f0f" alt="OpenPLC, IEC 61131-3">
  <img src="https://img.shields.io/badge/python-%E2%89%A53.11-3776AB" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/platform-Windows%20(WSL2)%20%7C%20Linux-lightgrey" alt="Platform: Windows with WSL2, or Linux">
</p>

<p align="center">
  <a href="#why-plantarena">Why</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#project-status">Status</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#documentation">Docs</a> ·
  <a href="#citation">Citation</a>
</p>

**PlantArena** is an open testbed of a small factory in which the physics, the
control software and the clock are all real and causally closed. A liquid product
is mixed and reacted on two wet lines, dosed into containers, capped, checked,
handled by a UR10 robot and exported, with finite stocks and no part ever
teleported or respawned. It is built so that anomaly detectors and adversarial
testers can be evaluated against a plant whose every effect has a physical cause.

> [!NOTE]
> **Research preview.** The control and clock gate (G3) has passed; the wet and
> discrete loops are partly qualified; sustained operation, fault recovery,
> interfaces and the release package (G4–G7) are still open. Detector benchmarks
> and attacker comparisons will be published only after all eight gates pass.

<p align="center">
  <img src="docs/evidence/native-line-cycle-slm2b-20261103/actual_q502_frame.png" alt="Isaac Sim footage of the dry chain: two conveyors, filling and capping, the UR10 cell and the Q502 lid-retention fixture, fed by the native wet plant" width="85%">
  <br>
  <sub>Native footage of a qualified run (<a href="docs/scenarios/NATIVE_CYCLE_F2_20261103_EN.md">F2</a>): the dry chain in Isaac Sim, fed by the OpenModelica wet plant. No attack applied.</sub>
</p>

## Why PlantArena

Most ICS security testbeds either run real controllers against a thin, scripted
plant, or simulate the plant in detail but skip the controllers and the shared
clock. Detection and attack results on such benches can rest on effects the plant
could never produce. PlantArena closes that gap:

- **Causally closed physics.** Material and energy move only through modeled
  transfers: finite supplies, metered pipes and pumps, shared hot and cold
  utilities, CIP, gravity dosing, and rigid-body containers and lids with contact.
- **Real control stack.** Recipe, CIP, filling and the dry-cell supervisor run as
  IEC 61131-3 programs on the official OpenPLC runtime; the UR10 runs through ROS 2
  Jazzy and ros2_control; independent level and thermal trips protect the plant.
- **One causal clock.** Every participant steps in lockstep through declared
  bridges, with restart and epoch handling, so a command and its physical
  response can be traced end to end.
- **Pluggable experiment layer.** Detectors (GDN, MinMax), testers (Random, GA, an
  LLM), faults and oracles plug in from outside the testbed boundary.
- **Evidence first.** Every gate is preregistered, run fresh, read by an
  independent reader that recomputes it from raw traces, and every failure is kept
  beside its declared revision.

## Architecture

<p align="center">
  <img src="docs/figures/overview.svg" alt="PlantArena boundary and components: an outside experiment layer plugs into the testbed; inside the dashed boundary are the PLC and ROS 2 control layer, one causal clock with its bridges, the wet process in OpenModelica and the dry chain in Isaac Sim; empty containers enter and finished packages leave at the boundary" width="100%">
</p>

The dashed line is the testbed boundary. Inside it are the plant, its control and
its clock. Outside it are the experiment runner, the detectors and testers under
evaluation, fault profiles with their oracles, and the readers that judge each run.
Material crosses the boundary in two places only: empty containers enter at the
filler, and a finished package leaves after resting 60 s on the last outbound dock
zone, as a customer collection. A full dock blocks the line upstream rather than
discarding anything.

| Component | Role | Built on | Code |
|---|---|---|---|
| Wet plant | Supplies, dual mix/reactor lines, utilities, CIP, buffer, dosing | OpenModelica 1.27.1, MSL, Buildings 14 | [`models/materialflow`](models/materialflow), [`sim/processnet`](sim/processnet) |
| Dry chain | Containers and lids from filling to export and the dock | Isaac Sim 6.2, PhysX | [`sim/materialflow`](sim/materialflow) |
| PLC programs | Wet recipe/CIP/filling; dry-cell supervisor and controllers | OpenPLC runtime, STruC++ | [`plc`](plc) |
| Robot control | UR10 trajectories and grip | ROS 2 Jazzy, ros2_control | [`sim/robotcell`](sim/robotcell), [`configs/robot`](configs/robot) |
| Clock and bridges | Lockstep stepping, typed I/O, restarts | OPC UA, Modbus/TCP, Zenoh | [`sim/processnet`](sim/processnet), [`sim/materialflow`](sim/materialflow) |
| Experiment layer | Campaigns, detectors, testers, faults, oracles | Python, PyTorch | [`sim/runner`](sim/runner), [`sim/detectors`](sim/detectors) |
| Readers | Independent recomputation of balances, protections, custody | Python | [`setup`](setup) (`audit_*.py`, `check_*.py`) |

The [material chain](docs/figures/material_chain.svg) and the
[experiment workflow](docs/figures/workflow.svg) have their own figures.

## Project status

<p align="center">
  <img src="docs/figures/gates.svg" alt="Completion gates G0 to G7: G3 control and clock passed; G0 process rationale in progress; G1 wet loop and G2 discrete loop partly qualified; G4 to G7 not started" width="100%">
</p>

PlantArena counts as complete only when all eight gates of the
[goal](docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md) pass. As of 30 November 2026:

| Gate | Status | Key evidence |
|---|---|---|
| G0 Process rationale | 🟡 In progress | [S0 design resolutions](docs/PLAN_NEXT_STEPS_20261109_EN.md#4-phase-s--sustained-operation-faults-and-recovery-g4-g5): 2 closed, 2 coded, 2 open |
| G1 Wet loop | 🟡 Partly qualified | [RQ](docs/scenarios/WET_NATIVE_REQUALIFY_SLM2B_20261104_EN.md), [DC1](docs/scenarios/WET_NATIVE_DUALCIP_SLM2B_20261105_EN.md), [TR](docs/scenarios/WET_NATIVE_TRIP_SLM2B_20261105_EN.md), [H](docs/scenarios/WET_NATIVE_HIGH_TRIP_SLM2B_20261106_EN.md); concentration and two plant fixes open |
| G2 Discrete loop | 🟡 Partly qualified | [F2](docs/scenarios/NATIVE_CYCLE_F2_20261103_EN.md), [F2-R](docs/scenarios/NATIVE_REJECT_PATH_F2R_20261104_EN.md); container ingress, boundary sink and filled grip open |
| G3 Control and clock | 🟢 Passed | [R1](docs/scenarios/ROS2_ROBOT_GATE_R1_20261109_EN.md)–[R4](docs/scenarios/DRY_LINE_PLC_GATE_R4_20261116_EN.md), [C1](docs/scenarios/PLANT_PLC_GATE_C1_20261117_EN.md)–[C3](docs/scenarios/PLANT_RESTART_GATE_C3_20261117_EN.md), [Gate C](docs/scenarios/PLANT_DUAL_LINE_GATE_C_20261119_EN.md) (19 November) |
| G4 Sustained operation | ⚪ Not started | S1 campaigns at 18.5 packages per hour |
| G5 Faults and recovery | ⚪ Not started | S2 fault matrix |
| G6 Interfaces | ⚪ Not started | Versioned module contracts |
| G7 Reproducible evidence | ⚪ Not started | Frozen release, recordings, Linux replication |

**Early stress tests** on the qualified slice (exploratory, not gate evidence): an
LLM-guided attack drove off-spec batches past a GDN detector with no alarm while
MinMax alarmed ([Q2](docs/scenarios/PLANT_Q2_ADVERSARIAL_V2_20261119_EN.md)), and
two single actuator faults caused silent harm on line 2 while the PLC reported
normal completion ([Q1](docs/scenarios/PLANT_Q1_FAULTS_V3_20261121_EN.md)).

**Roadmap.** Close S0 and freeze the design → S1 sustained campaigns (G4) → S2
fault matrix (G5) → interface contracts and release package (G6, G7) → Linux
replication → detector and attacker benchmarks. The full plan, with each step's
gate and criteria, is in [PLAN_NEXT_STEPS](docs/PLAN_NEXT_STEPS_20261109_EN.md);
dated results are in the [progress log](docs/PROGRESS.md).

## Quick start

**Requirements.** Windows 11 with WSL2, or Ubuntu 22.04; an NVIDIA RTX GPU for
Isaac Sim; [uv](https://docs.astral.sh/uv/) and Git. All results so far ran on
Windows 11 + WSL2 (RTX 3090 and RTX 4060).

Clone the repository and run the unit tests, which need no simulator:

```bash
git clone https://github.com/infinitywings/cps-testbed.git plantarena
cd plantarena
uv sync
uv run python -m unittest discover -s tests -p "test_materialflow_*.py"
```

The full plant needs four isolated runtimes: an OpenModelica distro, Isaac Sim with
ROS 2 Jazzy (Pixi), the OpenPLC toolchain, and an analysis Python. None of them
changes a system-wide install. Follow the [installation guide](docs/INSTALL.md)
for Windows/WSL2 or the one-script Linux path, then
[run an experiment](docs/RUNNING.md): a plant build, a closed-loop run, a replay
reference and an independent reader.

## Repository layout

```text
models/materialflow/   Modelica sources of the wet plant
sim/materialflow/      dry chain, wet-line controllers, outbound receiving, dry-PLC twin
sim/processnet/        native OpenModelica owner, clock and typed input bridge
sim/runner/            experiment engine, adapters, testers, LLM search
sim/detectors/         GDN and baselines
sim/robotcell/         ROS 2 / ros2_control robot cell
plc/                   IEC 61131-3 programs and OpenPLC adapters
setup/                 builders, runners, readers, installers, figure scripts
configs/               frozen plans, design parameters, runtime pins
docs/                  goal, plan, progress log, reports (scenarios/), evidence/
tests/                 unit and contract tests
```

Run outputs, raw traces and pinned upstream checkouts (`outputs/`, `external/`) are
not in Git. Older backends (`sim/twotank`, `sim/plantwide`, `sim/batchline`,
`sim/mujoco`, `sim/isaac`, PLC-Lab/Blender models) keep their own narrower evidence
and are not interchangeable with the current chain.

## Documentation

| | |
|---|---|
| [Installation](docs/INSTALL.md) | Windows/WSL2 runtimes, Linux host script, local configuration |
| [Running experiments](docs/RUNNING.md) | Plant builds, closed-loop runs, references and readers |
| [Goal and gates](docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md) | What "complete" means: G0–G7 |
| [Plan](docs/PLAN_NEXT_STEPS_20261109_EN.md) | Ordered steps, criteria and results |
| [Progress log](docs/PROGRESS.md) | Dated results, newest first |
| [Documentation index](docs/README.md) | Every report by gate, and what is historical |
| [Contributing](CONTRIBUTING.md) | Research rules and how to report problems |

## Citation

If you use PlantArena in your research, please cite it as below (GitHub's
"Cite this repository" button reads the same entry from
[`CITATION.cff`](CITATION.cff)):

```bibtex
@misc{plantarena2026,
  title        = {PlantArena: A Physically Closed Factory Testbed for Evaluating
                  Anomaly Detectors and Attackers on Industrial Control},
  author       = {{PlantArena contributors}},
  year         = {2026},
  howpublished = {\url{https://github.com/infinitywings/cps-testbed}},
  note         = {Research preview}
}
```

## License

No project-wide license has been chosen yet, so all rights are reserved for now.
Third-party components keep their own terms, including GDN, OpenPLC (MIT) and
STruC++ (GPL-3.0 with the runtime-library exception); see [`third_party`](third_party).

## Acknowledgements

PlantArena builds on [OpenModelica](https://openmodelica.org/), the Modelica
Standard Library, the LBNL [Buildings](https://simulationresearch.lbl.gov/modelica/)
library, [NVIDIA Isaac Sim](https://developer.nvidia.com/isaac/sim),
[ROS 2](https://docs.ros.org/en/jazzy/) and ros2_control,
[OpenPLC](https://autonomylogic.com/) and STruC++,
[GDN](https://github.com/d-ailin/GDN), and the [Qwen](https://github.com/QwenLM)
models used as an LLM tester.

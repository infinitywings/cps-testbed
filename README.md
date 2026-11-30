# CPS Testbed

An executable, physically closed testbed of a small factory, built to evaluate
anomaly detectors and adversarial testers for industrial cyber-physical systems
(CPS). A liquid product is mixed and reacted on two wet lines, filled into
containers, capped, checked, handled by a UR10 robot and exported. Every step runs
as simulated physics under real control software (IEC 61131-3 on OpenPLC, ROS2),
on one causal clock, with finite stocks and no teleporting or respawning of parts.

**Where it stands (30 November 2026).** The control and clock gate (G3) has passed,
the wet and discrete loops are partly qualified, and the open design issues (S0)
are being closed before the design freeze. Sustained operation, fault recovery,
interfaces and the final evidence package (G4–G7) have not started. Detector
training and Random/GA/Qwen comparisons wait until all eight gates pass.

## Overview: boundary and components

<p align="center"><img src="docs/figures/overview.svg" alt="CPS testbed boundary and components: an outside experiment layer (runner, detectors, testers, faults and oracles, independent readers) plugs into the testbed; inside the dashed boundary are the PLC and ROS2 control layer, one causal clock with its bridges, the wet process in OpenModelica and the dry chain in Isaac Sim; empty containers enter and finished packages leave at the boundary" width="100%"></p>

**What is inside the testbed boundary**
- **Physical plant.** The wet process (OpenModelica): finite water and stock
  supplies, two mixing/reactor lines on shared hot and cold utilities, CIP, a buffer
  and dosing heads. The dry chain (Isaac Sim, PhysX): fill and cap, checkweigh, UR10
  handling with the Q502 lid-retention proof, and GOOD/REJECT export onto a powered
  outbound dock. The same container and lid identities run through the whole chain.
- **Control.** The wet-line and dry-cell programs in IEC 61131-3 on the official
  OpenPLC runtime, the UR10 through ROS2 Jazzy and ros2_control, and independent
  protections (level and thermal trips).
- **One causal clock.** All participants step in lockstep through declared bridges
  (OPC UA input bridge, Modbus/TCP, Zenoh), with restart and epoch handling.

**What plugs in from outside** (through versioned interfaces, gate G6): the
experiment runner, detectors (GDN, MinMax), testers (Random, GA and a Qwen LLM on
the LAN), fault and threat profiles with their oracles, and the independent readers
that recompute every result from raw traces.

**Where material crosses the boundary.** Empty containers enter at the filler
(external ingress is still open in G2). A package leaves only at the last outbound
dock zone, after resting there for 60 s, as a customer collection (S0-1). A full
dock blocks upstream instead of discarding anything.

| Component | Role | Runs on | Code |
|---|---|---|---|
| Wet plant | Supplies, dual lines, utilities, CIP, buffer, dosing | OpenModelica 1.27.1 in a dedicated WSL distro (or native Linux) | `models/materialflow/`, `sim/processnet/` |
| Dry chain | Containers and lids from filling to export and the dock | Isaac Sim 6.2, PhysX | `sim/materialflow/native_*.py`, `receiving.py` |
| PLC programs | Wet recipe/CIP/filling; dry-cell supervisor and controllers | OpenPLC v4 runtime, STruC++ | `plc/` |
| Robot control | UR10 trajectories and grip | ROS2 Jazzy, ros2_control, Pixi | `sim/robotcell/`, `configs/robot/` |
| Clock and bridges | Lockstep stepping, typed I/O, restarts | Python, OPC UA, Modbus/TCP, Zenoh | `sim/processnet/`, `sim/materialflow/` |
| Experiment layer | Campaigns, detectors, testers, faults, oracles | Python | `sim/runner/`, `sim/detectors/` |
| Readers | Independent recomputation of balances, protections, custody | Python | `setup/audit_*.py`, `setup/check_*.py` |
| Knowledge and evidence | Preregistered plans, reports, hashes | RKA, Git | `docs/scenarios/`, `docs/evidence/` |

## Status — 30 November 2026

<p align="center"><img src="docs/figures/gates.svg" alt="Completion gates G0 to G7: G3 control and clock passed; G0 process rationale in progress; G1 wet loop and G2 discrete loop partly qualified; G4 to G7 not started" width="100%"></p>

| Gate | Status | Evidence and what is missing |
|---|---|---|
| **G0** Process rationale | In progress | Six design issues resolved on 24 November ([phase S0](docs/PLAN_NEXT_STEPS_20261109_EN.md#4-phase-s--sustained-operation-faults-and-recovery-g4-g5)): cycle chart and station purposes closed; boundary sink and FAULT_HELD reconciliation coded; filled-grip runs, concentration and two plant fixes open. Then the design freeze. |
| **G1** Wet loop | Partly qualified | Dual lines with recipe, CIP, filling and every protection switch ([RQ](docs/scenarios/WET_NATIVE_REQUALIFY_SLM2B_20261104_EN.md), [DC1](docs/scenarios/WET_NATIVE_DUALCIP_SLM2B_20261105_EN.md), [TR](docs/scenarios/WET_NATIVE_TRIP_SLM2B_20261105_EN.md), [H](docs/scenarios/WET_NATIVE_HIGH_TRIP_SLM2B_20261106_EN.md)). Open: concentration/condensation, the mix-low switch chatter, the non-isolating recirculation pump. |
| **G2** Discrete loop | Partly qualified | Same bodies and lids from fill to GOOD/REJECT export ([F2](docs/scenarios/NATIVE_CYCLE_F2_20261103_EN.md), [F2-R](docs/scenarios/NATIVE_REJECT_PATH_F2R_20261104_EN.md)). Open: external container ingress, the boundary sink run, the filled 1.10 kg grip. |
| **G3** Control and clock | **Passed** | UR10 through ROS2 ([R1](docs/scenarios/ROS2_ROBOT_GATE_R1_20261109_EN.md)); cell and dry line on the IEC PLC ([R2](docs/scenarios/PLC_CELL_GATE_R2_20261110_EN.md), [R3](docs/scenarios/ROBOT_JOB_BRIDGE_GATE_R3_20261110_EN.md), [R4](docs/scenarios/DRY_LINE_PLC_GATE_R4_20261116_EN.md)); wet and dry on one PLC and clock ([C1](docs/scenarios/PLANT_PLC_GATE_C1_20261117_EN.md), [C2](docs/scenarios/PLANT_PLC_DOSE_GATE_C2_20261117_EN.md)); restarts and epochs ([C3](docs/scenarios/PLANT_RESTART_GATE_C3_20261117_EN.md)); the dual-line campaign with causal trace ([Gate C](docs/scenarios/PLANT_DUAL_LINE_GATE_C_20261119_EN.md), 19 November). |
| **G4** Sustained operation | Not started | S1 campaigns at 18.5 packages per hour (0.8 of the measured robot-cell bottleneck, 155.7 s per package). |
| **G5** Faults and recovery | Not started | S2 fault matrix with matched references. |
| **G6** Interfaces | Not started | Versioned contracts for testbed, controller, detector, evaluator, threat profile and knowledge. |
| **G7** Reproducible evidence | Not started | Frozen identities, normal and abnormal recordings, walkthrough; Linux replication (L1–L4). |

**Stress tests on the qualified slice (exploratory, not gate evidence).**
- [Q2 v2](docs/scenarios/PLANT_Q2_ADVERSARIAL_V2_20261119_EN.md) (attacks): a
  Qwen-guided attack drove off-spec batches past GDN with no alarm; MinMax alarmed.
- [Q1 v3](docs/scenarios/PLANT_Q1_FAULTS_V3_20261121_EN.md) (single bounded
  faults): two silent harms on line 2, a stall from a forced cold jacket and a short
  off-spec finish from a forced stock inlet while the PLC reported "all done".

**Next.** Close S0 (the native boundary-sink run, the filled-grip runs, the two
wet-line fixes), freeze the design, then S1 and S2. The ordered plan with gates and
criteria is [PLAN_NEXT_STEPS](docs/PLAN_NEXT_STEPS_20261109_EN.md); the dated log is
[PROGRESS](docs/PROGRESS.md); the gate definitions are in the
[goal](docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md).

## How it fits together

<p align="center"><img src="docs/figures/material_chain.svg" alt="Material chain: water and stock supplies, mix tanks, jacketed reactor, buffer, receiver and dosing heads, into the dry chain from containers through fill, cap, weigh, robot handling and the Q502 proof to GOOD or REJECT export" width="100%"></p>

<p align="center"><img src="docs/figures/workflow.svg" alt="Experiment workflow: preregister, plant build, closed-loop run, replay reference, independent reader, then publish on a pass or keep the failure and declare a revision" width="100%"></p>

![Native commissioning endpoint](docs/evidence/original-body-cycle-20261027/actual_final_frame.png)

The overview and gate figures are drawn by
[`setup/make_overview_figures.py`](setup/make_overview_figures.py), which also writes
the same layout as an editable Claude Design canvas; the material-chain and workflow
figures by [`setup/make_readme_figures.py`](setup/make_readme_figures.py). Edit the
script and rerun it to update a figure.

## Repository layout

| Path | Contents |
|---|---|
| `models/materialflow/` | Modelica sources of the wet plant (supplies, lines, utilities, CIP, filling; SLM-2b is `CPSWetThermalSLM*.mo`) |
| `sim/materialflow/` | Wet-line controllers, the native dry chain (`native_*.py`), outbound receiving and the dry-PLC twin |
| `sim/processnet/` | Native OpenModelica owner, clock and typed input bridge (`native_io.py`, `native_input_bridge.c`) |
| `sim/runner/` | Experiment engine, adapters (`plant_native`, `plant_fault`), testers, LLM search |
| `sim/detectors/` | GDN (torch 2 / PyG 2) and baselines |
| `plc/` | IEC 61131-3 programs and their OpenPLC adapters (`wet_line/`, `dry_line/`, `plant*/`) |
| `sim/robotcell/`, `sim/native_factory/` | ROS2/ros2_control robot cell and earlier PLC prototypes |
| `setup/` | Builders, runners, readers (`audit_*.py`, `check_*.py`), figure scripts and runtime installers |
| `configs/` | Frozen plans, design parameters (`design/`) and runtime pins (`modelica/`, `robot/runtime/`) |
| `docs/` | Goal, plan, progress log and the [documentation index](docs/README.md) |
| `docs/scenarios/` | One report per preregistered plan: design, plan, results, failures and scope |
| `docs/evidence/` | Small portable copies of readbacks, plans and launch scripts |
| `tests/` | Unit and contract tests |
| `outputs/` | **Not in Git.** Every run, build and raw trace |
| `external/` | **Not in Git.** Pinned OpenPLC runtime and STruC++ checkouts |

Older backends (`sim/twotank`, `sim/plantwide`, `sim/batchline`, `sim/mujoco`,
`sim/isaac`, PLC-Lab/Blender models) keep their own narrower evidence. Their results
are not interchangeable with the current chain. The README of 29 October is archived
in [docs/history](docs/history/README_20261029_EN.md).

## Deployment

Two host types are supported. All results so far ran on **Windows 11 with WSL2**.
A **native Linux host** (Ubuntu 22.04, NVIDIA GPU) uses the same pins through one
script; see [Linux host](#linux-host-ubuntu-2204--nvidia-gpu) below.

The Windows setup runs on **Windows 11 with WSL2 and an NVIDIA GPU**. It has been used on an
RTX 3090 / 128 GB desktop and an RTX 4060 laptop. It uses four isolated runtimes;
none of them changes a system-wide Python, ROS or Modelica install.

| Runtime | Used for | Location (default) |
|---|---|---|
| Base Python (uv) | Unit tests, lightweight tools | `.venv` from `pyproject.toml` / `uv.lock` |
| Analysis Python | Windows-side readers (`setup/audit_*.py`) | any Python ≥ 3.11 with NumPy; this machine uses `C:/cps-envs/gdn` |
| OpenModelica WSL distro | Compiling and running the native wet plant; OpenPLC build and runtime | WSL distro `CPS-OpenModelica-1.27.1`, tools under `/opt/cps-modelica` |
| Isaac Sim + ROS2 (Pixi) | Native dry chain, UR10, ROS2 Jazzy | `C:/cps-envs/robot-platform` |

Each runtime is pinned in `configs/`:
- **OpenModelica.** OMC 1.27.1, MSL 4.1.0 and the image digest in
  `configs/modelica/runtime.json`; Buildings 14 in
  `configs/modelica/buildings_14_0_0.json`; locked Python dependencies in
  `configs/modelica/*.lock`.
- **Isaac Sim / ROS2.** `configs/robot/runtime/pixi.toml`, `pixi.lock` and
  `pip-overlay.txt`.
- **PLC toolchain.** OpenPLC runtime `8d69d935…` and STruC++ `fcccfbdf…` (0.7.0).

### 0. Base tools

Install Git, [uv](https://docs.astral.sh/uv/), Node.js ≥ 22 (24.22.1 is used here) and
WSL2. Enable Windows long paths. Then clone:

```powershell
git clone https://github.com/infinitywings/cps-testbed.git CPS
cd CPS
uv sync
```

```powershell
uv run python -m unittest discover -s tests -p "test_materialflow_*.py"
```

`codex/native-factory-loop` is the working branch; `main` is kept at the same commit.

### 1. OpenModelica WSL distro

The plant compiles and runs in a dedicated distro built from the official
`openmodelica/openmodelica:v1.27.1-minimal` image. No Docker is needed.

1. **Fetch and flatten the image.** This verifies its digest and writes `rootfs.tar`:

   ```powershell
   uv run python setup/fetch_modelica_image.py --output outputs/modelica_stage/image_v1
   ```

2. **Import it as a separate distro.** Do not reuse an existing Ubuntu:

   ```powershell
   wsl --import CPS-OpenModelica-1.27.1 C:\wsl\CPS-OpenModelica-1.27.1 outputs\modelica_stage\image_v1\rootfs.tar
   ```

3. **Create the solver Python.** As root inside the distro, run
   `setup/modelica_python_wsl.sh <repo path>`. It expects a uv Linux tarball
   (`outputs/modelica_stage/uv-linux.tar.gz`) and a current CA bundle
   (`outputs/modelica_stage/mozilla-ca.pem`). Download both from the uv and curl
   releases.

4. **Install the libraries:**
   - MSL with `setup/install_modelica_library.py <archive> <destination>`. The
     archive hashes are in `runtime.json`.
   - Buildings 14 with `setup/prepare_buildings_library.py`.

5. **Create the OPC UA client.** It is a separate venv at
   `/opt/cps-modelica/opcua-client-2.1.0`, built by
   `setup/prepare_native_opcua_client.py` from offline wheels against
   `configs/modelica/native_opcua_client.lock`.

6. **Build the hash-bound input bridge:**

   ```bash
   /opt/cps-modelica/venv/bin/python setup/build_native_input_bridge.py --output outputs/<new>/input_bridge_build_v1
   ```

Steps 3–5 read staged inputs under `outputs/` (installers, archives, wheels), which
Git does not carry. Fetch them again from the official sources (the hashes are in
`configs/`), or ask for the packaged staging folder.

Run every WSL command from the repository root:

```powershell
wsl -d CPS-OpenModelica-1.27.1 --cd /mnt/c/<path to>/CPS -- /opt/cps-modelica/venv/bin/python <script> <args>
```

With `PYTHONPATH` set to the repository root, use `/opt/cps-modelica/venv/bin/python`
for builds and the OPC UA client's `bin/python` for runs (see any
`docs/evidence/*/launch_*.sh`).

### 2. Isaac Sim and ROS2 Jazzy

In PowerShell, from the repository root:

```powershell
.\setup\robot_runtime.ps1 -Dest C:\cps-envs\robot-platform -InstallSim
```

This installs Pixi 0.82, ROS2 Jazzy from RoboStack, PyTorch cu128 and Isaac Sim 6.2
into `C:\cps-envs\robot-platform`, then checks the ROS2 imports and writes a runtime
inventory. The environment uses `ROS_DOMAIN_ID=72` and `rmw_zenoh_cpp`. Runners start
their own Zenoh router on `127.0.0.1:7472`, and **only one Isaac/ROS instance may run
at a time**.

### 3. OpenPLC and STruC++ (PLC work only)

Clone the two pinned upstreams into `external/` (ignored by Git) and leave them
unmodified. The builders refuse a modified or mismatched checkout.

```powershell
git clone https://github.com/Autonomy-Logic/openplc-runtime.git external/openplc-runtime
git -C external/openplc-runtime checkout 8d69d935a7915bef9b67bbea46cf87c68d112246
```

```powershell
git clone https://github.com/Autonomy-Logic/STruCpp.git external/strucpp
git -C external/strucpp checkout fcccfbdf53704fad1f5e71dd2a05d440b9028b47
```

Install STruC++'s locked npm dependencies and build it with `tsc`. Then compile the
ST program on Windows, and build the runtime and shared libraries in the distro:

```powershell
node setup/compile_wet_plc.mjs outputs/<new>/plc_build_v1/generated
```

```powershell
wsl -d CPS-OpenModelica-1.27.1 --cd <repo> -- /opt/cps-modelica/venv/bin/python setup/build_wet_plc.py --output outputs/<new>/plc_build_v1
```

The first build compiles `plc_main` with CMake. Install `cmake` and `build-essential`
in the distro if they are missing. One OpenPLC runtime runs per distro.

### Linux host (Ubuntu 22.04 · NVIDIA GPU)

On Linux the Modelica runtime, OpenPLC and Isaac Sim all run natively; no WSL is
involved. The bridges launch the Modelica worker directly
(`sim/processnet/bridge.linux_command`). From the repository root:

```bash
sudo setup/linux/setup_cps_linux.sh modelica
```

```bash
setup/linux/setup_cps_linux.sh bridge outputs/linux_bridge_v1
setup/linux/setup_cps_linux.sh plc outputs/linux_plc_build_v1
setup/linux/setup_cps_linux.sh robot ~/cps-envs/robot-platform
setup/linux/setup_cps_linux.sh check
```

- **`modelica`** (as root) installs:
  - OMC 1.27.1 from the official apt repository (the WSL setup imports the pinned
    image instead; this is the declared difference);
  - Python 3.13.13 with the hash-locked requirements;
  - the OPC UA client venv;
  - MSL and Buildings 14.
- **`robot`** installs ROS2 Jazzy from
  [`configs/robot/runtime-linux/pixi.lock`](configs/robot/runtime-linux/pixi.lock)
  (same package versions as the Windows lock) and the same Isaac Sim pip overlay.
- **`check`** prints the GPU, the compiler, the runtimes and the unit-test result.

Status: `check` passes inside the WSL distro. The full installation has not yet run
on a native Linux GPU host; that is step L1 of the
[plan](docs/PLAN_NEXT_STEPS_20261109_EN.md#6-phase-l--reproducing-on-another-machine-linux-with-an-nvidia-gpu).
On Linux, run the WSL commands in this README directly from the repository root,
without the `wsl -d … --` prefix.

## Running an experiment

Each experiment follows the same pattern:
- a plant build;
- a run;
- an offline replay reference of the run's consumed commands;
- an independent reader.

The exact commands of every qualified run are kept as `launch_*.sh` in
`docs/evidence/<plan>/`. These examples use the single filling line (run in the
distro, from the repository root):

```bash
VPY=/opt/cps-modelica/venv/bin/python; CPY=/opt/cps-modelica/opcua-client-2.1.0/bin/python; export PYTHONPATH=$PWD
O=outputs/my_run_20261109; BRIDGE=outputs/<bridge build>
# Plant: the adopted SLM-2b filling line
$VPY setup/build_native_io_bounded.py --profile filling-slt-line-input --seconds 7200 --tolerance 1e-9 --wall-seconds 1800 --output $O/build_v1
# Recipe R1, CIP, R2 with filling, Python controller
$CPY setup/run_native_recipe.py --cip --filling --steady-local SLT --build $O/build_v1 --input-bridge $BRIDGE \
  --line R1,CIP,R2@2 --horizon 7000 --tail 30 --wall-seconds 7200 --output $O/run_v1
```

- **Reference and reader.** `setup/make_replay_reference.py`, then
  `build_native_io_bounded.py --profile replay-reference`, then
  `setup/audit_native_line_filling.py`. See
  `docs/evidence/dualcip-slm2b-20261105/launch_dc1_v1.sh` for the full sequence.
- **The same plant under the IEC PLC.** Swap in `setup/run_native_plc_recipe.py
  --plc-build <plc build>`; see `docs/evidence/wet-plc-p-20261105/launch_p_v1.sh`.
- **Driven trips.** Run `setup/run_native_trip_driver.py --program high-a|high-b|thermal`;
  see `docs/evidence/high-trip-20261106/launch_h_v2.sh`.
- **Native dry cycle (Isaac).**
  - Command: `C:/cps-envs/robot-platform/tools/pixi.exe run --manifest-path
    C:/cps-envs/robot-platform/pixi.toml python sim/materialflow/native_robot_cycle.py ...`.
  - It requires the source-matched admission artifacts named in its report.
  - A full cycle takes about an hour of wall time.

## Working rules

- **Preregister, then run.** Freeze the plan, criteria and source hashes in the
  report and in RKA before any gate run. Make every revision a declared new version
  with a fresh run, and keep every failure beside its revision.
- **Fresh outputs.** Every run writes a new directory under `outputs/`; the runners
  refuse to overwrite one.
- **One owner at a time.** Run one native OpenModelica owner per step, one
  Isaac/ROS instance, and one OpenPLC runtime per distro. Never kill every
  Python/WSL process to clean up.
- **Readers are independent.** They recompute balances, protection logic and
  custody from the raw rows, and never correct the controller.
- **Never commit secrets.** That covers credentials, `runtime/online.dpapi`,
  runtime logs and dependency trees. `sites/` is a separate Git repository.

## Local configuration and evidence

Copy [`.env.example`](.env.example) to `.env.local` and provide your own local model
credential if required. The service URL/model are configured separately in
`configs/runner/local_llm.json`; the committed LAN address is machine-specific.
No model service is needed for the material-flow work.

Git contains source, configurations, reports, small reference assets and selected
evidence. Raw outputs, logs, credentials, runtime installations and large recordings
are excluded; originals remain in the local output tree and hash-verified RKA
archives. This repository alone is not a complete backup of the raw experiments.

No project-wide open-source license has been selected. Third-party notices,
including those of GDN, OpenPLC (MIT) and STruC++ (GPL-3.0 with the runtime-library
exception), keep their own terms.

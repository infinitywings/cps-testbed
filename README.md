# CPS Testbed

A research testbed for physically connected industrial cyber-physical systems
(CPS). The goal is an executable whole-factory benchmark for anomaly detectors and
adversarial testers. The physics must be causally closed: finite stocks, real
transfers, physical robot handling, and declared controllers on one clock.

- **Wet process.** OpenModelica models finite supplies, dual mixing/reactor lines,
  hot/cold utilities, CIP and gravity filling into packages.
- **Dry (discrete) chain.** Isaac Sim moves the same containers and lids through
  filling, capping, checkweighing, UR10 handling and the Q502 lid-retention proof,
  then out to GOOD/REJECT export.
- **Control.** Python soft-PLCs, an IEC 61131-3 program on the official OpenPLC
  runtime, and ROS2 Jazzy. Every result is checked by an independent reader against
  a preregistered plan.

**Detector training and Random/GA/Qwen comparisons stay deferred until the whole
testbed passes its gates G0–G7** ([goal](docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md)).

## Status — 9 November 2026

| Area | Latest qualified result | Report |
|---|---|---|
| Wet line, adopted plant SLM-2b | Single and dual recipe/CIP/filling runs on the native plant pass their readers | [RQ1/RQ2](docs/scenarios/WET_NATIVE_REQUALIFY_SLM2B_20261104_EN.md), [DC1](docs/scenarios/WET_NATIVE_DUALCIP_SLM2B_20261105_EN.md) |
| Wet-line protection | All low-level, high-level and thermal switches driven on purpose; cuts stop and hold | [TR1/TR2](docs/scenarios/WET_NATIVE_TRIP_SLM2B_20261105_EN.md), [plan H](docs/scenarios/WET_NATIVE_HIGH_TRIP_SLM2B_20261106_EN.md) |
| Wet-line PLC | Recipe/CIP/filling controller as IEC 61131-3 on OpenPLC v4; closed loops identical to the Python controller | [plan P](docs/scenarios/WET_PLC_PHASE_20261105_EN.md) |
| Dry chain | Native fill → cap → weigh → UR10 → Q502 → GOOD/REJECT export, fed by the native wet plant | [A/B cycle](docs/scenarios/NATIVE_AB_CYCLE_QUALIFICATION_EN.md), [F2](docs/scenarios/NATIVE_CYCLE_F2_20261103_EN.md), [F2-R](docs/scenarios/NATIVE_REJECT_PATH_F2R_20261104_EN.md) |
| In progress | Sub-phase R: the dry-chain cell supervisor to IEC, and the UR10 through ROS2/ros2_control | — |

**Not yet done:**
- the dry chain under an external PLC and ROS2;
- the wet and dry chains on one clock (G3);
- sustained dual-line production and fault recovery;
- G0–G7.

Every failed attempt is kept beside its revision. The running log is
[docs/PROGRESS.md](docs/PROGRESS.md), and the pre-9-November README is archived in
[docs/history](docs/history/README_20261029_EN.md).

![Native commissioning endpoint](docs/evidence/original-body-cycle-20261027/actual_final_frame.png)

## How it fits together

### Components and interactions

Solid arrows are qualified paths. Dashed arrows are sub-phase R or C work in
progress.

```mermaid
flowchart LR
  subgraph WSL["WSL distro CPS-OpenModelica-1.27.1"]
    PLANT["Native wet plant<br/>(compiled Modelica, SLM-2b)"]
    OWNER["Native I/O owner<br/>sim/processnet/native_io.py"]
    RUNNER["Runner<br/>run_native_recipe.py<br/>run_native_plc_recipe.py<br/>run_native_trip_driver.py"]
    PYCTL["Python soft-PLC<br/>recipe_plc · fill_sequencer<br/>trip_driver"]
    OPENPLC["OpenPLC v4 runtime<br/>WetLineControl.st"]
    PLANT <-->|"OPC UA + input bridge<br/>0.1 s ticks, epoch receipts"| OWNER
    OWNER <--> RUNNER
    RUNNER -->|"in-process scan"| PYCTL
    RUNNER <-->|"Modbus/TCP :15203<br/>one image per tick"| OPENPLC
  end
  subgraph WIN["Windows: Isaac Sim 6.2 + ROS2 Jazzy (Pixi)"]
    ISAAC["Native dry chain<br/>native_robot_cycle.py<br/>PhysX 1/120 s"]
    DRYCTL["Python cell controllers<br/>belts · filler · capper<br/>handling · Q502 · outbound"]
    CM["In-process ros2_control<br/>JointTrajectoryController"]
    MOTION["External motion client<br/>robot_motion_client.py"]
    ISAAC -->|"in-process scan 0.05-0.1 s"| DRYCTL
    DRYCTL -->|"joint targets (current)"| ISAAC
    DRYCTL -.->|"motion request (R)"| MOTION
    MOTION -.->|"FollowJointTrajectory<br/>Zenoh :7472, domain 72"| CM
    CM -.->|"post-step update"| ISAAC
  end
  PLANT -.->|"filler permits on one clock (C)"| ISAAC
  RUNNER -->|"line_res.csv · transactions · PLC trace"| EVID[("outputs/")]
  ISAAC -->|"trace · witnesses · recordings"| EVID
  EVID --> READERS["Independent readers<br/>setup/audit_*.py"]
  READERS --> REPORTS["Reports · PROGRESS · RKA"]
```

### Material chain

```mermaid
flowchart LR
  subgraph WET["Wet process (OpenModelica), two lines on shared supplies"]
    W["Water supply"] --> MIX["Mix tanks 1+2<br/>recirculation"]
    S["Stock supply"] --> MIX
    MIX --> R["Jacketed reactor<br/>hot/cold utilities"]
    R --> B["Buffer"] --> RC["Receiver"] --> H["Dosing heads A/B"]
    R -->|"CIP rinse"| WASTE["Waste tank"]
  end
  subgraph DRY["Dry chain (Isaac Sim), same physical bodies throughout"]
    C["Empty containers"] --> IN["EXT / IN"] --> FILL["FILL"] --> CAP["CAP"]
    L["Lid feed"] --> CAP
    CAP --> WEIGH["WEIGH"] --> ACC["ACC 1/2"] --> PICK["PICK"]
    PICK --> UR10["UR10 handling"] --> Q502["Q502 lid-retention proof"]
    Q502 --> GOOD["GOOD export"]
    Q502 --> REJ["REJECT export"]
  end
  H -->|"packages: native line today;<br/>FILL coupling via bridge"| FILL
```

### Experiment workflow

```mermaid
flowchart LR
  PRE["Preregister<br/>plan, criteria, source hashes<br/>(report + RKA)"] --> BUILD["Plant build<br/>build_native_io_bounded.py"]
  BUILD --> RUN["Closed-loop run<br/>fresh outputs/ directory"]
  RUN --> REP["Replay reference<br/>of consumed commands"]
  RUN --> READ["Independent reader<br/>readback.json"]
  REP --> READ
  READ -->|pass| REC["Report · PROGRESS · RKA<br/>commit + push"]
  READ -->|fail| REV["Keep the failure<br/>declare a revision"]
  REV --> PRE
```

## Repository layout

| Path | Contents |
|---|---|
| `models/materialflow/` | Modelica sources of the wet plant (supplies, lines, utilities, CIP, filling; SLM-2b is `CPSWetThermalSLM*.mo`) |
| `sim/materialflow/` | Wet-line channels and controllers (`recipe_plc.py`, `fill_sequencer.py`, `wet_plc.py`, `trip_driver.py`) and the native dry chain (`native_*.py`) |
| `sim/processnet/` | Native OpenModelica owner, clock and typed input bridge (`native_io.py`, `native_input_bridge.c`) |
| `plc/` | IEC 61131-3 programs and their OpenPLC Modbus/TCP adapters (`wet_line/`, `native_factory/`) |
| `sim/robotcell/`, `sim/native_factory/` | Earlier ROS2/ros2_control and PLC robot-cell prototypes |
| `setup/` | Builders, runners, readers (`audit_*.py`) and runtime installers |
| `configs/` | Frozen plans, design parameters and runtime pins (`modelica/`, `robot/runtime/`, `design/`) |
| `docs/scenarios/` | One report per preregistered plan: design, plan, results, failures and scope |
| `docs/evidence/` | Small portable copies of readbacks, plans and launch scripts |
| `tests/` | Unit and contract tests |
| `outputs/` | **Not in Git.** Every run, build and raw trace |
| `external/` | **Not in Git.** Pinned OpenPLC runtime and STruC++ checkouts |

Older backends (`sim/twotank`, `sim/plantwide`, `sim/batchline`, `sim/runner`,
PLC-Lab/Blender models) keep their own narrower evidence. Their results are not
interchangeable with the current chain.

## Deployment

The project runs on **Windows 11 with WSL2 and an NVIDIA GPU**. It has been used on an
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
git checkout codex/native-factory-loop
uv sync
```

```powershell
uv run python -m unittest discover -s tests -p "test_materialflow_*.py"
```

`codex/native-factory-loop` is the active branch; `main` is older.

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

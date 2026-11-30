# Installation

This page is the full setup; the README has the short version. Two host types are
supported, and all results so far ran on **Windows 11 with WSL2**.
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

## 0. Base tools

Install Git, [uv](https://docs.astral.sh/uv/), Node.js ≥ 22 (24.22.1 is used here) and
WSL2. Enable Windows long paths. Then clone:

```powershell
git clone https://github.com/infinitywings/plantarena.git
cd plantarena
uv sync
```

```powershell
uv run python -m unittest discover -s tests -p "test_materialflow_*.py"
```

`codex/native-factory-loop` is the working branch; `main` is kept at the same commit.

## 1. OpenModelica WSL distro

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

## 2. Isaac Sim and ROS2 Jazzy

In PowerShell, from the repository root:

```powershell
.\setup\robot_runtime.ps1 -Dest C:\cps-envs\robot-platform -InstallSim
```

This installs Pixi 0.82, ROS2 Jazzy from RoboStack, PyTorch cu128 and Isaac Sim 6.2
into `C:\cps-envs\robot-platform`, then checks the ROS2 imports and writes a runtime
inventory. The environment uses `ROS_DOMAIN_ID=72` and `rmw_zenoh_cpp`. Runners start
their own Zenoh router on `127.0.0.1:7472`, and **only one Isaac/ROS instance may run
at a time**.

## 3. OpenPLC and STruC++ (PLC work only)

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

## Linux host (Ubuntu 22.04 · NVIDIA GPU)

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
  [`configs/robot/runtime-linux/pixi.lock`](../configs/robot/runtime-linux/pixi.lock)
  (same package versions as the Windows lock) and the same Isaac Sim pip overlay.
- **`check`** prints the GPU, the compiler, the runtimes and the unit-test result.

Status: `check` passes inside the WSL distro. The full installation has not yet run
on a native Linux GPU host; that is step L1 of the
[plan](PLAN_NEXT_STEPS_20261109_EN.md#6-phase-l--reproducing-on-another-machine-linux-with-an-nvidia-gpu).
On Linux, run the WSL commands on this page directly from the repository root,
without the `wsl -d … --` prefix.

## Local configuration and evidence

Copy [`.env.example`](../.env.example) to `.env.local` and provide your own local model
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

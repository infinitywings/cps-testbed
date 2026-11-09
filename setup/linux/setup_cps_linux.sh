#!/usr/bin/env bash
# Reproduce the CPS runtimes on a native Linux host with an NVIDIA GPU (Ubuntu 22.04 "jammy", x86_64).
#
#   sudo setup/linux/setup_cps_linux.sh modelica   # OpenModelica 1.27.1, solver Python, OPC UA client, MSL, Buildings
#        setup/linux/setup_cps_linux.sh bridge <out> # hash-bound OPC UA input bridge (needs the Modelica step)
#        setup/linux/setup_cps_linux.sh plc <out>    # pinned OpenPLC runtime + STruC++, wet-line PLC build
#        setup/linux/setup_cps_linux.sh robot [dest] # Pixi ROS2 Jazzy (linux-64 lock) + Isaac Sim 6.2 pip overlay
#        setup/linux/setup_cps_linux.sh check        # versions and imports of every runtime
#
# Run from the repository root. The Windows/WSL deployment qualified every result so far; on Linux the same pins are used
# with one declared difference: OMC 1.27.1 comes from the official OpenModelica apt repository for jammy instead of the
# digest-pinned openmodelica:v1.27.1-minimal image imported as a WSL distro. Each step checks the pins it installs and
# refuses to overwrite an existing runtime. Status: written 9 November 2026, not yet executed on a native Linux GPU host;
# the first such run is plan step L1 in docs/PLAN_NEXT_STEPS_20261109_EN.md.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
RUNTIME=/opt/cps-modelica
PY_VERSION=3.13.13
OPENPLC_PIN=8d69d935a7915bef9b67bbea46cf87c68d112246
STRUCPP_PIN=fcccfbdf53704fad1f5e71dd2a05d440b9028b47
MSL_COMMIT=8df0769a9cee6ad04ddfff95faee64cd70f662ec

need_root(){ [ "$(id -u)" = 0 ] || { echo "Run '$1' as root (sudo)" >&2; exit 2; }; }

modelica(){
  need_root modelica
  . /etc/os-release; [ "$VERSION_CODENAME" = jammy ] || { echo 'OMC 1.27.1 is pinned for Ubuntu 22.04 jammy' >&2; exit 2; }
  [ ! -e "$RUNTIME" ] || { echo "$RUNTIME exists; preserve it or remove it deliberately" >&2; exit 2; }
  # Compiler: the same apt setup as setup/modelica_runtime_wsl.sh (version-checked, no distribution upgrade).
  bash "$ROOT/setup/modelica_runtime_wsl.sh"
  apt-get install -y --no-install-recommends build-essential cmake pkg-config curl git unzip ca-certificates
  # Solver Python 3.13.13 (uv-managed, so its headers serve the PLC build too) with the hash-locked requirements.
  mkdir -p "$RUNTIME/tools"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$RUNTIME/tools" UV_NO_MODIFY_PATH=1 sh
  export UV_PYTHON_INSTALL_DIR="$RUNTIME/python" UV_CACHE_DIR="$RUNTIME/cache"
  "$RUNTIME/tools/uv" venv --python "$PY_VERSION" "$RUNTIME/venv"
  "$RUNTIME/tools/uv" pip install --python "$RUNTIME/venv/bin/python" --require-hashes -r "$ROOT/configs/modelica/requirements.lock"
  # Separate OPC UA client for the native owner (never mixed into the solver venv).
  "$RUNTIME/tools/uv" venv --python "$PY_VERSION" "$RUNTIME/opcua-client-2.1.0"
  "$RUNTIME/tools/uv" pip install --python "$RUNTIME/opcua-client-2.1.0/bin/python" -r "$ROOT/configs/modelica/native_opcua_client.lock"
  # Maintained MSL used by the qualified runtime (configs/modelica/runtime.json), checked against its recorded hash.
  stage=$(mktemp -d)
  curl -fL "https://github.com/OpenModelica/OpenModelica-ModelicaStandardLibrary/archive/$MSL_COMMIT.zip" -o "$stage/msl.zip"
  expected=$("$RUNTIME/venv/bin/python" -c "import json;print(json.load(open('$ROOT/configs/modelica/runtime.json'))['maintained_msl_archive_sha256'])")
  actual=$(sha256sum "$stage/msl.zip" | cut -d' ' -f1)
  [ "$actual" = "$expected" ] || echo "WARNING: MSL archive hash $actual differs from the recorded $expected (GitHub archives are not byte-stable); the package sources are still from commit $MSL_COMMIT" >&2
  "$RUNTIME/venv/bin/python" "$ROOT/setup/install_modelica_library.py" "$stage/msl.zip" "$RUNTIME/libraries_om"
  # Buildings 14.0.0 from its release archive (size and SHA-256 checked by the script).
  (cd "$ROOT" && "$RUNTIME/venv/bin/python" setup/prepare_buildings_library.py --install-local)
  echo "Modelica runtime ready under $RUNTIME"
}

bridge(){
  out=${1:?output directory under outputs/}
  (cd "$ROOT" && PYTHONPATH="$ROOT" "$RUNTIME/venv/bin/python" setup/build_native_input_bridge.py --output "$out")
}

plc(){
  out=${1:?output directory under outputs/, e.g. outputs/my_plc_build_v1}
  command -v node >/dev/null || { echo 'Node.js >= 22 required' >&2; exit 2; }
  [ -d "$ROOT/external/openplc-runtime" ] || git clone https://github.com/Autonomy-Logic/openplc-runtime.git "$ROOT/external/openplc-runtime"
  git -C "$ROOT/external/openplc-runtime" checkout --detach "$OPENPLC_PIN"
  [ -d "$ROOT/external/strucpp" ] || git clone https://github.com/Autonomy-Logic/STruCpp.git "$ROOT/external/strucpp"
  git -C "$ROOT/external/strucpp" checkout --detach "$STRUCPP_PIN"
  (cd "$ROOT/external/strucpp" && npm ci && npm run build:tsc-only)
  (cd "$ROOT" && node setup/compile_wet_plc.mjs "$out/generated")
  (cd "$ROOT" && PYTHONPATH="$ROOT" "$RUNTIME/venv/bin/python" setup/build_wet_plc.py --output "$out")
}

robot(){
  dest=${1:-$HOME/cps-envs/robot-platform}
  [ ! -e "$dest/pixi.toml" ] || cmp -s "$dest/pixi.toml" "$ROOT/configs/robot/runtime-linux/pixi.toml" || { echo "$dest has a different manifest; choose a new directory" >&2; exit 2; }
  mkdir -p "$dest/tools"
  [ -x "$dest/tools/pixi" ] || { curl -fL https://github.com/prefix-dev/pixi/releases/download/v0.82.0/pixi-x86_64-unknown-linux-musl.tar.gz | tar -xz -C "$dest/tools"; }
  cp -n "$ROOT/configs/robot/runtime-linux/pixi.toml" "$ROOT/configs/robot/runtime-linux/pixi.lock" "$dest/"
  "$dest/tools/pixi" install --locked --manifest-path "$dest/pixi.toml"
  "$dest/tools/pixi" run --manifest-path "$dest/pixi.toml" python -c "import rclpy; from control_msgs.action import FollowJointTrajectory; print('ROS2_JAZZY_IMPORT_OK')"
  py="$dest/.pixi/envs/default/bin/python"
  command -v uv >/dev/null || { echo 'uv required for the pip overlay (https://docs.astral.sh/uv/)' >&2; exit 2; }
  uv pip install --python "$py" 'torch==2.11.0+cu128' 'torchvision==0.26.0+cu128' 'torchaudio==2.11.0+cu128' --index-url https://download.pytorch.org/whl/cu128
  uv pip install --python "$py" -r "$ROOT/configs/robot/runtime/pip-overlay.txt" --extra-index-url https://pypi.nvidia.com \
    --extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match --prerelease allow
  uv pip check --python "$py"
  "$dest/tools/pixi" run --manifest-path "$dest/pixi.toml" python "$ROOT/setup/robot_runtime_inventory.py" --output "$dest/runtime_inventory.json"
  echo "Robot runtime ready under $dest (OMNI_KIT_ACCEPT_EULA=YES is needed to start Isaac Sim)"
}

check(){
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv || echo 'nvidia-smi not found'
  omc --version || true
  [ -x "$RUNTIME/venv/bin/python" ] && "$RUNTIME/venv/bin/python" -c "import fmpy,numpy,scipy;print('solver venv OK',fmpy.__version__)" || echo 'solver venv missing'
  [ -x "$RUNTIME/opcua-client-2.1.0/bin/python" ] && "$RUNTIME/opcua-client-2.1.0/bin/python" -c "import asyncua;print('OPC UA client OK')" || echo 'OPC UA client missing'
  (cd "$ROOT" && "$RUNTIME/venv/bin/python" -m unittest discover -s tests -p "test_materialflow_*.py" 2>&1 | tail -2) || true
}

case "${1:-}" in
  modelica|bridge|plc|robot|check) cmd=$1; shift; "$cmd" "$@";;
  *) sed -n '2,16p' "$0"; exit 2;;
esac

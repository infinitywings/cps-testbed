#!/usr/bin/env bash
# The isolated CPS-OpenModelica-1.27.1 image, not the user's ordinary WSL distro.
set -euo pipefail
workspace=$1
runtime=/opt/cps-modelica
test ! -e "$runtime"
mkdir -p "$runtime/tools"
tar -xzf "$workspace/outputs/modelica_stage/uv-linux.tar.gz" -C "$runtime/tools" --strip-components=1
export UV_PYTHON_INSTALL_DIR="$runtime/python"
export UV_CACHE_DIR="$runtime/cache"
export SSL_CERT_FILE="$workspace/outputs/modelica_stage/mozilla-ca.pem"
"$runtime/tools/uv" venv --python 3.13 "$runtime/venv"
"$runtime/tools/uv" pip compile "$workspace/configs/modelica/requirements.in" --python "$runtime/venv/bin/python" --generate-hashes -o "$workspace/configs/modelica/requirements.lock"
"$runtime/tools/uv" pip install --python "$runtime/venv/bin/python" --require-hashes -r "$workspace/configs/modelica/requirements.lock"
"$runtime/venv/bin/python" --version
"$runtime/tools/uv" pip freeze --python "$runtime/venv/bin/python" > "$workspace/outputs/modelica_stage/python_packages.txt"

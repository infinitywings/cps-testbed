"""Build pinned official OpenPLC + the dry-line IEC program (sub-phase R4); execute inside CPS WSL.

Same pinned runtime/compiler and link steps as setup/build_native_plc.py, for plc/robot_cell.

The application library and I/O adapter are written to a separate run directory.
The official runtime source is never patched. Fetches are separate, explicit.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PIN = "8d69d935a7915bef9b67bbea46cf87c68d112246"
PYTHON = Path("/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu")

def run(*args, env=None):
    subprocess.run([str(x) for x in args], check=True, cwd=ROOT, env=env)

def build(out: Path):
    upstream = ROOT / "external/openplc-runtime"
    actual = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    if actual != PIN:
        raise RuntimeError(f"OpenPLC revision mismatch: {actual}")
    # Windows checks this checkout out with CRLF; compare through the same
    # normalization in WSL, without changing either Git configuration.
    if subprocess.check_output(["git", "-c", "core.autocrlf=true", "-C", str(upstream), "diff", "--name-only"], text=True).strip():
        raise RuntimeError("Official runtime has local source modifications")
    compiler_root = ROOT / "external/strucpp"
    env = os.environ | {"PKG_CONFIG_PATH": str(PYTHON / "lib/pkgconfig"), "LIBRARY_PATH": str(PYTHON / "lib")}
    if not (upstream / "build/plc_main").exists():
        run("cmake", "-S", upstream, "-B", upstream / "build", "-DCMAKE_EXE_LINKER_FLAGS=", env=env)
        run("cmake", "--build", upstream / "build", "-j", "4", env=env)
    out.mkdir(parents=True, exist_ok=True)
    gen, binaries = out / "generated", out / "build"
    gen.mkdir(exist_ok=True); binaries.mkdir(exist_ok=True)
    source = ROOT / "plc/dry_line/DryLineControl.st"
    compilation = json.loads((gen / "compile_receipt.json").read_text())
    if compilation['source_sha256'] != hashlib.sha256(source.read_bytes()).hexdigest():
        raise RuntimeError('Generated ST code is stale; run setup/compile_dry_plc.mjs first')
    run("g++", "-shared", "-Wl,--no-undefined", "-fPIC", "-std=c++17", "-O1", "-DSTRUCPP_THREADED", "-fno-gnu-unique",
        "-I", gen, "-I", compiler_root / "src/runtime/include",
        *sorted(gen.glob("*.cpp")), upstream / "core/strucpp_runtime/runtime_v4_entry.cpp",
        "-lpthread", "-lrt", "-o", binaries / "libplc_dry.so")
    run("gcc", "-shared", "-fPIC", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread",
        "-I", upstream / "core/src/drivers", ROOT / "plc/dry_line/modbus_io.c",
        "-o", binaries / "cps_modbus.so")
    (out / "plugins.conf").write_text("cps_modbus,./build/cps_modbus.so,1,1,./io.conf,\n")
    files = [source, ROOT / "plc/dry_line/modbus_io.c", upstream / "build/plc_main",
             binaries / "libplc_dry.so", binaries / "cps_modbus.so", gen / 'compile_receipt.json', ROOT / 'plc/dry_line/plan_constants.json',
             ROOT / 'plc/robot_cell/RobotCellControl.st.in', ROOT / 'plc/dry_line/Stations.st.in', ROOT / 'plc/dry_line/Transport.st.in',
             ROOT / 'plc/dry_line/Outbound.st.in', ROOT / 'plc/dry_line/DryLineProgram.st.in', ROOT / 'setup/gen_dry_plc.py',
             ROOT / 'setup/gen_cell_plc.py', ROOT / 'sim/materialflow/cell_plc.py', ROOT / 'sim/materialflow/dry_io.py',
             ROOT / 'sim/materialflow/planned_stop.py']  # S1 W5: imported by the generators
    receipt = {"runtime_revision": PIN, "compiler_version": "0.7.0", "compiler_revision": compilation['compiler_revision'], "files": [
        {"path": str(p.relative_to(ROOT)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size}
        for p in files]}
    (out / "build_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps({"built": str(out), "runtime": str(upstream / "build/plc_main")}))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output.resolve())

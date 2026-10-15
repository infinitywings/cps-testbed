"""Configure Blender user preferences for the CPS toolchain (run by bootstrap.ps1).

Usage (NOT with --factory-startup - this edits and saves the user preferences):
    blender -b --python-exit-code 1 -P setup/blender_setup.py -- [--dry-run]

Enables the MHJ "PLC-Lab 3D Studio Tools" and "MCP for Blender" add-ons (their .py
files must already be in the user add-ons folder) and sets Cycles to render on the
NVIDIA GPU (OptiX, falling back to CUDA). --dry-run reports without saving.
"""
import sys

import addon_utils
import bpy

ADDONS = ["plc_lab_3d_studio_blender_plugin_v3_17", "blender_mcp"]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    dry = "--dry-run" in argv
    failed = False

    for mod in ADDONS:
        loaded, enabled = addon_utils.check(mod)
        if enabled:
            print(f"ADDON {mod}: already enabled")
            continue
        if dry:
            print(f"ADDON {mod}: would enable")
            continue
        try:
            bpy.ops.preferences.addon_enable(module=mod)
            print(f"ADDON {mod}: enabled")
        except Exception as e:  # missing file or import error
            print(f"ADDON {mod}: FAILED ({e})")
            failed = True

    prefs = bpy.context.preferences.addons["cycles"].preferences
    chosen = None
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == backend]
        if gpus:
            for d in prefs.devices:
                d.use = d in gpus
            chosen = f"{backend}: {', '.join(d.name for d in gpus)}"
            break
    print(f"CYCLES GPU: {chosen or 'none found - Cycles will use the CPU'}")
    failed |= chosen is None

    if dry:
        print("DRY RUN: preferences not saved")
    else:
        bpy.ops.wm.save_userpref()
        print("PREFERENCES SAVED")
    if failed:
        sys.exit(1)


main()

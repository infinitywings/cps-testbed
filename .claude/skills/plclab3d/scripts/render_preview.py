"""Render a quick preview PNG of a .blend on the NVIDIA GPU (Cycles + OptiX), headless.

Usage:
    blender -b model.blend -P render_preview.py -- out.png [--cpu] [--samples 32] [--res 1280x720]

Adds a temporary sun + camera framed on the whole scene (from the front-left,
above), so Claude can look at a model without opening the Blender UI. Nothing
is saved back to the .blend. Device choice is done here because headless runs
with --factory-startup ignore the saved user preferences.
"""
import math
import os
import sys
import time

import bpy
from mathutils import Vector


def use_gpu():
    prefs = bpy.context.preferences.addons["cycles"].preferences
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
            return f"{backend}: {', '.join(d.name for d in gpus)}"
    return None


def scene_bounds(scene):
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in scene.objects:
        if o.type == 'MESH' and o.visible_get():
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                lo, hi = Vector(map(min, lo, w)), Vector(map(max, hi, w))
    return lo, hi


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    # Blender resolves relative render paths against the drive root, not the cwd.
    out = os.path.abspath(next((a for a in argv if a.lower().endswith(".png")), "preview.png"))
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 32
    res = argv[argv.index("--res") + 1] if "--res" in argv else "1280x720"

    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    device = None if "--cpu" in argv else use_gpu()
    scene.cycles.device = 'GPU' if device else 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = map(int, res.split("x"))
    scene.render.filepath = out

    lo, hi = scene_bounds(scene)
    center, size = (lo + hi) / 2, max(hi - lo)
    sun = bpy.data.objects.new("_preview_sun", bpy.data.lights.new("_preview_sun", 'SUN'))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(30))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("_preview_cam", bpy.data.cameras.new("_preview_cam"))
    scene.collection.objects.link(cam)
    cam.location = center + Vector((-0.9, -1.3, 0.9)) * size
    cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam
    if scene.world is None:
        scene.world = bpy.data.worlds.new("_preview_world")
    scene.world.color = (0.05, 0.05, 0.06)

    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"RENDERED {out} on {device or 'CPU'} in {time.time() - t0:.1f}s ({samples} samples, {res})")


main()

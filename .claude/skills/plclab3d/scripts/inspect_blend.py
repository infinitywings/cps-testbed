"""List PLC-Lab skill-tagged objects in a .blend (or .fbx) and lint them.

Usage:
    blender -b model.blend -P inspect_blend.py
    blender -b --factory-startup -P inspect_blend.py -- model.fbx   (imports the FBX first)

Checks MHJ's CAD rules: scale 1.0, nothing below the zero plane,
extent <= 20 m, <= 2000 objects, unapplied object scale, unknown tags.
"""
import re
import sys

import bpy
from mathutils import Vector

KNOWN = {t.lower() for t in """
LightBarrier LimitSwitch SwitchOrButton UltrasonicSensor WeightSensor Potentiometer
Conveyor Drive-2-Point Drive-2-Point-Rotation Drive-2-Point-Physic DriveLink DriveUniversal
EndlessRotation ExactPosition Joint Lamp LinkUnlinkPlayer LiquidContainer Magnet
RobotKinematics RobotKinematicsV2 RotateOnMovement ServoDrive ServoDrive-Rotation SlidingPot
Deform KeepInitRotation ScaleSize SimpleCar Car 3D-Label Collider Creator Destroyer Hide
MoveableLight ObjectHelper PlayAudio Player SceneLight Tools SprayHead ColorSwitcher Pusher
Pushable WHITE GREEN RED GRAY BLUE YELLOW NC emergency main rotate switch X Y Z -X -Y -Z
x- y- z- xn yn zn mesh inductive capacitive optical COL tcp kjoint kjoints Particle
sm-hide sm-fav do_not_render_in_studio
""".split()}
TAG = re.compile(r"\{([^{}]+)\}")


def path(o):
    parts = []
    while o:
        parts.append(o.name)
        o = o.parent
    return " / ".join(reversed(parts))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if argv and argv[0].lower().endswith(".fbx"):
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        bpy.ops.import_scene.fbx(filepath=argv[0])

    scene = bpy.context.scene
    objs = list(scene.objects)
    warnings = []
    if abs(scene.unit_settings.scale_length - 1.0) > 1e-6:
        warnings.append(f"scene unit scale is {scene.unit_settings.scale_length}, MHJ requires 1.0")
    if len(objs) > 2000:
        warnings.append(f"{len(objs)} objects, MHJ limit is 2000")

    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type == 'MESH':
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                lo = Vector(map(min, lo, w))
                hi = Vector(map(max, hi, w))
        if any(abs(s - 1.0) > 1e-4 for s in o.scale):
            warnings.append(f"unapplied scale {tuple(round(s, 3) for s in o.scale)} on '{o.name}' "
                            "(export_fbx.py applies it, but origins/strokes are easier to reason about at 1.0)")
        for t in TAG.findall(o.name):
            if t.lower() not in KNOWN and not t.startswith(("LED_", "RobotPos")):
                warnings.append(f"unknown tag {{{t}}} on '{o.name}'")
    if objs and lo.z < -1e-4:
        warnings.append(f"geometry below zero plane (min z = {lo.z:.3f} m)")
    if objs and max(hi - lo) > 20:
        warnings.append(f"extent {tuple(round(v, 2) for v in hi - lo)} m exceeds 20 m")

    tagged = sorted((o for o in objs if TAG.search(o.name)), key=path)
    print(f"OBJECTS {len(objs)}  TAGGED {len(tagged)}  BOUNDS min {tuple(round(v, 3) for v in lo)} "
          f"max {tuple(round(v, 3) for v in hi)}")
    for o in tagged:
        loc = tuple(round(v, 3) for v in o.matrix_world.translation)
        dim = tuple(round(v, 3) for v in o.dimensions)
        print(f"  [{o.type:5s}] {path(o)}  loc={loc} dim={dim}")
    for w in warnings:
        print("WARN", w)


main()

"""Build a minimal PLC-Lab 3D Studio station: creator -> conveyor -> light barrier -> destroyer.

Usage (from the CPS folder):
    blender -b --factory-startup --python-exit-code 1 -P models/conveyor_demo/build.py

Writes conveyor_demo.blend and station0.symbols.csv next to this script.
Export the FBX afterwards with .claude/skills/plclab3d/scripts/export_fbx.py.

I/O (station0.symbols.csv):
    I0.0 S1  start button          Q0.0 M1   conveyor forward
    I0.1 S2  stop button (NC)      Q0.1 P1   lamp "running"
    I0.2 B1  light barrier (NC)    Q0.2 K1   creator: create next part
"""
import os

import bpy
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "conveyor_demo"

SYMBOLS = """I0.0;S1;BOOL;Start button
I0.1;S2;BOOL;Stop button (NC)
I0.2;B1;BOOL;Light barrier at belt end (NC, 1 = beam free)
Q0.0;M1;BOOL;Conveyor forward
Q0.1;P1;BOOL;Lamp conveyor running
Q0.2;K1;BOOL;Creator create next part
"""


def material(name, rgba):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
    return mat


def box(name, size, location, mat=None, parent=None):
    """Axis-aligned box with origin at its centre and scale applied (1, 1, 1)."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = name + "_mesh"
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if mat:
        obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
    return obj


def cylinder(name, radius, depth, location, mat=None, parent=None):
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth, location=location, vertices=24)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = name + "_mesh"
    if mat:
        obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
    return obj


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0

    gray = material("Floor", (0.35, 0.35, 0.37, 1))
    belt = material("Universal-Belt", (0.05, 0.05, 0.05, 1))
    alu = material("Alu", (0.7, 0.72, 0.75, 1))
    orange = material("Part", (1.0, 0.35, 0.0, 1))
    green = material("Green", (0.0, 0.6, 0.1, 1))
    red = material("Red", (0.8, 0.02, 0.02, 1))
    yellow = material("Sensor", (1.0, 0.8, 0.0, 1))

    # Static frame. Everything sits on or above the zero plane (MHJ CAD rule).
    box("Floor{Collider}", (1.8, 0.9, 0.02), (0.0, 0.0, 0.01), gray)
    for x in (-0.45, 0.45):
        box(f"Leg{{Collider}} {x:+.2f}", (0.04, 0.16, 0.08), (x, 0.0, 0.06), alu)
    for y in (-0.115, 0.115):
        box("Rail{Collider}", (1.2, 0.01, 0.05), (0.0, y, 0.165), alu)

    # Belt: top surface at z = 0.14, transport towards Blender +X. PLC-Lab's local
    # X is mirrored against Blender's, so Blender +X needs {-X}. The material name
    # "Universal-Belt" makes PLC-Lab draw its moving belt texture.
    box("Belt {Conveyor}{-X}{Collider} M1", (1.2, 0.22, 0.04), (0.0, 0.0, 0.12), belt)

    # Creator: copies of the template appear at the Creator's ORIGIN, so the origin sits
    # 3 cm above the belt start, between the rails; the visible plate is drawn higher
    # up (no collider). The template child stays in the scene as a static collider in
    # RUN - anything spawning onto it piles up - so it is parked beside the station.
    creator = box("Creator{Creator} K1", (0.08, 0.08, 0.02), (-0.5, 0.0, 0.20), alu)
    creator.data.transform(Matrix.Translation((0.0, 0.0, 0.11)))   # plate at z = 0.31
    box("Part{Player}{Collider}", (0.06, 0.06, 0.06), (-0.75, -0.32, 0.05), orange, parent=creator)

    # Light barrier across the belt near its end. PLC-Lab: the origin is the light
    # exit, the beam runs along the axis tag for the object's length. Keep the whole
    # beam between the rails (|y| < 0.11) - any collider in the beam interrupts it.
    bx, bz, half = 0.42, 0.17, 0.10
    box("Emitter B1", (0.02, 0.02, 0.05), (bx, -0.13, bz), yellow)
    box("Reflector B1", (0.02, 0.01, 0.05), (bx, 0.13, bz), yellow)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, -half, bz))
    beam = bpy.context.active_object
    beam.name = "Sensor B1 {LightBarrier}{Y}"
    beam.data.transform(Matrix.Translation((0.0, 0.5, 0.0)))     # origin at the -Y end
    beam.scale = (0.001, 2 * half, 0.001)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    beam.data.materials.append(red)

    # Parts drop off the belt end into the destroyer.
    box("Bin{Destroyer}", (0.2, 0.3, 0.1), (0.72, 0.0, 0.07), alu)

    # Operator panel in front of the belt.
    panel = box("Panel{Collider}", (0.3, 0.1, 0.1), (0.0, -0.32, 0.07), alu)
    cylinder("{SwitchOrButton} S1", 0.018, 0.02, (-0.08, -0.32, 0.13), green, parent=panel)
    cylinder("{SwitchOrButton}{NC} S2", 0.018, 0.02, (0.0, -0.32, 0.13), red, parent=panel)
    cylinder("{Lamp}{GREEN} P1", 0.015, 0.012, (0.08, -0.32, 0.126), green, parent=panel)

    blend = os.path.join(HERE, NAME + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    with open(os.path.join(HERE, "station0.symbols.csv"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(SYMBOLS)
    print("SAVED", blend)


main()

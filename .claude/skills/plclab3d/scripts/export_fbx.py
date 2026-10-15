"""Export a .blend to FBX for PLC-Lab 3D Studio, headless.

Usage:
    blender -b model.blend --python-exit-code 1 -P export_fbx.py -- out.fbx

Uses MHJ's own "Apply Scale & Export as FBX" operator when the
PLC-Lab 3D Studio add-on is installed, otherwise replicates it:
make every object single-user, apply scale, export the whole scene
with apply_scale_options='FBX_SCALE_UNITS'. The .blend is not saved,
so the scale application only affects the exported file.
"""
import sys

import bpy

ADDON = "plc_lab_3d_studio_blender_plugin_v3_17"
EXPORT_TYPES = {'ARMATURE', 'CAMERA', 'EMPTY', 'LIGHT', 'MESH', 'OTHER'}


def fallback_export(path):
    for obj in bpy.context.view_layer.objects:
        if obj.mode != 'OBJECT':
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.context.scene.objects:
        if obj.type in EXPORT_TYPES | {'CURVE', 'SURFACE', 'META', 'FONT', 'LATTICE'}:
            obj.select_set(True)
    if bpy.context.selected_objects:
        bpy.ops.object.make_single_user(type='SELECTED_OBJECTS', object=True, obdata=True,
                                        material=False, animation=False)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.export_scene.fbx(filepath=path, apply_scale_options='FBX_SCALE_UNITS',
                             use_selection=False, object_types=EXPORT_TYPES,
                             use_mesh_modifiers=True, bake_anim=False)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        raise SystemExit("usage: blender -b model.blend -P export_fbx.py -- out.fbx")
    path = argv[0] if argv[0].lower().endswith(".fbx") else argv[0] + ".fbx"

    try:
        bpy.ops.preferences.addon_enable(module=ADDON)
    except Exception:
        pass
    if hasattr(bpy.ops.plclab, "apply_scale_and_export_fbx"):
        bpy.ops.plclab.apply_scale_and_export_fbx('EXEC_DEFAULT', filepath=path)
        print(f"EXPORTED (MHJ operator): {path}")
    else:
        fallback_export(path)
        print(f"EXPORTED (fallback): {path}")


main()

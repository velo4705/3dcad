"""Headless Blender cleanup script.

Usage:
    blender --background --factory-startup --python cleanup.py -- input.glb output.glb [target_faces]
"""

from __future__ import annotations

import sys

import bpy


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) < 2:
        raise SystemExit("expected input.glb output.glb [target_faces]")
    source, destination = args[0], args[1]
    target_faces = int(args[2]) if len(args) > 2 and args[2].isdigit() else 0

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=source)
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not meshes:
        raise SystemExit("no mesh objects found in GLB")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active

    # Voxel remesh closes small holes and produces a clean manifold surface,
    # but it discards UVs - so skip it for textured meshes (the source photo is
    # the texture and must survive). The voxel size follows the object's size
    # so millimetre meshes are not remeshed at absurd resolution.
    if len(obj.data.uv_layers) == 0:
        longest = max(float(value) for value in obj.dimensions)
        obj.data.remesh_voxel_size = max(1e-6, longest / 96.0)
        bpy.ops.object.voxel_remesh()

    for modifier_name, modifier_type in (("Smooth", "SMOOTH"), ("Decimate", "DECIMATE")):
        modifier = obj.modifiers.new(name=modifier_name, type=modifier_type)
        if modifier_type == "SMOOTH":
            modifier.factor = 0.6
            modifier.iterations = 3
        elif target_faces > 0:
            modifier.ratio = min(1.0, target_faces / max(1, len(obj.data.polygons)))

    bpy.ops.object.modifier_apply(modifier="Smooth")
    if target_faces > 0:
        bpy.ops.object.modifier_apply(modifier="Decimate")

    bpy.ops.export_scene.gltf(filepath=destination, export_format="GLB")


if __name__ == "__main__":
    main()

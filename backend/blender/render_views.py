"""Headless Blender multi-view renderer for AI burn estimation.

Usage:
    blender --background --factory-startup --python render_views.py -- input.glb out_prefix

Renders front/back/left/right orthographic views with Cycles on CPU and writes
``<prefix>_front.png`` etc. Cycles is used because Workbench/EEVEE need a GL
context, which headless environments do not have.
"""

from __future__ import annotations

import sys

import bpy
from mathutils import Vector


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) < 2:
        raise SystemExit("expected input.glb output_prefix")
    source, prefix = args[0], args[1]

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

    centre = obj.matrix_world @ (
        sum((Vector(corner) for corner in obj.bound_box), Vector()) / 8
    )
    radius = max(
        (obj.matrix_world @ Vector(corner) - centre).length
        for corner in obj.bound_box
    )
    if radius <= 0:
        raise SystemExit("model has no extent to render")

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.render.resolution_x = 384
    scene.render.resolution_y = 384
    scene.render.film_transparent = False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("W")
        scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (0.85, 0.85, 0.85, 1.0)

    camera_data = bpy.data.cameras.new("Cam")
    camera = bpy.data.objects.new("Cam", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_data.type = "ORTHO"
    camera_data.clip_end = radius * 20

    views = {
        "front": Vector((0, -1, 0)),
        "back": Vector((0, 1, 0)),
        "front-left": Vector((-0.7, -0.7, 0.38)),
        "front-right": Vector((0.7, -0.7, 0.38)),
    }
    for name, direction in views.items():
        camera.location = centre + direction.normalized() * radius * 5
        camera.rotation_euler = (centre - camera.location).to_track_quat(
            "-Z", "Y"
        ).to_euler()
        # Tight per-view framing from the projected bounding box, so a flat
        # hand does not shrink to a sliver in side/oblique views.
        bpy.context.view_layer.update()
        inverse = camera.matrix_world.inverted()
        projected = [inverse @ (obj.matrix_world @ Vector(c)) for c in obj.bound_box]
        width = max(v.x for v in projected) - min(v.x for v in projected)
        height = max(v.y for v in projected) - min(v.y for v in projected)
        camera_data.ortho_scale = max(width, height) * 1.18
        scene.render.filepath = f"{prefix}_{name}.png"
        bpy.ops.render.render(write_still=True)
        print(f"rendered {name}")


if __name__ == "__main__":
    main()

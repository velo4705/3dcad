"""Regression test for the OpenCode skill's browser-free PNG renderer."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import trimesh
from PIL import Image

RENDERER = (
    Path(__file__).resolve().parents[2]
    / ".opencode/skills/cad-2d-to-3d/scripts/render_preview.py"
)


def test_skill_preview_renders_nontrivial_png(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("cad_skill_render_preview", RENDERER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    mesh_path = tmp_path / "box.glb"
    trimesh.creation.box((10, 20, 5)).export(mesh_path)
    vertices, faces = module.load_mesh(mesh_path, 60_000)
    colors = module.shaded_color(faces, vertices)
    pixels = module.rasterize(vertices, faces, 320, 240, 35.0, 25.0, colors)

    output = tmp_path / "box.png"
    Image.fromarray(pixels).save(output)
    assert output.stat().st_size > 1_000
    with Image.open(output) as image:
        assert image.size == (320, 240)
    # A shaded model must cover a meaningful area beyond background/grid.
    background = {(10, 18, 32), (24, 40, 60)}
    model_pixels = sum(
        1 for row in pixels for pixel in row if tuple(int(v) for v in pixel) not in background
    )
    assert model_pixels > 320 * 240 * 0.1

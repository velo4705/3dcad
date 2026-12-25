"""Render an imported 3D model to the clearest view a vision model can assess.

The AI burn estimator reads photographs, not meshes, so an imported model is
rendered from four sides with Blender (Cycles on CPU). The view with the
largest subject coverage is sent to the model: contact sheets were measured
to make it hallucinate burns on clean hands (repeated tiles, washed-out
untextured sides), while a single clear view separates clean from burned.
"""

from __future__ import annotations

import io
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial

from app.convert.mesh_cleanup import _find_blender

BLENDER_SCRIPT = Path(__file__).resolve().parents[2] / "blender" / "render_views.py"
VIEW_NAMES = ("front", "back", "front-left", "front-right")


def blender_available() -> bool:
    return _find_blender() is not None


def strip_emissive(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Remove the deviant-texel glow so renders show true surface colours.

    The glow is a viewer aid; feeding it to the vision model makes flat red
    patches look raised/blistered and inflates the degree impression.
    """
    material = getattr(mesh.visual, "material", None)
    if isinstance(material, PBRMaterial):
        material.emissiveTexture = None
        material.emissiveFactor = [0.0, 0.0, 0.0]
    return mesh


def _subject_coverage(image: Image.Image) -> float:
    """Fraction of pixels that differ from the corner background colour."""
    array = np.asarray(image.convert("RGB")).astype(int)
    background = array[0, 0]
    return float((np.abs(array - background).max(axis=2) > 12).mean())


def render_best_view(glb_bytes: bytes) -> tuple[bytes, dict]:
    """Render four views and return the clearest one as PNG bytes."""
    blender = _find_blender()
    if blender is None:
        raise RuntimeError(
            "Blender is not installed, so the model cannot be rendered for AI estimation"
        )
    if not BLENDER_SCRIPT.exists():
        raise RuntimeError("the Blender render script is missing")

    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = base / "input.glb"
        source.write_bytes(glb_bytes)
        prefix = base / "view"
        command = [
            blender,
            "--background",
            "--factory-startup",
            "--python",
            str(BLENDER_SCRIPT),
            "--",
            str(source),
            str(prefix),
        ]
        completed = subprocess.run(
            command, capture_output=True, text=True, timeout=300
        )
        rendered: dict[str, Image.Image] = {}
        for name in VIEW_NAMES:
            tile_path = prefix.with_name(f"view_{name}.png")
            if not tile_path.exists():
                raise RuntimeError(
                    completed.stderr[-400:] or f"Blender did not render the {name} view"
                )
            with Image.open(tile_path) as tile:
                rendered[name] = tile.convert("RGB").copy()

    selected = max(rendered, key=lambda name: _subject_coverage(rendered[name]))
    image = rendered[selected]
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    meta = {
        "renderer": "blender-cycles",
        "views": [selected],
        "selected_view": selected,
        "view_coverage": {
            name: round(_subject_coverage(rendered[name]), 4) for name in VIEW_NAMES
        },
    }
    return buffer.getvalue(), meta

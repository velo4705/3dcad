"""Import 3D hand models produced elsewhere (Meshroom, scanners, panorama rigs).

The workspace usually builds a mesh from photos. This path accepts an existing
3D file instead, validates it, re-exports a single GLB for the viewer, and -
when the model carries a texture - runs the same burn triage used for photos
over the model's own texture and UVs.
"""

from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

from app.convert.hand_texture import (
    HAND_TBSA_REFERENCE_PERCENT,
    burn_colour_stats,
    injury_area_metrics,
    injury_mask,
)

SUPPORTED_SUFFIXES = {".glb", ".gltf", ".obj", ".ply", ".stl", ".off", ".zip"}


def load_model(data: bytes, filename: str) -> trimesh.Trimesh:
    """Load one uploaded 3D file into a single mesh.

    A ``.zip`` archive is accepted so multi-file exports (for example
    Meshroom's OBJ + MTL + texture) can be uploaded as one file; trimesh
    resolves the companions inside the archive.
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        supported = ", ".join(sorted(SUPPORTED_SUFFIXES))
        raise ValueError(f"unsupported 3D format {suffix or '(none)'}; use {supported}")
    if not data:
        raise ValueError("the uploaded model is empty")
    try:
        loaded = trimesh.load(
            io.BytesIO(data),
            file_type=suffix.lstrip("."),
            force="mesh",
            process=True,
        )
    except Exception as exc:  # noqa: BLE001 - trimesh raises several types
        raise ValueError(f"could not read the 3D model: {exc}") from exc
    mesh = loaded.dump(concatenate=True) if isinstance(loaded, trimesh.Scene) else loaded
    if not isinstance(mesh, trimesh.Trimesh) or mesh.is_empty or len(mesh.faces) == 0:
        raise ValueError("the uploaded model has no faces")
    return mesh


def _texture_image(mesh: trimesh.Trimesh) -> np.ndarray | None:
    visual = mesh.visual
    if not isinstance(visual, TextureVisuals):
        return None
    material = visual.material
    image = getattr(material, "baseColorTexture", None)
    if image is None:
        image = getattr(material, "image", None)
    if image is None:
        return None
    if hasattr(image, "convert"):
        return np.asarray(image.convert("RGB"))
    array = np.asarray(image)
    return array[:, :, :3] if array.ndim == 3 else None


def triage_textured_model(mesh: trimesh.Trimesh) -> dict:
    """Run the burn triage over the model's own texture and UVs.

    Only the texels the model actually uses form the region, so the skin
    baseline is not dragged by unused atlas space. Areas are in the model's
    units squared; a TBSA line is only offered for a closed surface, where the
    whole-hand 2.5% Lund-Browder convention can apply.
    """
    texture = _texture_image(mesh)
    uv = getattr(mesh.visual, "uv", None)
    if texture is None or uv is None or len(uv) != len(mesh.vertices):
        return {"textured": False, "texture_note": "no texture atlas with vertex UVs"}

    height, width = texture.shape[:2]
    uv = np.asarray(uv, dtype=float)
    columns = np.clip((uv[:, 0] % 1.0) * (width - 1), 0, width - 1).astype(int)
    rows = np.clip((1.0 - uv[:, 1] % 1.0) * (height - 1), 0, height - 1).astype(int)
    region = np.zeros((height, width), dtype=np.uint8)
    region[rows, columns] = 1
    region = cv2.dilate(
        region, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    ).astype(bool)

    injury = injury_mask(texture, region)
    flagged_vertices = injury[rows, columns]
    reference = HAND_TBSA_REFERENCE_PERCENT * 2.0 if mesh.is_watertight else None
    metrics = injury_area_metrics(
        mesh, flagged_vertices, hand_reference_percent=reference
    )
    flagged = float(metrics.get("injury_surface_ratio", 0.0)) >= 0.02
    # Char evidence inside the flagged region, relative to this model's own
    # skin baseline: near-black neutral texels. Measured separation on the
    # synthetic samples is ~0.50 for a charred patch vs 0.00 for red/pale ones.
    hsv = cv2.cvtColor(texture, cv2.COLOR_RGB2HSV).astype(float)
    skin_texels = region & ~injury & (hsv[:, :, 2] > 30) & (hsv[:, :, 1] > 15)
    if skin_texels.any() and injury.any():
        skin_value = float(np.median(hsv[:, :, 2][skin_texels]))
        skin_saturation = float(np.median(hsv[:, :, 1][skin_texels]))
        dark_texels = injury & (hsv[:, :, 2] < 0.45 * skin_value) & (
            hsv[:, :, 1] < 0.8 * skin_saturation
        )
        dark_neutral_share = float(dark_texels.sum()) / max(int(injury.sum()), 1)
        # Pale blister evidence: lighter and less saturated than this model's
        # own skin. Measured: ~0.02 on the blistered sample, 0.00 on flat red.
        pale_texels = injury & (hsv[:, :, 1] < 0.65 * skin_saturation) & (
            hsv[:, :, 2] > 1.15 * skin_value
        )
        pale_blister_share = float(pale_texels.sum()) / max(int(injury.sum()), 1)
    else:
        dark_neutral_share = 0.0
        pale_blister_share = 0.0

    # Same emissive glow as the photo reconstruction: flagged texels light up,
    # the rest stays dark. Only PBR materials can carry it, and only patches
    # passing the reporting floor glow.
    glow = np.zeros_like(texture)
    if flagged:
        halo = cv2.GaussianBlur(injury.astype(np.float32), (0, 0), 3.0)
        halo = np.clip(halo * 1.8, 0.0, 1.0)
        glow = (halo[:, :, None] * np.array([255.0, 255.0, 255.0])).astype(np.uint8)
    material = getattr(mesh.visual, "material", None)
    if isinstance(material, PBRMaterial):
        material.emissiveTexture = Image.fromarray(glow)
        material.emissiveFactor = [0.45, 0.45, 0.45]
    # Grade colour only for patches that pass the same reporting floor as the
    # photo path, so the severity never contradicts the flag.
    summary = burn_colour_stats(
        texture, injury if flagged else np.zeros_like(injury), region
    )
    return {
        "textured": True,
        "texture_size": [int(width), int(height)],
        "burn_colour": summary,
        "dark_neutral_share": round(dark_neutral_share, 4),
        "pale_blister_share": round(pale_blister_share, 4),
        "injury_pixel_ratio": round(float(injury.mean()), 4),
        "injury_roi_ratio": round(
            float(injury.sum()) / max(int(region.sum()), 1), 4
        ),
        "injury_flag": "possible" if flagged else "none",
        "injury_basis": "colour deviation vs the model's own skin; not a medical diagnosis",
        "injury_confidence": "heuristic-not-validated",
        "tbsa_note": (
            None
            if reference is not None
            else "no TBSA line for an open scan: the model may be a partial surface"
        ),
        **metrics,
    }


def import_model(
    data: bytes,
    filename: str,
    *,
    unit_scale_mm: float = 1.0,
) -> tuple[trimesh.Trimesh, dict]:
    """Validate, normalise and describe an imported 3D hand model.

    ``unit_scale_mm`` converts model units to millimetres (Meshroom often
    exports metres, so 1000 turns them into millimetres).
    """
    if not (unit_scale_mm > 0):
        raise ValueError("unit scale must be positive")
    mesh = load_model(data, filename)
    if unit_scale_mm != 1.0:
        mesh.apply_scale(unit_scale_mm)

    # Estimation is AI-only (rendered view + MedGemma, see the ai-estimate
    # endpoint). The texture triage is still computed here only to bake the
    # deviant-texel glow highlight into the model; its numbers are not
    # presented as the estimate.
    triage = triage_textured_model(mesh)
    meta = {
        "engine": "imported-model",
        "subject": "hand",
        "analysis_mode": "ai",
        "source": "uploaded-3d",
        "source_format": Path(filename).suffix.lower().lstrip("."),
        "unit_scale_mm": unit_scale_mm,
        "scale_source": (
            "model-units-assumed-mm" if unit_scale_mm == 1.0 else "user-unit-scale"
        ),
        "landmarks": 0,
        "detections": 0,
        "input_images": 0,
        "handedness": "Unknown",
        "detail": "imported",
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "extents_mm": [round(float(value), 2) for value in mesh.extents],
        "volume_mm3": round(float(abs(mesh.volume)), 2),
        "forearm_mm": 0.0,
        "forearm_source": "not_visible",
        "forearm_cap_ignored": True,
        "visible_side": "unknown",
        "side_confidence": "imported-model",
        "opposite_side": "estimated",
        "side_note": (
            "Imported 3D model: the whole uploaded surface is treated as observed. "
            "Model units are assumed to be millimetres unless a unit scale is given."
        ),
        "geometry_fallback": None,
        "hidden_side": "not-applicable",
        "paired_views": False,
        **triage,
    }
    return mesh, meta

"""Regression checks for the adaptive injury colour heuristic and UV texture."""

from __future__ import annotations

import io
import json
import struct
from pathlib import Path

import cv2
import numpy as np
import pytest
import trimesh

from app.convert.hand_service import MODEL_PATH, reconstruct_hand
from app.convert.hand_texture import injury_mask

SAMPLE = Path(__file__).resolve().parents[1] / "models" / "woman_hands.jpg"


def test_dark_skin_and_creases_are_not_flagged_as_injuries() -> None:
    image = np.full((100, 100, 3), [107, 76, 65], dtype=np.uint8)
    image[::10, :] = [70, 50, 42]
    mask = injury_mask(image, np.ones((100, 100), dtype=bool))
    assert mask.mean() == 0.0


def test_local_red_patch_is_flagged() -> None:
    image = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    image[40:60, 40:60] = [220, 90, 80]
    mask = injury_mask(image, np.ones((100, 100), dtype=bool))
    assert bool(mask[40:60, 40:60].all())
    assert not bool(mask[:40].any())
    assert not bool(mask[60:].any())


def test_mask_is_limited_to_supplied_roi() -> None:
    image = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    image[40:60, 40:60] = [220, 90, 80]
    roi = np.zeros((100, 100), dtype=bool)
    roi[60:80, 60:80] = True
    mask = injury_mask(image, roi)
    assert not bool(mask.any())


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="landmark model not downloaded")
def test_glb_embeds_source_photo_as_uv_texture() -> None:
    bgr = cv2.imread(str(SAMPLE))
    assert bgr is not None
    mesh, meta = reconstruct_hand([bgr], detail="draft")
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    raw = buffer.getvalue()

    json_length = struct.unpack("<I", raw[12:16])[0]
    document = json.loads(raw[20:20 + json_length])
    primitive = document["meshes"][0]["primitives"][0]
    assert "TEXCOORD_0" in primitive["attributes"]
    assert "COLOR_0" not in primitive["attributes"]
    material = document["materials"][0]["pbrMetallicRoughness"]
    assert material["baseColorTexture"]["index"] == 0
    assert document["images"]

    loaded = trimesh.load(io.BytesIO(raw), file_type="glb", force="mesh")
    assert loaded.visual.kind == "texture"
    texture = np.array(loaded.visual.material.baseColorTexture)
    padding = meta["uv_padding_px"]
    height, width = bgr.shape[:2]
    patch = texture[padding:padding + height, padding:padding + width]
    assert np.array_equal(patch, cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))

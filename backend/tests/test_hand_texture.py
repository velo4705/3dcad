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

from app.convert.hand_service import MODEL_PATH, detect_hands, reconstruct_hand
from app.convert.hand_silhouette import (
    forearm_frame,
    measure_forearm,
    segment_hand,
    trim_forearm,
)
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


def test_forearm_measurement_stops_at_sleeve() -> None:
    points = np.zeros((21, 2))
    points[0] = (100, 100)
    points[5], points[9], points[13], points[17] = (
        (80, 60),
        (100, 55),
        (120, 60),
        (140, 70),
    )
    points[12] = (105, 10)
    wrist, direction, perpendicular, half = forearm_frame(points)

    image = np.full((400, 400, 3), (120, 150, 190), dtype=np.uint8)
    mask = np.zeros((400, 400), dtype=np.uint8)
    end = wrist + direction * 200
    cv2.fillConvexPoly(
        mask,
        np.array(
            [
                wrist + perpendicular * half * 0.7,
                end + perpendicular * half * 0.6,
                end - perpendicular * half * 0.6,
                wrist - perpendicular * half * 0.7,
            ],
            dtype=np.int32,
        ),
        1,
    )
    sleeve = np.zeros((400, 400), dtype=np.uint8)
    sleeve_start = wrist + direction * 150
    sleeve_end = wrist + direction * 220
    cv2.fillConvexPoly(
        sleeve,
        np.array(
            [
                sleeve_start + perpendicular * half,
                sleeve_end + perpendicular * half,
                sleeve_end - perpendicular * half,
                sleeve_start - perpendicular * half,
            ],
            dtype=np.int32,
        ),
        1,
    )
    mask[sleeve > 0] = 1
    image[sleeve > 0] = (30, 40, 90)

    measured = measure_forearm(mask, image, points)
    assert 100.0 < measured < 155.0

    trimmed = trim_forearm(mask.copy(), image, points)
    ys, xs = np.nonzero(trimmed)
    offsets = np.column_stack((xs - wrist[0], ys - wrist[1])).astype(float)
    assert float((offsets @ direction).max()) < 160.0


def test_hand_without_forearm_measures_short() -> None:
    points = np.zeros((21, 2))
    points[0] = (100, 100)
    points[5], points[9], points[13], points[17] = (
        (80, 60),
        (100, 55),
        (120, 60),
        (140, 70),
    )
    points[12] = (105, 10)
    _, _, _, half = forearm_frame(points)
    image = np.full((300, 300, 3), (120, 150, 190), dtype=np.uint8)
    mask = np.zeros((300, 300), dtype=np.uint8)
    cv2.circle(mask, (100, 80), int(half), 1, -1)
    assert measure_forearm(mask, image, points) < 30.0


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="landmark model not downloaded")
def test_white_background_is_not_kept_in_hand_mask() -> None:
    bgr = cv2.imread(str(SAMPLE))
    assert bgr is not None
    hand = detect_hands(bgr)[0]
    mask = segment_hand(bgr, hand["screen"]).astype(bool)
    composite = np.full_like(bgr, 255)
    composite[mask] = bgr[mask]

    clean = segment_hand(composite, hand["screen"]).astype(bool)
    near_white = composite.min(axis=2) > 235
    leak = float((clean & near_white).sum() / max(clean.sum(), 1))
    assert leak < 0.01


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

    # Hand pixels survive exactly (check well inside the mask, since GrabCut
    # boundary pixels can vary slightly between runs); the frame background is
    # replaced by flat skin, never the scene.
    assert meta["background_masked"] is True
    hand_mask = segment_hand(bgr, detect_hands(bgr)[0]["screen"]).astype(bool)
    interior = hand_mask.copy()
    for _ in range(3):
        interior = (
            interior
            & np.roll(interior, 1, axis=0)
            & np.roll(interior, -1, axis=0)
            & np.roll(interior, 1, axis=1)
            & np.roll(interior, -1, axis=1)
        )
    source = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    assert np.array_equal(patch[interior], source[interior])

    corners = np.concatenate(
        [
            patch[:20, :20].reshape(-1, 3),
            patch[:20, -20:].reshape(-1, 3),
            patch[-20:, :20].reshape(-1, 3),
            patch[-20:, -20:].reshape(-1, 3),
        ]
    )
    assert np.unique(corners, axis=0).shape[0] == 1

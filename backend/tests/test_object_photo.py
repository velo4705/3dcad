"""Single-photo object reconstruction: segmentation, mesh and texture."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.convert.object_photo import (
    build_object_mesh,
    reconstruct_object,
    segment_subject,
)


def object_photo() -> np.ndarray:
    """A coloured object on a plain background."""
    image = np.full((480, 640, 3), 235, np.uint8)
    cv2.ellipse(image, (320, 240), (150, 100), 20, 0, 360, (60, 90, 150), -1, cv2.LINE_AA)
    cv2.rectangle(image, (260, 190), (380, 290), (40, 60, 120), -1)
    return image


def test_segment_subject_finds_the_object() -> None:
    mask = segment_subject(object_photo())
    assert 0.02 < mask.mean() < 0.95


def test_object_mesh_is_watertight_and_carries_uvs() -> None:
    image = object_photo()
    mask = segment_subject(image)
    mesh, meta, uv = build_object_mesh(
        image, mask, detail="draft", target_length_mm=120.0
    )
    assert meta["subject"] == "object"
    assert meta["scale_source"] == "target-length-assumed"
    assert meta["depth_source"] == "estimated-from-silhouette"
    assert mesh.is_watertight
    assert uv.shape == (len(mesh.vertices), 2)
    assert float(mesh.extents.max()) == pytest.approx(120.0, rel=0.05)


def test_reconstruct_object_is_textured_without_tbsa() -> None:
    mesh, meta = reconstruct_object(
        [object_photo()], [None], detail="draft", target_length_mm=120.0
    )
    assert mesh.is_watertight
    assert meta["textured"] is True
    assert meta["texture_preserves_source_pixels"] is True
    assert meta["input_images"] == 1
    assert meta["source_image"] == 0
    assert 0.0 <= meta["texture_coverage"] <= 1.0
    assert meta["observed_surface_fraction"] + meta["estimated_surface_fraction"] == pytest.approx(1.0)
    assert meta["injury_confidence"] == "heuristic-not-validated"
    assert meta["accuracy_percent"] == round(100.0 * meta["texture_coverage"], 1)
    assert "not a validated 3D accuracy metric" in meta["accuracy_basis"]
    assert "tbsa_illustrative_percent" not in meta


def test_blank_photo_is_rejected() -> None:
    with pytest.raises(ValueError):
        segment_subject(np.full((240, 320, 3), 255, np.uint8))

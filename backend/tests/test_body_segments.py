"""Checks for Lund--Browder body-segment TBSA support."""

from __future__ import annotations

import cv2
import numpy as np
import pytest
import trimesh

from app.convert.body_segments import list_segments, surface_percent
from app.convert.hand_service import reconstruct_hand
from app.convert.hand_texture import injury_area_metrics


def test_surface_percent_reads_the_chart() -> None:
    assert surface_percent("head_anterior", "adult") == 3.5
    assert surface_percent("head_anterior", "0") == 9.5
    assert surface_percent("head_posterior", "5") == 6.5
    assert surface_percent("thigh_anterior", "adult") == 4.75
    assert surface_percent("thigh_anterior", "0") == 2.75
    assert surface_percent("lower_leg_posterior", "15") == 3.75
    assert surface_percent("forearm_anterior") == 1.5
    assert surface_percent("trunk_anterior") == 13.0
    assert surface_percent("foot_dorsal") == 1.25
    with pytest.raises(ValueError):
        surface_percent("spleen")
    with pytest.raises(ValueError):
        surface_percent("head_anterior", "ancient")


def test_segment_catalogue() -> None:
    segments = list_segments()
    ids = {entry["id"] for entry in segments}
    assert "trunk_anterior" in ids and "thigh_posterior" in ids
    head = next(entry for entry in segments if entry["id"] == "head_anterior")
    assert head["age_varying"] is True
    forearm = next(entry for entry in segments if entry["id"] == "forearm_anterior")
    assert forearm["age_varying"] is False


def test_segment_tbsa_uses_surface_formula() -> None:
    box = trimesh.creation.box(extents=[100.0, 100.0, 100.0])
    top_only = box.vertices[:, 2] > 0
    metrics = injury_area_metrics(
        box,
        top_only,
        visible=box.vertices[:, 2] >= 0,
        segment_surface_percent=13.0,
        segment_id="trunk_anterior",
    )
    # Visible surface fully flagged: TBSA = 1.0 x segment surface %.
    assert metrics["injury_surface_ratio"] == pytest.approx(1.0)
    assert metrics["tbsa_illustrative_percent"] == pytest.approx(13.0)
    assert "trunk_anterior" in metrics["tbsa_note"]


def _torso_photo() -> np.ndarray:
    image = np.full((480, 640, 3), (210, 210, 210), np.uint8)
    skin = (140, 170, 205)
    cv2.ellipse(image, (320, 240), (170, 200), 0, 0, 360, skin, -1, cv2.LINE_AA)
    cv2.ellipse(image, (320, 220), (60, 60), 0, 0, 360, (60, 70, 200), -1, cv2.LINE_AA)
    return image


def test_body_segment_reconstruction_uses_segment_tbsa() -> None:
    mesh, meta = reconstruct_hand(
        [_torso_photo()],
        detail="draft",
        target_length_mm=500.0,
        body_segment="trunk_anterior",
        age_band="adult",
    )
    assert meta["subject"] == "trunk_anterior"
    assert meta["body_segment"] == "trunk_anterior"
    assert meta["segment_surface_percent"] == 13.0
    assert meta["scale_source"] == "target-length-assumed"
    assert meta["injury_flag"] in {"possible", "none"}
    assert meta["tbsa_illustrative_percent"] is not None
    assert "trunk_anterior" in meta["tbsa_note"]
    assert mesh.is_watertight

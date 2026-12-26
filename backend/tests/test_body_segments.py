"""Checks for Lund--Browder body-segment TBSA support."""

from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import trimesh

from app.convert import hand_service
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


def _frame_filling_torso_photo() -> np.ndarray:
    """Skin fills the whole frame and touches every edge (a trunk close-up)."""
    image = np.full((480, 640, 3), (140, 170, 205), np.uint8)
    cv2.circle(image, (320, 240), 60, (60, 70, 200), -1, cv2.LINE_AA)
    return image


def test_frame_filling_body_segment_is_not_rejected_as_close_up() -> None:
    # The hand silhouette path rejects frame-filling skin as a close-up; a
    # trunk legitimately fills the frame, so segment reconstruction must not.
    mesh, meta = reconstruct_hand(
        [_frame_filling_torso_photo()],
        detail="draft",
        target_length_mm=500.0,
        body_segment="trunk_anterior",
    )
    assert meta["subject"] == "trunk_anterior"
    assert meta["hands_excluded"] == 0
    assert mesh.is_watertight


def _fake_hand_detection() -> dict:
    points = [
        SimpleNamespace(x=0.45 + 0.1 * np.sin(i), y=0.45 + 0.1 * np.cos(i))
        for i in range(21)
    ]
    return {"screen": points}


def test_overlapping_hand_is_excluded_from_body_segment(monkeypatch) -> None:
    # A hand resting on the torso is skin-connected to it; when the trunk is
    # requested the hand must be cut out instead of failing or merging in.
    monkeypatch.setattr(
        hand_service, "detect_hands", lambda _image: [_fake_hand_detection()]
    )
    mesh, meta = reconstruct_hand(
        [_frame_filling_torso_photo()],
        detail="draft",
        target_length_mm=500.0,
        body_segment="trunk_anterior",
    )
    assert meta["hands_excluded"] == 1
    assert "excluded" in meta["side_note"]
    assert mesh.is_watertight


def test_exclude_detected_hands_cuts_the_hull(monkeypatch) -> None:
    monkeypatch.setattr(
        hand_service, "detect_hands", lambda _image: [_fake_hand_detection()]
    )
    mask = np.ones((200, 200), np.uint8)
    source = np.zeros((200, 200, 3), np.uint8)
    remaining, removed = hand_service._exclude_detected_hands(mask, source)
    assert removed == 1
    assert remaining[100, 100] == 0  # hand hull centre cut out
    assert remaining[5, 5] == 1  # torso remainder kept

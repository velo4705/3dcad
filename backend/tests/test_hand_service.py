"""Case matrix for local MediaPipe hand detection."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.convert.hand_service import MODEL_PATH, detect_hands, reconstruct_hand

pytestmark = pytest.mark.skipif(
    not MODEL_PATH.exists(), reason="hand landmark model is downloaded on first use"
)

SAMPLE = Path(__file__).resolve().parents[1] / "models" / "woman_hands.jpg"
CUBE = Path(__file__).resolve().parents[2] / "local_test" / "photo_to_3d_samples" / "view_000.png"


def test_trivial_blank_has_no_hands() -> None:
    blank = np.full((480, 640, 3), 255, np.uint8)
    assert detect_hands(blank) == []


def test_typical_sample_has_21_landmarks() -> None:
    if not SAMPLE.exists():
        pytest.skip("sample image not downloaded")
    image = cv2.cvtColor(cv2.imread(str(SAMPLE)), cv2.COLOR_BGR2RGB)
    hands = detect_hands(image)
    assert hands
    assert hands[0]["landmarks"] == 21


def test_adversarial_cube_has_no_hands() -> None:
    if not CUBE.exists():
        pytest.skip("cube fixture not available")
    image = cv2.imread(str(CUBE))
    assert detect_hands(image) == []


def test_landmark_fallback_never_invents_a_forearm(monkeypatch: pytest.MonkeyPatch) -> None:
    source = (
        Path(__file__).resolve().parents[2]
        / "local_test"
        / "hand_samples"
        / "hand_back.jpg"
    )
    image = cv2.imread(str(source))
    assert image is not None

    def fail(*_args: object, **_kwargs: object) -> None:
        raise ValueError("forced silhouette failure")

    monkeypatch.setattr("app.convert.hand_service.segment_hand", fail)
    mesh, meta = reconstruct_hand([image], detail="draft", forearm_mm=120)
    assert meta["engine"] == "landmark-parametric"
    assert meta["forearm_mm"] == 0.0
    assert meta["forearm_source"] == "not_visible"
    assert meta["forearm_max_mm"] == 120
    assert "forced silhouette failure" in meta["geometry_fallback"]
    assert len(mesh.faces) > 100


def test_reconstruct_hand_from_sample() -> None:
    if not SAMPLE.exists():
        pytest.skip("sample image not downloaded")
    image = cv2.cvtColor(cv2.imread(str(SAMPLE)), cv2.COLOR_BGR2RGB)
    mesh, meta = reconstruct_hand([image], detail="draft")
    assert mesh.is_watertight
    assert meta["landmarks"] == 21
    assert meta["engine"] in {"photo-volume", "landmark-parametric"}
    assert meta["visible_side"] in {"front", "back", "unknown"}
    assert meta["opposite_side"] == "estimated"
    assert meta["textured"] is True
    assert "injury_vertex_ratio" in meta

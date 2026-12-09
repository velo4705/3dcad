"""Checks for the AI (SAM) segmentation sub-section."""

from __future__ import annotations

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.convert.ai_segment import refine_sam_mask, sam_available, sam_prompt
from app.convert.hand_service import reconstruct_hand_ai
from worker.app import app as worker_app

SKIN = (140, 170, 205)


def _hand_photo() -> np.ndarray:
    image = np.full((480, 640, 3), (90, 105, 120), np.uint8)
    cv2.ellipse(image, (320, 240), (150, 90), -10, 0, 360, SKIN, -1, cv2.LINE_AA)
    for x in (380, 420, 460):
        cv2.line(image, (x, 300), (x + 20, 400), SKIN, 30, cv2.LINE_AA)
    return image


def _hand_mask() -> np.ndarray:
    mask = np.zeros((480, 640), np.uint8)
    cv2.ellipse(mask, (320, 240), (150, 90), -10, 0, 360, 1, -1, cv2.LINE_AA)
    for x in (380, 420, 460):
        cv2.line(mask, (x, 300), (x + 20, 400), 1, 30, cv2.LINE_AA)
    return mask


def test_sam_prompt_uses_the_largest_seed_component() -> None:
    image = _hand_photo()
    seed = np.zeros(image.shape[:2], dtype=bool)
    seed[100:200, 100:200] = True
    seed[10:20, 10:20] = True  # stray speck must not define the box

    box, points, labels = sam_prompt(image, seed)
    assert box[0] <= 100 and box[1] <= 100
    assert box[2] >= 199 and box[3] >= 199
    assert labels.tolist() == [1, 1, 1, 1, 1, 0, 0, 0, 0]
    assert ((points[:5, 0] >= 100) & (points[:5, 0] <= 199)).all()
    assert ((points[:5, 1] >= 100) & (points[:5, 1] <= 199)).all()


def test_sam_prompt_rejects_an_empty_seed() -> None:
    with pytest.raises(ValueError):
        sam_prompt(_hand_photo(), np.zeros((480, 640), dtype=bool))


def test_sam_availability_is_a_bool() -> None:
    assert isinstance(sam_available(), bool)


def test_refine_sam_mask_drops_background_and_keeps_enclosed_holes() -> None:
    image = np.full((200, 200, 3), 255, np.uint8)
    cv2.ellipse(image, (100, 100), (50, 70), 0, 0, 360, SKIN, -1, cv2.LINE_AA)
    cv2.circle(image, (100, 100), 12, (246, 246, 246), -1)  # enclosed pale blister

    raw = np.zeros((200, 200), np.uint8)
    cv2.ellipse(raw, (100, 100), (60, 80), 0, 0, 360, 1, -1)  # loose SAM edge
    raw[:, :30] = 1  # background strip connected to the frame border

    refined = refine_sam_mask(raw, image)
    assert refined[100, 100] == 1  # enclosed blister survives hole filling
    assert refined[100, 5] == 0  # border-connected background strip is dropped
    assert refined[100, 155] == 0  # loose edge outside the tissue is dropped


def test_reconstruct_hand_ai_uses_the_ai_mask(monkeypatch: pytest.MonkeyPatch) -> None:
    image = _hand_photo()
    mask = _hand_mask()
    monkeypatch.setattr("app.convert.ai_segment.segment_with_sam", lambda _image: mask)

    mesh, meta = reconstruct_hand_ai([image], detail="draft", target_length_mm=180.0)
    assert meta["engine"] == "ai-sam-photo-volume"
    assert meta["analysis_mode"] == "ai"
    assert meta["subject"] == "hand"
    assert meta["landmarks"] == 0
    assert meta["scale_source"] == "target-length-assumed"
    assert meta["ai_segmentation"] == "segment-anything vit_b"
    assert meta["textured"] is True
    assert mesh.is_watertight
    # The hand depth is capped at ~15% of its length, like the manual path.
    assert float(mesh.extents[2]) <= 0.16 * 180.0


def test_worker_ai_route_returns_a_glb(monkeypatch: pytest.MonkeyPatch) -> None:
    image = _hand_photo()
    mask = _hand_mask()
    monkeypatch.setattr("app.convert.ai_segment.segment_with_sam", lambda _image: mask)
    content = cv2.imencode(".jpg", image)[1].tobytes()

    client = TestClient(worker_app)
    status = client.get("/hand/ai/status")
    assert status.status_code == 200
    assert status.json()["mode"] == "ai"

    response = client.post(
        "/hand/ai/reconstruct",
        files=[("files", ("hand.jpg", content, "image/jpeg"))],
        data={"detail": "draft", "target_length_mm": "180", "cleanup": "true"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["hand"]["analysis_mode"] == "ai"
    assert body["artifacts_base64"]["glb"]
    # Blender is optional: auto uses it when installed, otherwise Trimesh.
    assert body["cleanup"] is not None
    assert body["cleanup"].get("error") is None
    assert body["cleanup"]["engine"] in {"trimesh", "blender"}

"""Case matrix for video-sweep hand reconstruction."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.convert.hand_video import extract_video_frames, reconstruct_hand_video
from worker.app import app as worker_app

pytestmark = pytest.mark.skipif(
    not (Path(__file__).resolve().parents[1] / "models" / "woman_hands.jpg").exists(),
    reason="sample image not downloaded",
)

SAMPLE = Path(__file__).resolve().parents[1] / "models" / "woman_hands.jpg"
CUBE = Path(__file__).resolve().parents[2] / "local_test" / "photo_to_3d_samples" / "view_000.png"


def make_video(image: np.ndarray, path: Path, frames: int = 8) -> bytes:
    height, width = image.shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (width, height))
    assert writer.isOpened()
    for _ in range(frames):
        writer.write(image)
    writer.release()
    return path.read_bytes()


def test_extracts_evenly_spaced_frames(tmp_path: Path) -> None:
    content = make_video(cv2.imread(str(SAMPLE)), tmp_path / "sample.mp4")
    frames = extract_video_frames(content, max_frames=4)
    assert len(frames) == 4


def test_typical_video_reconstructs_hand(tmp_path: Path) -> None:
    content = make_video(cv2.imread(str(SAMPLE)), tmp_path / "hand.mp4")
    mesh, meta = reconstruct_hand_video(content, detail="draft", max_frames=4, forearm_mm=100)
    assert mesh.is_watertight
    assert meta["source"] == "video-sweep"
    assert meta["video_frames_analysed"] == 4
    assert meta["forearm_max_mm"] == 100
    assert meta["forearm_source"] in {"photo", "not_visible"}


def test_adversarial_blank_video_has_no_hand(tmp_path: Path) -> None:
    blank = np.full((480, 640, 3), 255, np.uint8)
    content = make_video(blank, tmp_path / "blank.mp4")
    with pytest.raises(ValueError, match="no hand"):
        reconstruct_hand_video(content, max_frames=4)


def test_boundary_cube_video_has_no_hand(tmp_path: Path) -> None:
    cube = cv2.imread(str(CUBE))
    if cube is None:
        pytest.skip("cube fixture missing")
    content = make_video(cube, tmp_path / "cube.mp4")
    with pytest.raises(ValueError, match="no hand"):
        reconstruct_hand_video(content, max_frames=4)


def test_worker_endpoint_reconstructs_sweep_video(tmp_path: Path) -> None:
    content = make_video(cv2.imread(str(SAMPLE)), tmp_path / "worker.mp4")
    response = TestClient(worker_app).post(
        "/hand/video/reconstruct",
        files=[("file", ("hand.mp4", content, "video/mp4"))],
        data={"detail": "draft", "max_frames": "4", "forearm_mm": "100"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["artifacts_base64"]["glb"]
    assert body["hand"]["source"] == "video-sweep"
    assert body["hand"]["video_frames_analysed"] == 4

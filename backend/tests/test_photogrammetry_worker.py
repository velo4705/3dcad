"""HTTP-level check of the calibrated photogrammetry worker."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
from photogrammetry_fixtures import render_view  # noqa: E402

from app.convert.photogrammetry_sfm import subject_mask  # noqa: E402
from worker.app import app  # noqa: E402


def test_worker_reconstructs_calibrated_cube() -> None:
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    angles = [index * 20 for index in range(18)]
    files = [
        (
            "files",
            (f"view_{index}.png", cv2.imencode(".png", render_view(angle))[1].tobytes(), "image/png"),
        )
        for index, angle in enumerate(angles)
    ]
    response = client.post(
        "/reconstruct",
        files=files,
        data={"azimuths": json.dumps(angles), "focal_px": "500", "resolution": "24"},
    )
    assert response.status_code == 200, response.text
    accepted = response.json()
    assert accepted["status"] == "pending"
    job_id = accepted["id"]

    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status = client.get(f"/jobs/{job_id}").json()
        if status["status"] in {"completed", "failed"}:
            break
        time.sleep(0.1)
    else:
        raise AssertionError("worker job did not finish")

    assert status["status"] == "completed", status.get("error")
    body = status["result"]
    assert body["watertight"] is True
    assert body["faces"] > 100
    assert body["artifacts_base64"]["glb"]


def test_worker_uses_png_alpha_as_subject_mask() -> None:
    client = TestClient(app)
    angles = [0, 120, 240]
    files = []
    for index, angle in enumerate(angles):
        image = cv2.cvtColor(render_view(angle), cv2.COLOR_BGR2BGRA)
        alpha = subject_mask(render_view(angle))
        image[:, :, 3] = (alpha.astype(np.uint8) * 255)
        success, encoded = cv2.imencode(".png", image)
        assert success
        files.append(("files", (f"rgba_{index}.png", encoded.tobytes(), "image/png")))
    response = client.post(
        "/reconstruct",
        files=files,
        data={
            "azimuths": json.dumps(angles),
            "focal_px": "500",
            "quality": "low",
            "cleanup": "false",
        },
    )
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status = client.get(f"/jobs/{job_id}").json()
        if status["status"] in {"completed", "failed"}:
            break
        time.sleep(0.1)
    assert status["status"] == "completed", status.get("error")
    assert status["result"]["artifacts_base64"]["glb"]


def test_worker_hand_reconstruct_endpoint() -> None:
    client = TestClient(app)
    source = Path(__file__).resolve().parents[1] / "models" / "woman_hands.jpg"
    if not source.exists():
        pytest.skip("hand landmark model/sample not downloaded")
    response = client.post(
        "/hand/reconstruct",
        files=[("files", ("hand.jpg", source.read_bytes(), "image/jpeg"))],
        data={"detail": "draft"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["hand"]["landmarks"] == 21
    assert body["artifacts_base64"]["glb"]


def test_worker_reconstructs_single_photo_object() -> None:
    client = TestClient(app)
    response = client.post(
        "/reconstruct",
        files=[("files", ("view.png", cv2.imencode(".png", render_view(0))[1].tobytes(), "image/png"))],
        data={"azimuths": json.dumps([0]), "quality": "low", "target_length_mm": "120"},
    )
    assert response.status_code == 200, response.text
    accepted = response.json()
    assert accepted["status"] == "pending"
    job_id = accepted["id"]
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        status = client.get(f"/jobs/{job_id}").json()
        if status["status"] in {"completed", "failed"}:
            break
        time.sleep(0.1)
    assert status["status"] == "completed", status.get("error")
    body = status["result"]
    assert body["object"]["subject"] == "object"
    assert body["object"]["scale_source"] == "target-length-assumed"
    assert body["object"]["textured"] is True
    assert body["watertight"] is True
    assert body["artifacts_base64"]["glb"]

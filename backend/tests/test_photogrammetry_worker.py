"""HTTP-level check of the calibrated photogrammetry worker."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import cv2
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
from photogrammetry_fixtures import render_view  # noqa: E402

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


def test_worker_rejects_single_photo() -> None:
    client = TestClient(app)
    response = client.post(
        "/reconstruct",
        files=[("files", ("view.png", cv2.imencode(".png", render_view(0))[1].tobytes(), "image/png"))],
        data={"azimuths": json.dumps([0])},
    )
    assert response.status_code == 200
    assert "error" in response.json()

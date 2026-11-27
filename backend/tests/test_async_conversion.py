"""Async conversion accepts immediately and exposes a pollable result."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

CONVERT_URL = "/api/v1/conversion/convert-async"

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="30mm" '
    'viewBox="0 0 50 30"><rect x="0" y="0" width="50" height="30"/></svg>'
)


def test_async_job_completes(client: TestClient) -> None:
    accepted = client.post(
        CONVERT_URL,
        files={"file": ("square.svg", SVG.encode(), "image/svg+xml")},
        data={"depth_mm": "8", "name": "Async square"},
    )
    assert accepted.status_code == 202, accepted.text
    job_id = accepted.json()["id"]

    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status = client.get(f"/api/v1/conversion/jobs/{job_id}")
        assert status.status_code == 200, status.text
        body = status.json()
        if body["status"] in {"completed", "failed"}:
            break
        time.sleep(0.1)
    else:
        raise AssertionError("async job did not finish in time")

    assert body["status"] == "completed", body.get("error")
    assert body["result"]["output_bbox_mm"] == [50.0, 30.0, 8.0]
    assert body["result"]["watertight"] is True

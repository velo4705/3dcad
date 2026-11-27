"""Regression test: Z-depth slider downloads rescale the mesh without re-conversion."""

from __future__ import annotations

import io
from pathlib import Path

import trimesh
from fastapi.testclient import TestClient

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/authored/plate_100x60_holes.dxf"


def test_download_can_rescale_z_without_ai(client: TestClient) -> None:
    created = client.post(
        "/api/v1/conversion/convert",
        files={"file": ("plate.dxf", FIXTURE.read_bytes(), "application/octet-stream")},
        data={"depth_mm": "8"},
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    original = client.get(f"/api/v1/conversion/{job_id}/download/glb")
    assert original.status_code == 200
    assert trimesh.load(io.BytesIO(original.content), file_type="glb", force="mesh").extents[2] == 8.0

    scaled = client.get(f"/api/v1/conversion/{job_id}/download/glb?depth_mm=25")
    assert scaled.status_code == 200
    mesh = trimesh.load(io.BytesIO(scaled.content), file_type="glb", force="mesh")
    extents = [round(float(v), 3) for v in mesh.extents]
    assert extents == [100.0, 60.0, 25.0]
    assert mesh.is_watertight

    # The stored job is untouched; no re-conversion happened.
    assert client.get(f"/api/v1/conversion/{job_id}").json()["depth_mm"] == 8.0

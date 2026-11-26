"""Regression test: the generate-and-download endpoint needs no persisted state."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/authored/plate_100x60_holes.dxf"


def test_convert_download_returns_zip_and_persists_nothing(client: TestClient) -> None:
    response = client.post(
        "/api/v1/conversion/convert/download",
        files={"file": ("plate.dxf", FIXTURE.read_bytes(), "application/octet-stream")},
        data={"operation": "extrude", "depth_mm": "8"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/zip")

    with zipfile.ZipFile(__import__("io").BytesIO(response.content)) as archive:
        names = archive.namelist()
        assert "result.json" in names
        for fmt in ("obj", "glb", "stl"):
            assert f"plate.{fmt}" in names
        result = json.loads(archive.read("result.json"))
    assert result["output_bbox_mm"] == [100.0, 60.0, 8.0]
    assert result["watertight"] is True

    # Nothing was saved for later lookup: this is a pure generate-and-download.
    assert client.get(f"/api/v1/conversion/{result['id']}").status_code == 404

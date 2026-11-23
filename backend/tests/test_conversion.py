"""Validated 7-case vector conversion matrix plus export and API round-trips."""

from __future__ import annotations

from pathlib import Path

import ezdxf
import numpy as np
import trimesh

from app.convert.converter import convert_bytes, convert_file
from app.convert.exporters import job_directory

CONVERT_URL = "/api/v1/conversion/convert"


def _dxf(tmp_path: Path, filename: str, insunits: int, draw) -> Path:
    """Create a small DXF with the given $INSUNITS and modelspace entities."""
    document = ezdxf.new("R2010")
    document.header["$INSUNITS"] = insunits
    draw(document.modelspace())
    path = tmp_path / filename
    document.saveas(str(path))
    return path


def _flange_dxf(tmp_path: Path) -> Path:
    def draw(modelspace) -> None:
        modelspace.add_circle((0, 0), 70)
        for x in (-40, 40):
            for y in (-40, 40):
                modelspace.add_circle((x, y), 6)

    return _dxf(tmp_path, "flange.dxf", 4, draw)


def test_1_trivial_rectangle(tmp_path: Path) -> None:
    """10 x 10 mm rectangle extruded 5 mm -> exact bbox."""
    path = _dxf(
        tmp_path,
        "trivial.dxf",
        4,
        lambda ms: ms.add_lwpolyline(
            [(0, 0), (10, 0), (10, 10), (0, 10)], close=True
        ),
    )
    result = convert_file(path, depth_mm=5)
    assert np.allclose(result["output_bbox_mm"], [10, 10, 5], atol=0.01)
    assert result["watertight"] is True
    assert result["volume_mm3"] == 500.0


def test_2_typical_flange_with_holes(tmp_path: Path) -> None:
    """Outer Ø140 with four Ø12 holes extruded 12 mm."""
    result = convert_file(_flange_dxf(tmp_path), depth_mm=12)
    assert np.allclose(result["output_bbox_mm"], [140, 140, 12], atol=0.01)
    assert result["watertight"] is True
    assert result["hole_count"] == 4
    assert result["profile_count"] == 5


def test_3_boundary_inch_units(tmp_path: Path) -> None:
    """$INSUNITS=1 inches: 2 x 3 in extruded 0.25 in -> mm bbox."""
    path = _dxf(
        tmp_path,
        "inches.dxf",
        1,
        lambda ms: ms.add_lwpolyline(
            [(0, 0), (2, 0), (2, 3), (0, 3)], close=True
        ),
    )
    result = convert_file(path, depth_mm=0.25 * 25.4)
    assert np.allclose(result["output_bbox_mm"], [50.8, 76.2, 6.35], atol=0.01)
    assert result["unit_scale_to_mm"] == 25.4
    assert result["source_units"] == "in (converted to mm)"


def test_4_adversarial_open_polyline(client, tmp_path: Path) -> None:
    """An open profile is rejected with a clear 400, never meshed."""
    path = _dxf(
        tmp_path,
        "open.dxf",
        4,
        lambda ms: ms.add_lwpolyline([(0, 0), (10, 0), (10, 10)], close=False),
    )
    response = client.post(
        CONVERT_URL,
        files={"file": ("open.dxf", path.read_bytes(), "application/octet-stream")},
        data={"depth_mm": "5"},
    )
    assert response.status_code == 400
    assert "not closed" in response.json()["detail"]


def test_5_svg_viewbox_mm() -> None:
    """SVG viewBox 200x100 with width=200mm -> 200x100x7 mm."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" '
        'width="200mm" height="100mm">'
        '<path d="M 0 0 L 200 0 L 200 100 L 0 100 Z"/></svg>'
    )
    result = convert_bytes(svg.encode("utf-8"), "drawing.svg", depth_mm=7)
    assert np.allclose(result["output_bbox_mm"], [200, 100, 7], atol=0.05)
    assert result["source_units"] == "mm (svg width)"
    assert result["unit_scale_to_mm"] == 1.0


def test_6_revolution(tmp_path: Path) -> None:
    """Annular profile revolved around Y -> 40x40x30 mm extents."""
    path = _dxf(
        tmp_path,
        "ring.dxf",
        4,
        lambda ms: ms.add_lwpolyline(
            [(10, 0), (20, 0), (20, 30), (10, 30)], close=True
        ),
    )
    result = convert_file(path, operation="revolve", depth_mm=30)
    assert np.allclose(result["output_bbox_mm"], [40, 40, 30], atol=0.01)


def test_7_impossible_raster(client) -> None:
    """A raster upload is rejected with an explicit vector-drawing message."""
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
    response = client.post(
        CONVERT_URL,
        files={"file": ("photo.png", png, "image/png")},
    )
    assert response.status_code == 400
    assert "vector drawing" in response.json()["detail"]


def test_export_roundtrip(tmp_path: Path) -> None:
    """OBJ and GLB reload with the same bbox as the verified mesh."""
    result = convert_file(_flange_dxf(tmp_path), depth_mm=12)
    directory = job_directory(result["id"])
    for fmt in ("obj", "glb"):
        path = directory / f"{result['id']}.{fmt}"
        reloaded = trimesh.load(path, force="mesh")
        assert np.allclose(
            reloaded.extents, result["output_bbox_mm"], atol=0.01
        ), fmt


def test_api_multipart_convert_and_downloads(client, tmp_path: Path) -> None:
    """POST multipart -> 201 result; list/get/download endpoints work."""
    path = _dxf(
        tmp_path,
        "plate.dxf",
        4,
        lambda ms: ms.add_lwpolyline(
            [(0, 0), (10, 0), (10, 10), (0, 10)], close=True
        ),
    )
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", path.read_bytes(), "application/octet-stream")},
        data={"operation": "extrude", "depth_mm": "5", "name": "Plate"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"].startswith("CNV-")
    assert body["name"] == "Plate"
    assert body["status"] == "completed"
    assert set(body["downloads"]) == {"obj", "glb", "stl"}
    assert np.allclose(body["output_bbox_mm"], [10, 10, 5], atol=0.01)

    jobs = client.get("/api/v1/conversion/jobs").json()
    assert any(job["id"] == body["id"] for job in jobs)

    single = client.get(f"/api/v1/conversion/{body['id']}").json()
    assert single["id"] == body["id"]

    for fmt in ("obj", "glb", "stl"):
        downloaded = client.get(body["downloads"][fmt])
        assert downloaded.status_code == 200
        assert downloaded.headers["content-disposition"] == (
            f'attachment; filename="{body["id"]}.{fmt}"'
        )

    missing = client.get("/api/v1/conversion/CNV-DOESNOTEXIST")
    assert missing.status_code == 404


def test_capabilities(client) -> None:
    """Capabilities report the real local converter and optional providers."""
    body = client.get("/api/v1/conversion/capabilities").json()
    assert body["local_vector_converter"]["status"] == "available"
    assert body["local_vector_converter"]["formats"] == ["dxf", "svg"]
    assert body["local_vector_converter"]["exports"] == ["obj", "glb", "stl"]
    assert [provider["key"] for provider in body["providers"]] == [
        "blender_mcp",
        "rodin_image_to_3d",
        "claude_design",
    ]

"""Raster uploads need a dimension spec; pixels are never used as measurements."""

from __future__ import annotations

import io
import json
import tempfile
import zipfile

import ezdxf
import numpy as np
import pytest

from app.api.routes.conversion import IMAGE_EXTENSIONS

CONVERT_URL = "/api/v1/conversion/convert"
DOWNLOAD_URL = "/api/v1/conversion/convert/download"
JOBS_URL = "/api/v1/conversion/jobs"

# Minimal signatures. The API deliberately treats raster bytes as opaque: every
# dimension comes from the spec, never from decoding or measuring the image.
_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
_WEBP = b"RIFF" + b"\x00" * 4 + b"WEBP" + b"\x00" * 40
_AVIF = b"\x00\x00\x00\x18ftypavif" + b"\x00" * 40


def _spec_json(**overrides) -> str:
    spec = {
        "units": "mm",
        "outer": {"shape": "rectangle", "width": 100, "height": 60},
        "holes": [],
        "depth_mm": 8,
        "operation": "extrude",
    }
    spec.update(overrides)
    return json.dumps(spec)


def _dxf_bytes() -> bytes:
    """A simple 10 x 10 mm DXF used to check the vector path is unchanged."""
    document = ezdxf.new("R2010")
    document.header["$INSUNITS"] = 4
    document.modelspace().add_lwpolyline(
        [(0, 0), (10, 0), (10, 10), (0, 10)], close=True
    )
    stream = io.StringIO()
    document.write(stream)
    return stream.getvalue().encode("utf-8")


def test_image_extensions_constant() -> None:
    assert IMAGE_EXTENSIONS == {
        ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".avif"
    }


@pytest.mark.parametrize("suffix", sorted(ext[1:] for ext in IMAGE_EXTENSIONS))
def test_all_raster_extensions_accepted_with_spec(client, suffix: str) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": (f"plate.{suffix}", _PNG, "image/png")},
        data={"spec": _spec_json()},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_format"] == suffix
    assert np.allclose(body["output_bbox_mm"], [100, 60, 8], atol=0.01)


def test_raster_png_with_valid_spec_is_measured_and_watertight(client) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.png", _PNG, "image/png")},
        data={"spec": _spec_json()},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert np.allclose(body["output_bbox_mm"], [100, 60, 8], atol=0.01)
    assert body["watertight"] is True
    assert body["source_format"] == "png"
    assert body["source_filename"] == "plate.png"
    assert body["name"] == "plate"  # image stem when no name field is supplied
    assert body["depth_mm"] == 8.0
    for fmt in ("obj", "glb", "stl"):
        assert client.get(body["downloads"][fmt]).status_code == 200


def test_raster_webp_inch_spec_overrides_form_numbers(client) -> None:
    spec = _spec_json(
        units="in",
        outer={"shape": "rectangle", "width": 2, "height": 3},
        depth_mm=0.5,
    )
    response = client.post(
        CONVERT_URL,
        files={"file": ("bracket.webp", _WEBP, "image/webp")},
        data={
            "spec": spec,
            "name": "InchBracket",
            "depth_mm": "999",  # ignored: spec depth is authoritative
            "unit_override": "mm",  # ignored: spec units are authoritative
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    # depth_mm in the spec is millimetres, so 0.5 stays 0.5 (the form's 999 is ignored).
    assert np.allclose(body["output_bbox_mm"], [50.8, 76.2, 0.5], atol=0.01)
    assert body["watertight"] is True
    assert body["source_format"] == "webp"
    assert body["source_filename"] == "bracket.webp"
    assert body["name"] == "InchBracket"
    assert body["depth_mm"] == 0.5
    assert body["unit_scale_to_mm"] == 25.4


def test_raster_avif_is_accepted(client) -> None:
    assert ".avif" in IMAGE_EXTENSIONS
    response = client.post(
        CONVERT_URL,
        files={"file": ("hook.avif", _AVIF, "image/avif")},
        data={"spec": _spec_json(), "name": "Hook"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_format"] == "avif"
    assert body["output_bbox_mm"] == [100.0, 60.0, 8.0]


@pytest.mark.parametrize("raw_spec", [None, "", "   "])
def test_raster_without_spec_is_rejected_without_persisting(client, raw_spec) -> None:
    before = {job["id"] for job in client.get(JOBS_URL).json()}
    data = {} if raw_spec is None else {"spec": raw_spec}
    response = client.post(
        CONVERT_URL,
        files={"file": ("photo.png", _PNG, "image/png")},
        data=data,
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "dimension spec" in detail
    assert "vector drawing" in detail  # keeps the legacy rejection assertion honest
    assert {job["id"] for job in client.get(JOBS_URL).json()} == before


@pytest.mark.parametrize(
    "raw_spec",
    [
        "{not json",
        json.dumps({"error": "no dimension annotations found"}),
        json.dumps({"units": "mm", "outer": {"shape": "rectangle", "height": 60}}),
        json.dumps({"units": "parsecs", "outer": {"shape": "rectangle",
                                                  "width": 100, "height": 60}}),
    ],
)
def test_raster_with_invalid_spec_is_rejected(client, raw_spec: str) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.png", _PNG, "image/png")},
        data={"spec": raw_spec},
    )
    assert response.status_code == 400
    assert "dimension spec" in response.json()["detail"].lower()


def test_raster_download_returns_stateless_zip(client) -> None:
    response = client.post(
        DOWNLOAD_URL,
        files={"file": ("plate.png", _PNG, "image/png")},
        data={"spec": _spec_json()},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = archive.namelist()
        assert "result.json" in names
        for fmt in ("obj", "glb", "stl"):
            assert f"plate.{fmt}" in names
        result = json.loads(archive.read("result.json"))
    assert np.allclose(result["output_bbox_mm"], [100, 60, 8], atol=0.01)
    assert result["watertight"] is True
    assert result["source_format"] == "png"
    assert client.get(f"/api/v1/conversion/{result['id']}").status_code == 404


def test_raster_authored_temp_dxf_removed_after_success(client, tmp_path, monkeypatch) -> None:
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.png", _PNG, "image/png")},
        data={"spec": _spec_json()},
    )
    assert response.status_code == 201, response.text
    assert list(scratch.iterdir()) == []  # authored DXF and .expected.json gone


def test_raster_authored_temp_dxf_removed_after_failure(client, tmp_path, monkeypatch) -> None:
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    # A bow-tie polygon passes spec validation but cannot form a valid solid.
    spec = _spec_json(
        outer={"shape": "polygon", "points": [[0, 0], [10, 10], [0, 10], [10, 0]]}
    )
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.png", _PNG, "image/png")},
        data={"spec": spec},
    )
    assert response.status_code == 400
    assert list(scratch.iterdir()) == []


def test_dxf_still_works_and_ignores_spec(client) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _dxf_bytes(), "application/octet-stream")},
        # A wildly different spec must not affect a vector upload.
        data={"spec": _spec_json(units="in", outer={"shape": "rectangle",
                                                    "width": 2, "height": 3})},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_format"] == "dxf"
    assert np.allclose(body["output_bbox_mm"], [10, 10, 10], atol=0.01)

"""Raster uploads can trace the real drawing outline instead of a spec polygon."""

from __future__ import annotations

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

CONVERT_URL = "/api/v1/conversion/convert"


def traced_image() -> bytes:
    image = Image.new("L", (400, 300), 255)
    draw = ImageDraw.Draw(image)
    draw.polygon([(40, 40), (360, 40), (360, 260), (40, 260)], outline=0, width=3)
    draw.ellipse((120, 90, 200, 170), outline=0, width=3)
    import io
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_trace_raster_from_pixels(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("drawing.png", traced_image(), "image/png")},
        data={
            "trace": "true",
            "width_mm": "100",
            "height_mm": "60",
            "depth_mm": "8",
            "name": "Traced",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_format"] == "png"
    assert body["output_bbox_mm"] == [100.0, 60.0, 8.0]
    assert body["watertight"] is True
    assert body["hole_count"] >= 1


def test_trace_with_crop_box(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("drawing.png", traced_image(), "image/png")},
        data={
            "trace": "true",
            "width_mm": "100",
            "height_mm": "60",
            "depth_mm": "8",
            "crop_x": "10",
            "crop_y": "10",
            "crop_w": "80",
            "crop_h": "80",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["output_bbox_mm"] == [100.0, 60.0, 8.0]


def test_trace_preview_returns_editable_outline(client: TestClient) -> None:
    response = client.post(
        "/api/v1/conversion/trace",
        files={"file": ("drawing.png", traced_image(), "image/png")},
        data={"width_mm": "100", "height_mm": "60"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["outer"]) >= 3
    assert len(body["holes"]) >= 1


def test_trace_with_erase_boxes(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("drawing.png", traced_image(), "image/png")},
        data={
            "trace": "true",
            "width_mm": "100",
            "height_mm": "60",
            "depth_mm": "8",
            "erase_boxes": "[[0, 0, 10, 10]]",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["watertight"] is True


def test_trace_requires_scale(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("drawing.png", traced_image(), "image/png")},
        data={"trace": "true", "depth_mm": "8"},
    )
    assert response.status_code == 400
    assert "width_mm" in response.json()["detail"]


def test_trace_auto_scale_needs_no_dimensions(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("drawing.png", traced_image(), "image/png")},
        data={"trace": "true", "auto_scale": "true", "depth_mm": "8"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["output_bbox_mm"][2] == 8.0
    assert body["watertight"] is True
    assert any("Approximate scale" in warning for warning in body["warnings"])
    assert set(body["artifacts_base64"]) == {"obj", "glb", "stl"}

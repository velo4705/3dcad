"""Enhanced tracer: handwritten backgrounds, small details, self-verification."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageDraw

from app.convert.raster_tracer import to_spec
from app.convert.tracer_v2 import adaptive_ink, trace_enhanced


def handwritten_sample() -> bytes:
    image = Image.new("L", (240, 180), 255)
    pixels = np.asarray(image, dtype=np.float32)
    # Ruled-paper background gradient plus faint horizontal rules.
    y = np.arange(180)[:, None]
    pixels[:] = 235 - y / 12
    for row in range(20, 180, 20):
        pixels[row:row + 1, :] -= 8
    image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    draw.polygon([(30, 30), (200, 30), (200, 140), (30, 140)], outline=70, width=2)
    draw.ellipse((70, 60, 100, 90), outline=70, width=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_adaptive_ink_removes_gradient_background() -> None:
    image = Image.open(io.BytesIO(handwritten_sample())).convert("L")
    gray = np.asarray(image, dtype=np.float32) / 255
    mask = adaptive_ink(gray, window=31, delta=0.07)
    assert 0 < int(mask.sum()) < mask.size * 0.2


def test_trace_enhanced_handwritten_and_progress() -> None:
    path = "/tmp/opencode/handwritten_v2.png"
    with open(path, "wb") as handle:
        handle.write(handwritten_sample())
    stages: list[str] = []
    traced, meta = trace_enhanced(
        path, on_progress=lambda stage, _percent, _message: stages.append(stage)
    )
    spec = to_spec(traced, 8.0, "handwritten")
    assert len(spec["outer"]["points"]) >= 3
    assert meta["iou"] > 0.3
    assert stages == ["preprocess", "trace", "trace", "trace", "verify", "done"]


def test_trace_enhanced_keeps_small_details() -> None:
    image = Image.new("L", (200, 200), 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 180, 180), outline=0, width=2)
    draw.ellipse((90, 90, 105, 105), outline=0, width=2)
    path = "/tmp/opencode/details_v2.png"
    image.save(path)
    traced, _ = trace_enhanced(path)
    assert len(traced.holes_mm) >= 1

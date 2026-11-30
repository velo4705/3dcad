"""Enhanced local tracing for handwritten and detail-rich drawings.

Three upgrades over the basic tracer:

* local adaptive thresholding removes uneven, ruled or photographed backgrounds
  without discarding faint pencil strokes;
* detail-preserving thresholds keep tiny enclosed regions and small holes;
* a deterministic self-verification loop rasterises what it produced, compares
  it with the extracted ink mask (IoU) and keeps the best variant.

No ML training is involved: this is inference-time feedback, so it stays
deterministic and runs inside the existing Vercel bundle.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.convert.raster_tracer import (
    TracedDrawing,
    _components,
    _flood_exterior,
    trace_mask,
)

ProgressCallback = Callable[[str, int, str], None]


def _no_progress(_stage: str, _percent: int, _message: str) -> None:
    return None


def adaptive_ink(gray: np.ndarray, window: int = 31, delta: float = 0.07) -> np.ndarray:
    """Sauvola-style local threshold using integral images (no SciPy needed)."""
    height, width = gray.shape
    radius = max(4, window // 2)
    integral = np.pad(gray, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    ys, xs = np.mgrid[0:height, 0:width]
    y0 = np.maximum(ys - radius, 0)
    y1 = np.minimum(ys + radius + 1, height)
    x0 = np.maximum(xs - radius, 0)
    x1 = np.minimum(xs + radius + 1, width)
    total = integral[y1, x1] - integral[y0, x1] - integral[y1, x0] + integral[y0, x0]
    count = np.maximum((y1 - y0) * (x1 - x0), 1)
    local_mean = total / count
    threshold = np.clip(local_mean - delta, 0.03, 0.92)
    return gray < threshold


def clean_ink(mask: np.ndarray, minimum_component: int = 12) -> np.ndarray:
    """Remove isolated specks while keeping fine strokes."""
    result = np.zeros_like(mask, dtype=bool)
    for component in _components(mask):
        if int(component.sum()) >= minimum_component:
            result |= component
    return result


def filled_interior(ink: np.ndarray) -> np.ndarray:
    """Enclosed material area implied by an ink mask (strokes become solids)."""
    white = ~ink
    interior = np.zeros_like(ink, dtype=bool)
    for region in _components(white & ~_flood_exterior(white)):
        interior |= region
    return np.array(
        Image.fromarray(interior.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(3))
    ) > 127


def _mask_iou(target: np.ndarray, candidate: np.ndarray) -> float:
    union = int(np.logical_or(target, candidate).sum())
    if union == 0:
        return 0.0
    return float(np.logical_and(target, candidate).sum()) / union


def _rasterize(traced: TracedDrawing, shape: tuple[int, int]) -> np.ndarray:
    """Rebuild the traced polygon in pixel space so it can be compared."""
    x, y, pixel_w, pixel_h = traced.pixel_bbox
    # Derive scale from the bbox span instead of adjacent points.
    xs = [point[0] for point in traced.outer_mm]
    ys = [point[1] for point in traced.outer_mm]
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    factor_x = pixel_w / span_x if span_x > 0 else 1.0
    factor_y = pixel_h / span_y if span_y > 0 else 1.0

    def to_pixel(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [
            (x + (px - min(xs)) * factor_x, y + pixel_h - (py - min(ys)) * factor_y)
            for px, py in points
        ]

    image = Image.new("L", (shape[1], shape[0]), 0)
    draw = ImageDraw.Draw(image)
    outer = to_pixel(traced.outer_mm)
    if len(outer) >= 3:
        draw.polygon(outer, fill=255)
    for hole in traced.holes_mm:
        points = to_pixel(hole)
        if len(points) >= 3:
            draw.polygon(points, fill=0)
    return np.array(image) > 127


def trace_enhanced(
    image_path: str,
    width_mm: float | None = None,
    height_mm: float | None = None,
    *,
    on_progress: ProgressCallback = _no_progress,
    detail: str = "balanced",
) -> tuple[TracedDrawing, dict]:
    """Trace a drawing with adaptive preprocessing and self-verification."""
    with Image.open(image_path) as image:
        gray = np.asarray(image.convert("L"), dtype=np.float32) / 255.0

    on_progress("preprocess", 5, "Estimating the local background")
    variants: list[tuple[int, float, int]] = (
        [(31, 0.07, 3), (21, 0.05, 3), (45, 0.10, 3)]
        if detail == "balanced"
        else [(15, 0.04, 3), (31, 0.07, 3), (61, 0.12, 5)]
    )
    reference = filled_interior(clean_ink(adaptive_ink(gray, 31, 0.07)))
    best: tuple[float, TracedDrawing, dict] | None = None
    failures: list[str] = []

    for index, (window, delta, close_size) in enumerate(variants):
        percent = 10 + int(70 * index / len(variants))
        on_progress("trace", percent, f"Tracing candidate {index + 1}/{len(variants)}")
        try:
            ink = clean_ink(adaptive_ink(gray, window, delta))
            closed = np.array(
                Image.fromarray(ink.astype(np.uint8) * 255).filter(
                    ImageFilter.MaxFilter(close_size)
                ).filter(ImageFilter.MinFilter(close_size))
            ) > 127
            traced = trace_mask(
                closed,
                width_mm,
                height_mm,
                region_min_ratio=0.001,
                min_hole_pixels=8,
                min_hole_area=20.0,
            )
            score = _mask_iou(reference, _rasterize(traced, gray.shape))
            candidate = (score, traced, {"window": window, "delta": delta})
            if best is None or score > best[0]:
                best = candidate
        except (ValueError, TypeError, IndexError) as exc:
            failures.append(f"{window}/{delta}: {exc}")

    if best is None:
        raise ValueError("no trace variant produced a usable outline: " + "; ".join(failures))

    score, traced, chosen = best
    on_progress("verify", 85, f"Best outline matched {score:.0%} of the ink")
    on_progress("done", 100, "Outline ready")
    return traced, {
        "iou": round(score, 4),
        "variant": chosen,
        "variants_tried": len(variants),
        "failures": failures,
    }


__all__ = ["adaptive_ink", "clean_ink", "trace_enhanced"]

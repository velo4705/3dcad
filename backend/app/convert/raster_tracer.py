"""Trace a real 2D engineering drawing from raster pixels into a measured spec.

AI supplies the overall dimensions (scale); OpenCV supplies the actual geometry.
No per-drawing polygon is hardcoded. The part outline is the largest depth-1
contour; its direct children are holes.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image
from shapely.geometry import MultiPolygon, Polygon
from shapely.validation import make_valid


@dataclass
class TracedDrawing:
    outer_mm: list[tuple[float, float]]
    holes_mm: list[list[tuple[float, float]]]
    pixel_bbox: tuple[int, int, int, int]
    units: str


def _depths(hierarchy: np.ndarray) -> list[int]:
    result = []
    parents = hierarchy[0][:, 3]
    for index in range(len(parents)):
        depth = 0
        parent = parents[index]
        while parent != -1:
            depth += 1
            parent = parents[parent]
        result.append(depth)
    return result


def trace_raster(
    image_path: str,
    width_mm: float,
    height_mm: float,
    units: str = "mm",
    epsilon: float = 0.004,
    min_hole_area_ratio: float = 0.002,
) -> TracedDrawing:
    image = Image.open(image_path).convert("L")
    gray = np.array(image)
    _, dark = cv2.threshold(gray, 185, 255, cv2.THRESH_BINARY_INV)
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    white = cv2.bitwise_not(dark).astype(np.uint8)

    # Flood the exterior; everything left white is enclosed by drawing lines.
    mask = np.zeros((white.shape[0] + 2, white.shape[1] + 2), np.uint8)
    cv2.floodFill(white, mask, (0, 0), 128)
    enclosed = np.where(white == 255, 255, 0).astype(np.uint8)
    regions, _ = cv2.findContours(enclosed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not regions:
        raise ValueError("no enclosed part region found in drawing")

    areas = [cv2.contourArea(region) for region in regions]
    max_area = max(areas)
    interior = np.zeros_like(enclosed)
    for region, area in zip(regions, areas, strict=False):
        if area >= max_area * 0.02:
            cv2.drawContours(interior, [region], -1, 255, thickness=cv2.FILLED)

    outlines, _ = cv2.findContours(interior, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not outlines:
        raise ValueError("could not trace the part outline")
    outer = max(outlines, key=cv2.contourArea)
    x, y, pixel_w, pixel_h = cv2.boundingRect(outer)
    if pixel_w < 10 or pixel_h < 10:
        raise ValueError("part outline is too small to trace")

    scale_x = width_mm / pixel_w
    scale_y = height_mm / pixel_h

    def to_mm(contour: np.ndarray) -> list[tuple[float, float]]:
        perimeter = cv2.arcLength(contour, True)
        simplified = cv2.approxPolyDP(contour, epsilon * perimeter, True).reshape(-1, 2)
        points = []
        for px, py in simplified:
            mx = (float(px) - x) * scale_x
            my = (float(y + pixel_h) - float(py)) * scale_y
            points.append((round(mx, 3), round(my, 3)))
        return points

    def repair(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        if len(points) < 3:
            return points
        geometry = make_valid(Polygon(points))
        if isinstance(geometry, MultiPolygon):
            geometry = max(geometry.geoms, key=lambda item: item.area)
        elif hasattr(geometry, "geoms"):
            polygons = [item for item in geometry.geoms if isinstance(item, Polygon)]
            if not polygons:
                return points
            geometry = max(polygons, key=lambda item: item.area)
        if not isinstance(geometry, Polygon) or geometry.is_empty:
            return points
        return [(round(x, 3), round(y, 3)) for x, y in geometry.exterior.coords[:-1]]

    outer_points = repair(to_mm(outer))
    hole_points = []
    hole_mask = cv2.bitwise_and(dark, interior)
    hole_contours, _ = cv2.findContours(hole_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for contour in hole_contours:
        area = cv2.contourArea(contour)
        if area < max_area * min_hole_area_ratio:
            continue
        hole = repair(to_mm(contour))
        if len(hole) >= 3:
            hole_points.append(hole)

    if len(outer_points) < 3:
        raise ValueError("traced outline has too few points")

    # Simplification can shave a fraction off the extremes. Normalize the whole
    # traced geometry so the exported bbox is exactly the AI-read size.
    xs = [point[0] for point in outer_points]
    ys = [point[1] for point in outer_points]
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    if span_x <= 0 or span_y <= 0:
        raise ValueError("traced outline has no measurable extent")
    factor_x, factor_y = width_mm / span_x, height_mm / span_y

    def normalize(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(
            round((px - min(xs)) * factor_x, 3),
            round((py - min(ys)) * factor_y, 3),
        ) for px, py in points]

    outer_points = normalize(outer_points)
    hole_points = [normalize(hole) for hole in hole_points]

    # Final cleanup: keep only valid holes that actually sit inside the part.
    shell = Polygon(outer_points)
    if not shell.is_valid:
        shell = shell.buffer(0)
    if isinstance(shell, MultiPolygon):
        shell = max(shell.geoms, key=lambda item: item.area)
    if not isinstance(shell, Polygon) or shell.is_empty:
        raise ValueError("traced outline is degenerate")
    outer_points = [(round(x, 3), round(y, 3)) for x, y in shell.exterior.coords[:-1]]

    cleaned_holes = []
    for hole in hole_points:
        polygon = Polygon(hole)
        if polygon.is_empty or polygon.area <= 0:
            continue
        if not polygon.is_valid:
            polygon = polygon.buffer(0)
        if isinstance(polygon, MultiPolygon):
            polygon = max(polygon.geoms, key=lambda item: item.area)
        if not isinstance(polygon, Polygon) or polygon.area <= 0:
            continue
        if shell.contains(polygon.representative_point()):
            cleaned_holes.append([
                (round(x, 3), round(y, 3)) for x, y in polygon.exterior.coords[:-1]
            ])
    hole_points = cleaned_holes

    return TracedDrawing(
        outer_mm=outer_points,
        holes_mm=hole_points,
        pixel_bbox=(x, y, pixel_w, pixel_h),
        units=units,
    )


def to_spec(traced: TracedDrawing, depth_mm: float, name: str) -> dict:
    return {
        "units": "mm",
        "outer": {"shape": "polygon", "points": [list(p) for p in traced.outer_mm]},
        "holes": [{"shape": "polygon", "points": [list(p) for p in hole]}
                  for hole in traced.holes_mm],
        "operation": "extrude",
        "depth_mm": depth_mm,
        "name": name,
    }

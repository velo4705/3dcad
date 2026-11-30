"""Trace a real 2D engineering drawing from raster pixels into a measured spec.

The scale comes from dimensions supplied by the caller; the geometry comes from
the image itself. Only Pillow, NumPy and Shapely are used, so the Vercel bundle
stays well under the Lambda size limit.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import Polygon
from shapely.validation import make_valid

# Moore neighbourhood in clockwise order, starting at north.
_NEIGHBOURS = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
_4_NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass
class TracedDrawing:
    outer_mm: list[tuple[float, float]]
    holes_mm: list[list[tuple[float, float]]]
    pixel_bbox: tuple[int, int, int, int]
    units: str


def _threshold_and_close(image: Image.Image) -> np.ndarray:
    gray = np.array(image.convert("L"))
    binary = Image.fromarray(np.where(gray < 185, 255, 0).astype(np.uint8))
    closed = binary.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    return np.array(closed) > 127


def _close_mask(mask: np.ndarray, size: int = 3) -> np.ndarray:
    """Bridge thin dark drafting lines between enclosed part regions."""
    image = Image.fromarray(mask.astype(np.uint8) * 255)
    closed = image.filter(ImageFilter.MaxFilter(size)).filter(ImageFilter.MinFilter(size))
    return np.array(closed) > 127


def _filled_outline(shape: tuple[int, int], contour: list[tuple[int, int]]) -> np.ndarray:
    """Rasterize a closed pixel contour into a filled boolean mask."""
    image = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(image).polygon(contour, fill=255)
    return np.array(image) > 127


def _flood_exterior(white: np.ndarray) -> np.ndarray:
    """Mark white pixels connected to the image border."""
    height, width = white.shape
    exterior = np.zeros_like(white, dtype=bool)
    queue: deque[tuple[int, int]] = deque()

    def push(x: int, y: int) -> None:
        if white[y, x] and not exterior[y, x]:
            exterior[y, x] = True
            queue.append((x, y))

    for x in range(width):
        push(x, 0)
        push(x, height - 1)
    for y in range(height):
        push(0, y)
        push(width - 1, y)

    while queue:
        x, y = queue.popleft()
        for dx, dy in _4_NEIGHBOURS:
            nx, ny = x + dx, y + dy
            if 0 <= nx < width and 0 <= ny < height:
                push(nx, ny)
    return exterior


def _components(mask: np.ndarray) -> list[np.ndarray]:
    """Connected components of a boolean mask, 4-connected."""
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    components: list[np.ndarray] = []
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys, xs, strict=True):
        if seen[y0, x0]:
            continue
        component = np.zeros_like(mask, dtype=bool)
        queue = deque([(int(x0), int(y0))])
        seen[y0, x0] = True
        while queue:
            x, y = queue.popleft()
            component[y, x] = True
            for dx, dy in _4_NEIGHBOURS:
                nx, ny = x + dx, y + dy
                if 0 <= nx < width and 0 <= ny < height and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    queue.append((nx, ny))
        components.append(component)
    return components


def _trace_boundary(mask: np.ndarray) -> list[tuple[int, int]]:
    """Moore-neighbour boundary trace of a single 4-connected region."""
    height, width = mask.shape
    start: tuple[int, int] | None = None
    back_index = 0
    first_backtrack: tuple[int, int] | None = None

    for y in range(height):
        for x in range(width):
            if not mask[y, x]:
                continue
            for index, (dx, dy) in enumerate(_NEIGHBOURS):
                nx, ny = x + dx, y + dy
                if 0 <= nx < width and 0 <= ny < height and not mask[ny, nx]:
                    start = (x, y)
                    back_index = index
                    first_backtrack = (nx, ny)
                    break
            if start is not None:
                break
        if start is not None:
            break

    if start is None or first_backtrack is None:
        return []

    contour: list[tuple[int, int]] = []
    current = start
    index = back_index
    limit = min(4 * width * height + 32, 8 * int(mask.sum()) + 64)

    for _ in range(limit):
        contour.append(current)
        index = (index + 1) % 8
        moved = False
        for step in range(8):
            candidate_index = (index + step) % 8
            dx, dy = _NEIGHBOURS[candidate_index]
            nx, ny = current[0] + dx, current[1] + dy
            if 0 <= nx < width and 0 <= ny < height and mask[ny, nx]:
                current = (nx, ny)
                index = (candidate_index + 4) % 8
                moved = True
                break
        if not moved:
            break
        if current == start and len(contour) > 2:
            break
    return contour


def _area(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    total = 0.0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _bbox(points: list[tuple[int, int]]) -> tuple[int, int, int, int]:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def _largest_polygon(geometry: object) -> Polygon | None:
    if isinstance(geometry, Polygon):
        return geometry if not geometry.is_empty else None
    if hasattr(geometry, "geoms"):
        polygons = [item for item in geometry.geoms if isinstance(item, Polygon) and not item.is_empty]
        if polygons:
            return max(polygons, key=lambda item: item.area)
    return None


def _rdp(points: list[tuple[float, float]], epsilon: float) -> list[tuple[float, float]]:
    """Ramer-Douglas-Peucker simplification for a closed ring."""
    if len(points) < 4:
        return points
    pts = points[:-1] if points[0] == points[-1] else list(points)
    count = len(pts)
    keep = [False] * count
    keep[0] = keep[count - 1] = True
    stack = [(0, count - 1)]
    while stack:
        first, last = stack.pop()
        ax, ay = pts[first]
        bx, by = pts[last]
        dx, dy = bx - ax, by - ay
        denominator = math.hypot(dx, dy)
        max_distance = -1.0
        farthest = first
        for index in range(first + 1, last):
            px, py = pts[index]
            if denominator:
                distance = abs(dy * px - dx * py + bx * ay - by * ax) / denominator
            else:
                distance = math.hypot(px - ax, py - ay)
            if distance > max_distance:
                max_distance, farthest = distance, index
        if max_distance > epsilon:
            keep[farthest] = True
            stack.append((first, farthest))
            stack.append((farthest, last))
    return [pts[index] for index in range(count) if keep[index]]


def _cap_points(
    points: list[tuple[float, float]], epsilon: float, limit: int = 1000
) -> list[tuple[float, float]]:
    """Bound polygon size before Shapely repair, which is superlinear."""
    # A single RDP pass preserves the silhouette. Escalating the tolerance to
    # hit a point cap collapses curves into a hexagon, so don't do that.
    return _rdp(points, epsilon)


def _smooth(points: list[tuple[float, float]], iterations: int = 2) -> list[tuple[float, float]]:
    """Gently round pixel-stair corners without erasing real geometry."""
    result = list(points)
    for _ in range(iterations):
        count = len(result)
        if count < 4:
            break
        result = [
            (
                0.5 * result[index][0]
                + 0.25 * result[index - 1][0]
                + 0.25 * result[(index + 1) % count][0],
                0.5 * result[index][1]
                + 0.25 * result[index - 1][1]
                + 0.25 * result[(index + 1) % count][1],
            )
            for index in range(count)
        ]
    return result


def _clean_polygon(points: list[tuple[float, float]], epsilon: float) -> list[tuple[float, float]]:
    if len(points) < 3:
        return points
    # The Moore-neighbour contour is already a clean, simple ring. RDP tends
    # to cut across short step edges, so keep the raw pixel contour.
    geometry = make_valid(Polygon(points))
    polygon = _largest_polygon(geometry)
    if polygon is None:
        return points
    return [(round(x, 3), round(y, 3)) for x, y in polygon.exterior.coords[:-1]]


def trace_mask(
    mask: np.ndarray,
    width_mm: float | None,
    height_mm: float | None,
    units: str = "mm",
    epsilon: float = 0.004,
    min_hole_area_ratio: float = 0.0004,
    holes_are_background: bool = False,
    region_min_ratio: float = 0.02,
    min_hole_pixels: int = 50,
    min_hole_area: float = 300.0,
) -> TracedDrawing:
    """Convert a boolean part mask into a measured polygon drawing."""
    dark = mask
    white = ~dark

    # Flood the exterior; everything left white is enclosed by drawing lines.
    interior = np.zeros_like(dark, dtype=bool)
    regions = _components(white & ~_flood_exterior(white))
    if not regions:
        raise ValueError("no enclosed part region found in drawing")

    region_contours = [_trace_boundary(region) for region in regions]
    region_areas = [_area(contour) for contour in region_contours]
    max_area = max(region_areas)
    for region, area in zip(regions, region_areas, strict=True):
        if area >= max_area * region_min_ratio:
            interior |= region

    # Bridge the thin interior drafting lines so the whole part is one outline.
    interior = _close_mask(interior)
    outlines = _components(interior)
    if not outlines:
        raise ValueError("could not trace the part outline")
    outline_contours = [_trace_boundary(outline) for outline in outlines]
    outer = max(outline_contours, key=_area)
    x, y, pixel_w, pixel_h = _bbox(outer)
    if pixel_w < 10 or pixel_h < 10:
        raise ValueError("part outline is too small to trace")

    # With no supplied dimensions, 1 pixel of the traced outline = 1 mm.
    # This preserves the drawing's aspect ratio instead of stretching the
    # outline to fill the whole image canvas.
    target_width = width_mm if width_mm is not None else float(pixel_w)
    target_height = height_mm if height_mm is not None else float(pixel_h)
    scale_x = target_width / pixel_w
    scale_y = target_height / pixel_h

    def to_mm(contour: list[tuple[int, int]]) -> list[tuple[float, float]]:
        points = [
            ((float(px) - x) * scale_x, (float(y + pixel_h) - float(py)) * scale_y)
            for px, py in contour
        ]
        if len(points) < 3:
            return points
        # A pixel-boundary staircase makes perimeter-relative epsilon huge.
        # Use a fixed ~1.5 px tolerance so curves keep their shape.
        tolerance = max(0.2, min(scale_x, scale_y) * epsilon * 125)
        return _smooth(_clean_polygon(points, tolerance))

    outer_points = to_mm(outer)
    hole_points: list[list[tuple[float, float]]] = []
    outer_filled = _filled_outline(dark.shape, outer)
    eroded = np.array(
        Image.fromarray(outer_filled.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(5))
    ) > 127
    hole_mask = (~dark if holes_are_background else dark) & eroded
    minimum_hole_area = min_hole_area
    for component in _components(hole_mask):
        if int(component.sum()) < min_hole_pixels:
            continue
        contour = _trace_boundary(component)
        area = _area([(float(px), float(py)) for px, py in contour])
        if area < minimum_hole_area:
            continue
        hole = to_mm(contour)
        if len(hole) >= 3:
            hole_points.append(hole)

    if len(outer_points) < 3:
        raise ValueError("traced outline has too few points")

    # Simplification can shave a fraction off the extremes. Normalize the whole
    # traced geometry so the exported bbox is exactly the supplied size.
    xs = [point[0] for point in outer_points]
    ys = [point[1] for point in outer_points]
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    if span_x <= 0 or span_y <= 0:
        raise ValueError("traced outline has no measurable extent")
    factor_x, factor_y = target_width / span_x, target_height / span_y

    def normalize(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(
            round((px - min(xs)) * factor_x, 3),
            round((py - min(ys)) * factor_y, 3),
        ) for px, py in points]

    outer_points = normalize(outer_points)
    hole_points = [normalize(hole) for hole in hole_points]

    # Final cleanup: keep only valid holes that actually sit inside the part.
    shell = make_valid(Polygon(outer_points))
    shell = _largest_polygon(shell)
    if shell is None:
        raise ValueError("traced outline is degenerate")
    outer_points = [(round(x, 3), round(y, 3)) for x, y in shell.exterior.coords[:-1]]

    cleaned_holes = []
    for hole in hole_points:
        polygon = _largest_polygon(make_valid(Polygon(hole)))
        if polygon is None or polygon.area <= 0:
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


def trace_raster(
    image_path: str,
    width_mm: float | None,
    height_mm: float | None,
    units: str = "mm",
    epsilon: float = 0.004,
    min_hole_area_ratio: float = 0.0004,
) -> TracedDrawing:
    """Threshold a raster image and trace its structural outline."""
    dark = _threshold_and_close(Image.open(image_path))
    return trace_mask(
        dark, width_mm, height_mm, units, epsilon, min_hole_area_ratio
    )


def to_spec(
    traced: TracedDrawing,
    depth_mm: float,
    name: str,
    *,
    operation: str = "extrude",
    smooth_curve: bool = False,
) -> dict:
    outer = traced.outer_mm
    if smooth_curve and len(outer) >= 4:
        from app.convert.curve_fit import chaikin

        outer = chaikin(outer, iterations=2)
    if operation == "revolve":
        from app.convert.curve_fit import revolution_profile

        outer = revolution_profile(outer)
    return {
        "units": "mm",
        "outer": {"shape": "polygon", "points": [list(p) for p in outer]},
        "holes": [{"shape": "polygon", "points": [list(p) for p in hole]}
                  for hole in traced.holes_mm],
        "operation": operation,
        "depth_mm": depth_mm,
        "name": name,
    }

"""Remove holes that cannot form a valid manifold solid.

Vision tracers can produce a hole loop that touches the outer outline or
another hole. The extruder correctly rejects those profiles, so drop the
offending holes up front and record why.
"""

from __future__ import annotations

import math

from shapely.geometry import Polygon
from shapely.validation import make_valid


def _largest_polygon(geometry: object) -> Polygon | None:
    if isinstance(geometry, Polygon):
        return geometry if not geometry.is_empty else None
    if hasattr(geometry, "geoms"):
        polygons = [item for item in geometry.geoms if isinstance(item, Polygon) and not item.is_empty]
        if polygons:
            return max(polygons, key=lambda item: item.area)
    return None


def _circle(cx: float, cy: float, radius: float) -> Polygon:
    return Polygon([
        (cx + radius * math.cos(2 * math.pi * i / 128),
         cy + radius * math.sin(2 * math.pi * i / 128))
        for i in range(128)
    ])


def _to_polygon(item: dict) -> Polygon | None:
    if item.get("shape") == "polygon":
        points = item.get("points") or []
        if len(points) < 3:
            return None
        geometry = make_valid(Polygon([tuple(map(float, point)) for point in points]))
    else:
        geometry = _circle(
            float(item.get("x", 0)), float(item.get("y", 0)), float(item["diameter"]) / 2
        )
    polygon = _largest_polygon(geometry)
    if polygon is None or polygon.area <= 0:
        return None
    return polygon if polygon.is_valid else _largest_polygon(polygon.buffer(0))


def _remove_spikes(points: list[tuple[float, float]]) -> tuple[list[tuple[float, float]], int]:
    """Drop vertices that form a thin out-and-back spike (annotation artifacts)."""
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 5:
        return pts, 0
    xs = [point[0] for point in pts]
    ys = [point[1] for point in pts]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    reference = span * span
    removed = 0
    changed = True
    while changed and len(pts) > 4 and removed < 8:
        changed = False
        for index in range(len(pts)):
            previous = pts[index - 1]
            current = pts[index]
            following = pts[(index + 1) % len(pts)]
            v1 = (current[0] - previous[0], current[1] - previous[1])
            v2 = (following[0] - current[0], following[1] - current[1])
            length1 = math.hypot(*v1)
            length2 = math.hypot(*v2)
            if length1 < span * 0.02 or length2 < span * 0.02:
                continue
            cross = abs(v1[0] * v2[1] - v1[1] * v2[0])
            dot = v1[0] * v2[0] + v1[1] * v2[1]
            if dot < -0.3 * length1 * length2 and cross < reference * 0.02:
                del pts[index]
                removed += 1
                changed = True
                break
    return pts, removed


def clean_invalid_holes(spec: dict) -> list[str]:
    """Repair the outline and drop holes that would break manifold extrusion."""
    outer = spec.get("outer") or {}
    shape = outer.get("shape")
    if shape == "profile":
        return []

    warnings: list[str] = []
    if shape == "polygon":
        original = [tuple(map(float, point)) for point in outer["points"]]
        repaired = _largest_polygon(make_valid(Polygon(original)))
        if repaired is not None and not Polygon(original).equals(repaired):
            original = list(repaired.exterior.coords[:-1])
            warnings.append("Repaired a self-intersecting outer outline.")
        cleaned, spikes = _remove_spikes(original)
        if spikes:
            original = cleaned
            warnings.append(f"Removed {spikes} spike vertex/vertices from the outer outline.")
        outer["points"] = [[round(x, 3), round(y, 3)] for x, y in original]

    if shape == "rectangle":
        shell = Polygon([
            (0, 0), (float(outer["width"]), 0),
            (float(outer["width"]), float(outer["height"])), (0, float(outer["height"])),
        ])
    elif shape == "circle":
        cx, cy = outer.get("center", [0, 0])
        shell = _circle(float(cx), float(cy), float(outer["diameter"]) / 2)
    else:
        shell = _to_polygon({"shape": "polygon", "points": outer.get("points", [])})

    if shell is None or shell.is_empty:
        return []

    repaired_holes = 0
    spike_vertices = 0
    for hole in spec.get("holes", []):
        if hole.get("shape") != "polygon":
            continue
        original = [tuple(map(float, point)) for point in hole["points"]]
        repaired = _to_polygon(hole)
        if repaired is not None and not Polygon(original).equals(repaired):
            original = list(repaired.exterior.coords[:-1])
            repaired_holes += 1
        original, spikes = _remove_spikes(original)
        spike_vertices += spikes
        hole["points"] = [[round(x, 3), round(y, 3)] for x, y in original]
    if repaired_holes:
        warnings.append(f"Repaired {repaired_holes} self-intersecting hole outline(s).")
    if spike_vertices:
        warnings.append(f"Removed {spike_vertices} spike vertex/vertices from hole outlines.")

    kept: list[Polygon] = []
    kept_holes: list[dict] = []
    reasons: list[str] = []
    annotation_holes = 0
    for hole in spec.get("holes", []):
        polygon = _to_polygon(hole)
        reason = None
        if polygon is None:
            reason = "degenerate"
        else:
            if polygon.length > 0 and hole.get("shape") != "circle":
                circularity = 4 * math.pi * polygon.area / (polygon.length ** 2)
                if circularity < 0.35:
                    annotation_holes += 1
                    reason = "annotation-like"
            if reason is None and not shell.covers(polygon.representative_point()):
                reason = "outside the outer profile"
            elif reason is None and shell.exterior.intersects(polygon.exterior):
                reason = "touches the outer profile"
            elif reason is None and any(
                existing.exterior.intersects(polygon.exterior) for existing in kept
            ):
                reason = "touches another hole"
        if reason:
            reasons.append(reason)
            continue
        kept.append(polygon)
        kept_holes.append(hole)

    if annotation_holes:
        warnings.append(f"Ignored {annotation_holes} annotation-like hole region(s).")
    if not reasons:
        return warnings

    spec["holes"] = kept_holes
    detail = ", ".join(sorted(set(reasons)))
    return [
        *warnings,
        f"Dropped {len(reasons)} hole(s) that were {detail}; "
        "the solid would have been non-manifold.",
    ]


__all__ = ["clean_invalid_holes"]

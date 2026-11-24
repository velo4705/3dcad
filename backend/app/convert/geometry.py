"""Shared geometry primitives for vector-to-solid conversion.

Readers (``dxf_reader`` / ``svg_reader``) produce :class:`ParsedDrawing` values
with all coordinates already converted to millimetres. This module joins loose
edges into closed outlines, builds solids with trimesh/shapely, and reports
verifiable measurements (bbox, volume, watertightness).

No DXF/SVG specifics live here, and no file I/O happens here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import trimesh
from shapely.geometry import Polygon
from shapely.validation import explain_validity

MAX_DEPTH_MM = 1_000_000.0  # 1 km — generous for drawings, prevents absurd meshes


class ConversionError(ValueError):
    """Raised when a drawing cannot be turned into a trustworthy solid."""


@dataclass
class Profile:
    """One 2D outline, in millimetres. ``closed`` means the ends connect."""

    points: list[tuple[float, float]]
    closed: bool = False
    source: str = ""


@dataclass
class ParsedDrawing:
    """Reader-agnostic output of a vector parser."""

    profiles: list[Profile]
    scale: float = 1.0
    source_units: str = "mm"
    declared_dimensions_mm: list[float] = field(default_factory=list)
    features_mm: list[float] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _same_point(a: tuple[float, float], b: tuple[float, float], tol: float) -> bool:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 <= tol * tol


def chain_open_edges(
    edges: list[Profile], tol_mm: float = 1e-3
) -> tuple[list[Profile], list[Profile]]:
    """Join open edges (LINE/ARC/open polylines) into closed loops where possible.

    Returns ``(closed_profiles, unchained_open_edges)``. Endpoints are matched
    within ``tol_mm``; a chain is considered closed when its first and last
    points coincide and it has at least four points (a triangle plus the
    repeated closing point).
    """
    pool: list[list[tuple[float, float]]] = [
        [(float(x), float(y)) for x, y in edge.points]
        for edge in edges
        if not edge.closed and len(edge.points) >= 2
    ]
    closed: list[Profile] = []
    open_leftovers: list[Profile] = []

    while pool:
        chain = pool.pop(0)
        grew = True
        while grew:
            grew = False
            for i in range(len(pool)):
                other = pool[i]
                if _same_point(chain[-1], other[0], tol_mm):
                    chain.extend(other[1:])
                    pool.pop(i)
                    grew = True
                    break
                if _same_point(chain[-1], other[-1], tol_mm):
                    chain.extend(list(reversed(other[:-1])))
                    pool.pop(i)
                    grew = True
                    break
                if _same_point(chain[0], other[-1], tol_mm):
                    chain = list(other[:-1]) + chain
                    pool.pop(i)
                    grew = True
                    break
                if _same_point(chain[0], other[0], tol_mm):
                    chain = list(reversed(other[1:])) + chain
                    pool.pop(i)
                    grew = True
                    break

        if len(chain) >= 4 and _same_point(chain[0], chain[-1], tol_mm):
            closed.append(Profile(chain[:-1], True, "chained/closed"))
        else:
            open_leftovers.append(Profile(chain, False, "unchained/open"))

    return closed, open_leftovers


def profiles_bbox_mm(profiles: list[Profile]) -> list[float]:
    """2D extents [width, height] of all closed profiles, in millimetres."""
    points = [point for profile in profiles for point in profile.points]
    if not points:
        return [0.0, 0.0]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return [
        round(float(max(xs) - min(xs)), 4),
        round(float(max(ys) - min(ys)), 4),
    ]


def _extrude(closed: list[Profile], depth_mm: float) -> trimesh.Trimesh:
    """Build an extrusion; largest outline is the shell, the rest are holes."""
    polygons: list[Polygon] = []
    for profile in closed:
        try:
            polygon = Polygon(profile.points)
        except Exception as exc:  # pragma: no cover - defensive against bad input
            raise ConversionError(f"invalid profile '{profile.source}': {exc}") from exc
        if not polygon.is_valid:
            raise ConversionError(
                f"invalid profile '{profile.source}': {explain_validity(polygon)}"
            )
        if polygon.area <= 0:
            raise ConversionError(f"profile '{profile.source}' has zero area")
        polygons.append(polygon)

    if not polygons:
        raise ConversionError("no closed profiles found in drawing")

    shell = max(polygons, key=lambda item: item.area)
    holes = [item for item in polygons if item is not shell]
    outside = [item for item in holes if not shell.contains(item)]
    if outside:
        raise ConversionError(
            f"drawing contains {len(outside) + 1} disjoint closed outlines; "
            "one solid needs a single outer profile with any holes inside it"
        )
    touching = [hole for hole in holes if shell.exterior.intersects(hole.exterior)]
    if touching:
        raise ConversionError(
            "invalid profile: a hole touches the outer profile; the solid would be non-manifold"
        )
    for first_index, first in enumerate(holes):
        if any(second.exterior.intersects(first.exterior) for second in holes[first_index + 1:]):
            raise ConversionError(
                "invalid profile: holes touch or overlap each other; the solid would be non-manifold"
            )
    try:
        polygon = Polygon(
            list(shell.exterior.coords),
            [list(hole.exterior.coords) for hole in holes],
        )
    except Exception as exc:
        raise ConversionError(f"could not assemble profile with holes: {exc}") from exc
    if not polygon.is_valid:
        raise ConversionError(f"invalid profile: {explain_validity(polygon)}")

    mesh = trimesh.creation.extrude_polygon(polygon, height=depth_mm, engine="manifold")
    if not mesh.is_watertight:
        raise ConversionError("extrusion produced a non-watertight solid")
    return mesh


def _revolve(closed: list[Profile]) -> trimesh.Trimesh:
    """Revolve the largest outline around Z (x=radius, y=axial distance).

    trimesh's revolve maps the profile's Y coordinates onto the model's Z axis,
    so a profile of height 70 mm yields a 70 mm extent on Z.
    """
    if not closed:
        raise ConversionError("no closed profile found for revolution")
    profile = max(closed, key=lambda item: abs(Polygon(item.points).area))
    points = [(float(x), float(y)) for x, y in profile.points]
    # Drop a repeated closing vertex if the source stored one explicitly.
    if len(points) > 2 and _same_point(points[0], points[-1], 1e-9):
        points = points[:-1]
    if len(points) < 3:
        raise ConversionError("revolution profile needs at least three points")

    # trimesh only closes a revolved surface when the profile is supplied as a
    # repeated (CCW) loop. An open linestring silently omits the inner wall,
    # producing a hollow solid with a badly wrong volume.
    closed_loop = np.asarray(points + [points[0]], dtype=float)
    mesh = trimesh.creation.revolve(closed_loop, sections=128)
    if mesh is None or len(mesh.faces) == 0 or not np.any(mesh.extents > 0):
        raise ConversionError("revolution produced an empty or zero-size solid")
    if not mesh.is_watertight:
        raise ConversionError("revolution produced a non-watertight solid")
    return mesh


def build_solid(
    profiles: list[Profile], operation: str, depth_mm: float
) -> trimesh.Trimesh:
    """Build and validate a solid from closed profiles.

    ``depth_mm`` is the extrusion height; for revolution it is only a sweep
    reference and does not change geometry.
    """
    if operation not in {"extrude", "revolve"}:
        raise ConversionError(f"unsupported operation '{operation}'")
    if not math.isfinite(depth_mm) or depth_mm <= 0:
        raise ConversionError("depth_mm must be a positive number")
    if depth_mm > MAX_DEPTH_MM:
        raise ConversionError(
            f"depth_mm must not exceed {MAX_DEPTH_MM:g} mm (1 km); "
            "this POC builds local drawing-scale solids"
        )

    closed = [p for p in profiles if p.closed and len(p.points) >= 3]
    if not closed:
        raise ConversionError("profile is not closed; cannot build a solid")

    return _extrude(closed, depth_mm) if operation == "extrude" else _revolve(closed)


def mesh_metrics(mesh: trimesh.Trimesh) -> dict[str, object]:
    """Measured, serialisable facts about the produced mesh."""
    extents = mesh.extents
    volume = abs(float(mesh.volume)) if np.isfinite(mesh.volume) else 0.0
    return {
        "output_bbox_mm": [round(float(v), 4) for v in extents],
        "vertex_count": int(len(mesh.vertices)),
        "face_count": int(len(mesh.faces)),
        "watertight": bool(mesh.is_watertight),
        "volume_mm3": round(volume, 4),
    }


def measurement_error_mm(
    declared: list[float],
    source_dimensions_mm: list[float],
    features_mm: list[float] | None = None,
) -> float | None:
    """Largest gap between declared drawing dimensions and measured features.

    A DIMENSION entity may describe an overall extent, a hole diameter or an
    edge length. Each declared value is matched to the closest measured feature:
    the drawing's 2D extents plus diameters, edge lengths and centre distances
    collected by the readers. Returns ``None`` when nothing is declared.
    """
    if not declared:
        return None
    candidates = [float(value) for value in source_dimensions_mm[:2]]
    if features_mm:
        candidates.extend(float(value) for value in features_mm)
    candidates = [value for value in candidates if math.isfinite(value) and value > 0]
    if not candidates:
        return None
    return round(
        max(min(abs(float(d) - candidate) for candidate in candidates) for d in declared),
        4,
    )

"""DXF reader backed by ezdxf.

Handles LWPOLYLINE, POLYLINE, CIRCLE, ARC, LINE (chained into closed loops when
possible) and DIMENSION. Units come from ``$INSUNITS`` unless an override is
supplied; every returned coordinate is in millimetres.
"""

from __future__ import annotations

import math
from pathlib import Path

import ezdxf

from app.convert.geometry import (
    ConversionError,
    ParsedDrawing,
    Profile,
    chain_open_edges,
)

# Standard DXF $INSUNITS codes -> millimetres per drawing unit.
MM_PER_UNIT: dict[int, float] = {
    0: 1.0,       # unitless -> assume mm
    1: 25.4,      # inches
    2: 304.8,     # feet
    3: 1609344.0,  # miles
    4: 1.0,       # millimetres
    5: 10.0,      # centimetres
    6: 1000.0,    # metres
    7: 1000000.0,  # kilometres
    8: 2.54e-5,   # microinches
    9: 0.0254,    # mils
    10: 914.4,    # yards
}

_UNIT_LABELS: dict[int, str] = {
    0: "unitless (assumed mm)",
    1: "in (converted to mm)",
    2: "ft (converted to mm)",
    3: "mi (converted to mm)",
    4: "mm",
    5: "cm (converted to mm)",
    6: "m (converted to mm)",
    7: "km (converted to mm)",
    8: "microinch (converted to mm)",
    9: "mil (converted to mm)",
    10: "yd (converted to mm)",
}

_OVERRIDE_CODES: dict[str, int] = {
    "mm": 4,
    "cm": 5,
    "m": 6,
    "in": 1,
    "inch": 1,
    "inches": 1,
    "ft": 2,
    "feet": 2,
}

CIRCLE_SEGMENTS = 1024  # <0.001 mm bbox error at diameter 140 mm
ARC_SEGMENTS = 128


def dxf_unit_scale(doc: ezdxf.Document, unit_override: str | None = None) -> tuple[float, str]:
    """Return ``(scale_to_mm, source_units_label)`` for a DXF document."""
    if unit_override:
        key = unit_override.strip().lower()
        code = _OVERRIDE_CODES.get(key)
        if code is None:
            raise ConversionError(
                f"unsupported unit_override '{unit_override}'; "
                "expected mm, cm, m, in, inch or ft"
            )
        return MM_PER_UNIT[code], f"{key} (converted to mm)"

    try:
        code = int(doc.header.get("$INSUNITS", 0))
    except (TypeError, ValueError):
        code = 0
    return MM_PER_UNIT.get(code, 1.0), _UNIT_LABELS.get(code, f"unit {code} (assumed mm)")


def _circle_points(cx: float, cy: float, radius: float, segments: int) -> list[tuple[float, float]]:
    return [
        (
            cx + radius * math.cos(2.0 * math.pi * i / segments),
            cy + radius * math.sin(2.0 * math.pi * i / segments),
        )
        for i in range(segments)
    ]


def read_dxf(path: str | Path, unit_override: str | None = None) -> ParsedDrawing:
    """Parse a DXF file into closed profiles plus declared dimensions."""
    try:
        doc = ezdxf.readfile(str(path))
    except Exception as exc:
        raise ConversionError(f"could not parse DXF file: {exc}") from exc

    scale, units = dxf_unit_scale(doc, unit_override)
    drawing = ParsedDrawing(profiles=[], scale=scale, source_units=units)
    open_edges: list[Profile] = []
    ignored: set[str] = set()
    circle_centers: list[tuple[float, float]] = []

    def add_lengths(points: list[tuple[float, float]], closed: bool = False) -> None:
        for index in range(len(points) - 1):
            dx = points[index + 1][0] - points[index][0]
            dy = points[index + 1][1] - points[index][1]
            drawing.features_mm.append(math.hypot(dx, dy))
        if closed and len(points) > 2:
            dx = points[0][0] - points[-1][0]
            dy = points[0][1] - points[-1][1]
            drawing.features_mm.append(math.hypot(dx, dy))

    for entity in doc.modelspace():
        entity_type = entity.dxftype()

        if entity_type == "LWPOLYLINE":
            points = [
                (float(x) * scale, float(y) * scale)
                for x, y in entity.get_points("xy")
            ]
            if len(points) >= 2:
                is_closed = bool(entity.closed and len(points) >= 3)
                target = drawing.profiles if is_closed else open_edges
                target.append(Profile(points, is_closed, "LWPOLYLINE"))
                add_lengths(points, is_closed)

        elif entity_type == "POLYLINE":
            points = [
                (float(vertex.dxf.location.x) * scale, float(vertex.dxf.location.y) * scale)
                for vertex in entity.vertices
            ]
            if len(points) >= 2:
                is_closed = bool(entity.is_closed and len(points) >= 3)
                target = drawing.profiles if is_closed else open_edges
                target.append(Profile(points, is_closed, "POLYLINE"))
                add_lengths(points, is_closed)

        elif entity_type == "CIRCLE":
            center = entity.dxf.center
            cx, cy = float(center.x) * scale, float(center.y) * scale
            radius = float(entity.dxf.radius) * scale
            drawing.profiles.append(
                Profile(_circle_points(cx, cy, radius, CIRCLE_SEGMENTS), True, "CIRCLE")
            )
            drawing.features_mm.append(2.0 * radius)
            if len(circle_centers) < 100:
                circle_centers.append((cx, cy))

        elif entity_type == "ARC":
            center = entity.dxf.center
            cx, cy = float(center.x) * scale, float(center.y) * scale
            radius = float(entity.dxf.radius) * scale
            drawing.features_mm.append(2.0 * radius)
            start = math.radians(float(entity.dxf.start_angle))
            end = math.radians(float(entity.dxf.end_angle))
            if end <= start:  # CCW sweep, including a full-circle arc
                end += 2.0 * math.pi
            if end - start >= 2.0 * math.pi - 1e-6:
                # A 360-degree arc is a circle. Use the denser sampling so the
                # extrema are hit and the diameter is exact to <0.001 mm.
                drawing.profiles.append(
                    Profile(_circle_points(cx, cy, radius, CIRCLE_SEGMENTS), True, "ARC/full")
                )
                continue
            step = (end - start) / (ARC_SEGMENTS - 1)
            points = [
                (cx + radius * math.cos(start + step * i),
                 cy + radius * math.sin(start + step * i))
                for i in range(ARC_SEGMENTS)
            ]
            open_edges.append(Profile(points, False, "ARC"))

        elif entity_type == "LINE":
            start, end = entity.dxf.start, entity.dxf.end
            drawing.features_mm.append(
                math.hypot(float(end.x) - float(start.x), float(end.y) - float(start.y)) * scale
            )
            open_edges.append(
                Profile(
                    [
                        (float(start.x) * scale, float(start.y) * scale),
                        (float(end.x) * scale, float(end.y) * scale),
                    ],
                    False,
                    "LINE",
                )
            )

        elif entity_type == "DIMENSION":
            try:
                drawing.declared_dimensions_mm.append(
                    float(entity.get_measurement()) * scale
                )
            except Exception:
                drawing.warnings.append("a DIMENSION entity could not be measured")

        else:
            ignored.add(entity_type)

    # Hole-to-hole centre spacing is a common drawing dimension (PCD, pitch).
    for index, (ax, ay) in enumerate(circle_centers):
        for bx, by in circle_centers[index + 1:]:
            if abs(ay - by) < 1e-6:
                drawing.features_mm.append(abs(bx - ax))
            if abs(ax - bx) < 1e-6:
                drawing.features_mm.append(abs(by - ay))

    if ignored:
        drawing.warnings.append(
            "ignored unsupported DXF entities: " + ", ".join(sorted(ignored))
        )

    closed, unchained = chain_open_edges(open_edges)
    drawing.profiles.extend(closed)
    drawing.profiles.extend(unchained)
    if unchained:
        drawing.warnings.append(
            f"{len(unchained)} open edge chain(s) were skipped; "
            "only closed profiles can form a solid"
        )
    return drawing

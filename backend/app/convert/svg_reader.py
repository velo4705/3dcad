"""SVG reader backed by svgpathtools.

The SVG ``viewBox`` maps user coordinates to the physical ``width``/``height``
attributes (mm, cm, in, pt, pc or px at 96 dpi), giving a scale to millimetres.
Paths are flattened by arc-length sampling; multiple subpaths become multiple
profiles.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from svgpathtools import svg2paths

from app.convert.geometry import (
    ConversionError,
    ParsedDrawing,
    Profile,
    chain_open_edges,
)

_LENGTH_RE = re.compile(r"^\s*(-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)\s*([a-zA-Z%]*)\s*$")
_UNIT_TO_MM: dict[str, float] = {
    "mm": 1.0,
    "cm": 10.0,
    "in": 25.4,
    "pt": 25.4 / 72.0,
    "pc": 25.4 / 6.0,
    "px": 25.4 / 96.0,
    "": 25.4 / 96.0,  # unitless CSS lengths are px at 96 dpi
}
_MIN_SAMPLES = 400
_MAX_SAMPLES = 4096


def _length_to_mm(value: str | None) -> tuple[float | None, str | None]:
    """Convert an SVG length attribute to millimetres and return its unit label."""
    if not value:
        return None, None
    match = _LENGTH_RE.match(str(value))
    if not match:
        return None, None
    amount, unit = float(match.group(1)), match.group(2).lower()
    if unit == "%":  # percentage needs a parent viewport we do not model
        return None, unit
    factor = _UNIT_TO_MM.get(unit)
    if factor is None:
        return None, unit
    return amount * factor, (unit or "px")


def _parse_viewbox(root: ET.Element) -> tuple[float, float, float, float] | None:
    raw = root.attrib.get("viewBox")
    if not raw:
        return None
    parts = [float(part) for part in re.split(r"[,\s]+", raw.strip()) if part]
    if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
        return None
    return parts[0], parts[1], parts[2], parts[3]


def svg_scale(root: ET.Element) -> tuple[float, str, list[str]]:
    """Derive ``(scale_to_mm, source_units_label, warnings)`` from an SVG root."""
    warnings: list[str] = []
    viewbox = _parse_viewbox(root)
    width_mm, width_unit = _length_to_mm(root.attrib.get("width"))
    height_mm, _ = _length_to_mm(root.attrib.get("height"))

    if viewbox:
        _, _, view_w, view_h = viewbox
        scale_x = width_mm / view_w if width_mm and view_w > 0 else None
        scale_y = height_mm / view_h if height_mm and view_h > 0 else None
        if scale_x is not None and scale_y is not None:
            scale = scale_x
            if not math.isclose(scale_x, scale_y, rel_tol=1e-3, abs_tol=1e-6):
                warnings.append(
                    "SVG width and height imply different scales; using the width scale"
                )
        elif scale_x is not None:
            scale = scale_x
        elif scale_y is not None:
            scale = scale_y
        else:
            scale = 1.0
            warnings.append(
                "SVG width/height could not be resolved; assuming 1 user unit = 1 mm"
            )
    else:
        scale = 25.4 / 96.0
        warnings.append("SVG has no viewBox; assuming 1 user unit = 1 px at 96 dpi")

    return scale, f"{width_unit or 'user units'} (svg width)", warnings


def read_svg(path: str | Path) -> ParsedDrawing:
    """Parse an SVG file into flattened profiles in millimetres."""
    try:
        root = ET.parse(str(path)).getroot()
    except Exception as exc:
        raise ConversionError(f"could not parse SVG file: {exc}") from exc

    scale, units, warnings = svg_scale(root)
    drawing = ParsedDrawing(profiles=[], scale=scale, source_units=units, warnings=warnings)

    try:
        paths, _ = svg2paths(str(path))
    except Exception as exc:
        raise ConversionError(f"could not read SVG paths: {exc}") from exc
    if not paths:
        raise ConversionError("SVG contains no vector paths")

    open_edges: list[Profile] = []
    for index, path in enumerate(paths):
        length = float(path.length())
        drawing.features_mm.append(length * scale)
        samples = min(_MAX_SAMPLES, max(_MIN_SAMPLES, math.ceil(length / 0.5) if length else _MIN_SAMPLES))
        points = []
        for step in range(samples):
            point = path.point(step / samples)
            points.append((float(point.real) * scale, float(point.imag) * scale))

        # svgpathtools' isclosed() asserts that the path is continuous; a
        # discontinuous multi-subpath can trip that assertion. Treat it as an
        # open edge instead of crashing on a real-world drawing.
        try:
            starts_closed = bool(path.isclosed())
        except Exception:  # pragma: no cover - depends on svgpathtools internals
            starts_closed = False
        try:
            ends_closed = abs(path.point(0.0) - path.point(1.0)) < 1e-6
        except Exception:  # pragma: no cover - defensive for degenerate paths
            ends_closed = False
        closed = starts_closed or ends_closed
        target = drawing.profiles if closed else open_edges
        target.append(Profile(points, closed, f"path[{index}]"))

    closed, unchained = chain_open_edges(open_edges)
    drawing.profiles.extend(closed)
    drawing.profiles.extend(unchained)
    if unchained:
        drawing.warnings.append(
            f"{len(unchained)} open SVG path(s) were skipped; "
            "only closed profiles can form a solid"
        )
    return drawing

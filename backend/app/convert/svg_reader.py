"""SVG reader backed by svg.path.

The SVG ``viewBox`` maps user coordinates to the physical ``width``/``height``
attributes (mm, cm, in, pt, pc or px at 96 dpi), giving a scale to millimetres.
Paths and basic shapes are flattened by arc-length sampling; multiple subpaths
become multiple profiles.

svg.path is used instead of svgpathtools because it has no scipy dependency:
scipy alone is ~140 MB in the serverless bundle.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from svg.path import Close, Move, parse_path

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
_SHAPE_TAGS = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}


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


def _number(value: str | None, default: float = 0.0) -> float:
    """Numeric part of an SVG length attribute (shape coordinates are user units)."""
    if value is None:
        return default
    match = _LENGTH_RE.match(str(value))
    return float(match.group(1)) if match else default


def _element_path_data(tag: str, attrib: dict[str, str]) -> str | None:
    """Convert a path or basic shape element to SVG path data."""
    if tag == "path":
        return attrib.get("d")
    if tag == "rect":
        x, y = _number(attrib.get("x")), _number(attrib.get("y"))
        width, height = _number(attrib.get("width")), _number(attrib.get("height"))
        if width <= 0 or height <= 0:
            return None
        rx = min(max(_number(attrib.get("rx")), 0.0), width / 2)
        ry = min(max(_number(attrib.get("ry"), rx), 0.0), height / 2)
        if rx > 0 and ry > 0:
            return (
                f"M{x + rx} {y} H{x + width - rx} A{rx} {ry} 0 0 1 {x + width} {y + ry} "
                f"V{y + height - ry} A{rx} {ry} 0 0 1 {x + width - rx} {y + height} "
                f"H{x + rx} A{rx} {ry} 0 0 1 {x} {y + height - ry} "
                f"V{y + ry} A{rx} {ry} 0 0 1 {x + rx} {y} Z"
            )
        return f"M{x} {y} H{x + width} V{y + height} H{x} Z"
    if tag in {"circle", "ellipse"}:
        cx, cy = _number(attrib.get("cx")), _number(attrib.get("cy"))
        if tag == "circle":
            rx = ry = _number(attrib.get("r"))
        else:
            rx, ry = _number(attrib.get("rx")), _number(attrib.get("ry"))
        if rx <= 0 or ry <= 0:
            return None
        return (
            f"M{cx - rx} {cy} A{rx} {ry} 0 1 0 {cx + rx} {cy} "
            f"A{rx} {ry} 0 1 0 {cx - rx} {cy} Z"
        )
    if tag == "line":
        return (
            f"M{_number(attrib.get('x1'))} {_number(attrib.get('y1'))} "
            f"L{_number(attrib.get('x2'))} {_number(attrib.get('y2'))}"
        )
    if tag in {"polyline", "polygon"}:
        numbers = [
            float(value)
            for value in re.findall(
                r"-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?", attrib.get("points") or ""
            )
        ]
        if len(numbers) < 4:
            return None
        pairs = list(zip(numbers[0::2], numbers[1::2], strict=False))
        data = f"M{pairs[0][0]} {pairs[0][1]}" + "".join(
            f" L{x} {y}" for x, y in pairs[1:]
        )
        return data + (" Z" if tag == "polygon" else "")
    return None


def _subpaths(data: str) -> list[list[object]]:
    """Split parsed path data at Move commands into subpath segment lists."""
    subpaths: list[list[object]] = []
    current: list[object] = []
    for segment in parse_path(data):
        if isinstance(segment, Move):
            if len(current) > 1:
                subpaths.append(current)
            current = [segment]
        else:
            current.append(segment)
    if len(current) > 1:
        subpaths.append(current)
    return subpaths


def _lengths(segments: list[object]) -> list[float]:
    return [max(float(segment.length()), 0.0) for segment in segments[1:]]


def _sample(segments: list[object], lengths: list[float], samples: int) -> list[tuple[float, float]]:
    """Sample a subpath uniformly by arc length."""
    total = float(sum(lengths))
    if total <= 0:
        point = segments[0].end  # type: ignore[attr-defined]
        return [(float(point.real), float(point.imag))] * samples
    points: list[tuple[float, float]] = []
    index = 0
    consumed = 0.0
    for step in range(samples):
        target = total * step / samples
        while index < len(lengths) - 1 and consumed + lengths[index] < target:
            consumed += lengths[index]
            index += 1
        local = (target - consumed) / lengths[index] if lengths[index] > 0 else 0.0
        point = segments[index + 1].point(min(1.0, max(0.0, local)))  # type: ignore[attr-defined]
        points.append((float(point.real), float(point.imag)))
    return points


def read_svg(path: str | Path) -> ParsedDrawing:
    """Parse an SVG file into flattened profiles in millimetres."""
    try:
        root = ET.parse(str(path)).getroot()
    except Exception as exc:
        raise ConversionError(f"could not parse SVG file: {exc}") from exc

    scale, units, warnings = svg_scale(root)
    drawing = ParsedDrawing(profiles=[], scale=scale, source_units=units, warnings=warnings)

    open_edges: list[Profile] = []
    index = 0
    for element in root.iter():
        tag = element.tag.split("}")[-1]
        if tag not in _SHAPE_TAGS:
            continue
        data = _element_path_data(tag, element.attrib)
        if not data:
            continue
        try:
            subpaths = _subpaths(data)
        except Exception as exc:
            raise ConversionError(f"could not read SVG paths: {exc}") from exc
        for segments in subpaths:
            lengths = _lengths(segments)
            length = float(sum(lengths))
            drawing.features_mm.append(length * scale)
            samples = min(
                _MAX_SAMPLES,
                max(_MIN_SAMPLES, math.ceil(length / 0.5) if length else _MIN_SAMPLES),
            )
            points = [
                (x * scale, y * scale) for x, y in _sample(segments, lengths, samples)
            ]
            first = segments[1].start  # type: ignore[attr-defined]
            last = segments[-1].end  # type: ignore[attr-defined]
            closed = isinstance(segments[-1], Close) or abs(first - last) < 1e-6
            target = drawing.profiles if closed else open_edges
            target.append(Profile(points, closed, f"path[{index}]"))
            index += 1
    if index == 0:
        raise ConversionError("SVG contains no vector paths")

    closed, unchained = chain_open_edges(open_edges)
    drawing.profiles.extend(closed)
    drawing.profiles.extend(unchained)
    if unchained:
        drawing.warnings.append(
            f"{len(unchained)} open SVG path(s) were skipped; "
            "only closed profiles can form a solid"
        )
    return drawing

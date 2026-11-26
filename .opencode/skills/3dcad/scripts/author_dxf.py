#!/usr/bin/env python3
"""Author a measured DXF from dimensions extracted from a picture.

The agent reads dimension annotations from the image, writes a small JSON spec,
and this script creates a DXF with real geometry AND real DIMENSION entities so
`convert.sh` can verify the resulting solid against those same numbers.

    python author_dxf.py spec.json out.dxf

Spec format (all lengths in `units`):
{
  "units": "mm",                       # mm | cm | m | in | ft
  "name": "Bracket",
  "outer": {"shape": "rectangle", "width": 100, "height": 60},
  "holes": [{"x": 25, "y": 30, "diameter": 10}],
  "depth_mm": 8,
  "operation": "extrude"
}

Other outer shapes:
  {"shape": "circle", "diameter": 140, "center": [0, 0]}
  {"shape": "polygon", "points": [[0,0], [80,0], [80,40], [0,40]]}
  {"shape": "profile", "points": [[10,0], [20,0], [20,30], [10,30]]}  # revolve: x=radius, y=axial
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import ezdxf

UNITS = {"mm": 4, "cm": 5, "m": 6, "in": 1, "inch": 1, "ft": 2}
MM_PER_UNIT = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "inch": 25.4, "ft": 304.8}


def add_dimensions(msp, outer: dict, holes: list[dict], scale: float) -> None:
    shape = outer.get("shape")
    if shape == "rectangle":
        w, h = float(outer["width"]), float(outer["height"])
        msp.add_linear_dim(base=(w / 2, -max(w, h) * 0.12), p1=(0, 0), p2=(w, 0),
                           angle=0, dimstyle="EZDXF", override={"dimtxt": 2.5}).render()
        msp.add_linear_dim(base=(w * 1.12, h / 2), p1=(w, 0), p2=(w, h),
                           angle=90, dimstyle="EZDXF", override={"dimtxt": 2.5}).render()
    elif shape == "circle":
        cx, cy = outer.get("center", [0, 0])
        msp.add_diameter_dim(center=(cx, cy), radius=float(outer["diameter"]) / 2,
                             angle=45, dimstyle="EZDXF").render()
    for hole in holes:
        msp.add_diameter_dim(center=(float(hole["x"]), float(hole["y"])),
                             radius=float(hole["diameter"]) / 2,
                             angle=45, dimstyle="EZDXF").render()


def expected_bbox(spec: dict, scale: float) -> list[float]:
    outer = spec["outer"]
    shape = outer["shape"]
    if shape == "rectangle":
        return [round(float(outer["width"]) * scale, 4),
                round(float(outer["height"]) * scale, 4)]
    if shape == "circle":
        d = float(outer["diameter"]) * scale
        return [round(d, 4), round(d, 4)]
    points = [tuple(map(float, p)) for p in outer["points"]]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return [round((max(xs) - min(xs)) * scale, 4), round((max(ys) - min(ys)) * scale, 4)]


def expected_revolve_bbox(spec: dict, scale: float) -> list[float]:
    """For a revolve, X/Y are the swept diameter and Z is the axial length."""
    points = [tuple(map(float, p)) for p in spec["outer"]["points"]]
    radius = max(abs(p[0]) for p in points) * scale
    axial = (max(p[1] for p in points) - min(p[1] for p in points)) * scale
    return [round(radius * 2, 4), round(radius * 2, 4), round(axial, 4)]


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: author_dxf.py spec.json out.dxf", file=sys.stderr)
        return 2
    spec = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])

    units = str(spec.get("units", "mm")).lower()
    if units not in UNITS:
        raise SystemExit(f"unsupported units: {units}")
    scale = MM_PER_UNIT[units]

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = UNITS[units]
    msp = doc.modelspace()
    outer = spec["outer"]
    shape = outer["shape"]

    if shape == "rectangle":
        w, h = float(outer["width"]), float(outer["height"])
        msp.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], close=True)
    elif shape == "circle":
        cx, cy = outer.get("center", [0, 0])
        msp.add_circle((cx, cy), float(outer["diameter"]) / 2)
    elif shape in ("polygon", "profile"):
        points = [tuple(map(float, p)) for p in outer["points"]]
        msp.add_lwpolyline(points, close=True)
    else:
        raise SystemExit(f"unsupported outer shape: {shape}")

    holes = spec.get("holes", [])
    for hole in holes:
        msp.add_circle((float(hole["x"]), float(hole["y"])), float(hole["diameter"]) / 2)
    if shape not in ("profile",):
        add_dimensions(msp, outer, holes, scale)

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(out))

    operation = spec.get("operation", "extrude")
    depth_mm = float(spec.get("depth_mm", 10.0))
    if operation == "revolve":
        expected = expected_revolve_bbox(spec, scale)
    else:
        bbox = expected_bbox(spec, scale)
        expected = [bbox[0], bbox[1], depth_mm]
    expected_file = out.with_suffix(".expected.json")
    expected_file.write_text(json.dumps({
        "expected_bbox_mm": expected,
        "depth_mm": depth_mm,
        "operation": operation,
        "units": units,
    }, indent=2) + "\n")
    print(f"wrote {out} ({len(holes)} holes, {len(msp)} entities)")
    print(f"expected bbox: {expected} -> {expected_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

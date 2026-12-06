"""Author a measured DXF from a drawing spec.

The spec is the honest bridge from a raster picture to a metric model: it holds
the dimensions read from the drawing (or supplied by the user), never guessed
from pixels. Shared by the 3DSculpt skill and the dataset batch pipeline.
"""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf

UNITS = {"mm": 4, "cm": 5, "m": 6, "in": 1, "inch": 1, "ft": 2}
MM_PER_UNIT = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "inch": 25.4, "ft": 304.8}


def _add_dimensions(msp, outer: dict, holes: list[dict]) -> None:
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
        if hole.get("shape") == "polygon":
            continue
        msp.add_diameter_dim(center=(float(hole["x"]), float(hole["y"])),
                             radius=float(hole["diameter"]) / 2,
                             angle=45, dimstyle="EZDXF").render()


def expected_bbox(spec: dict) -> list[float]:
    units = str(spec.get("units", "mm")).lower()
    scale = MM_PER_UNIT[units]
    outer = spec["outer"]
    shape = outer["shape"]
    if shape == "rectangle":
        return [round(float(outer["width"]) * scale, 4), round(float(outer["height"]) * scale, 4)]
    if shape == "circle":
        diameter = float(outer["diameter"]) * scale
        return [round(diameter, 4), round(diameter, 4)]
    points = [tuple(map(float, p)) for p in outer["points"]]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return [round((max(xs) - min(xs)) * scale, 4), round((max(ys) - min(ys)) * scale, 4)]


def expected_revolve_bbox(spec: dict) -> list[float]:
    units = str(spec.get("units", "mm")).lower()
    scale = MM_PER_UNIT[units]
    points = [tuple(map(float, p)) for p in spec["outer"]["points"]]
    radius = max(abs(p[0]) for p in points) * scale
    axial = (max(p[1] for p in points) - min(p[1] for p in points)) * scale
    return [round(radius * 2, 4), round(radius * 2, 4), round(axial, 4)]


def author_dxf(spec: dict, out_path: str | Path) -> dict:
    """Write a DXF with geometry, DIMENSION entities and an expected-bbox sidecar."""
    out = Path(out_path)
    units = str(spec.get("units", "mm")).lower()
    if units not in UNITS:
        raise ValueError(f"unsupported units: {units}")

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = UNITS[units]
    msp = doc.modelspace()
    outer = spec["outer"]
    shape = outer["shape"]
    holes = spec.get("holes", [])

    if shape == "rectangle":
        w, h = float(outer["width"]), float(outer["height"])
        msp.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], close=True)
    elif shape == "circle":
        cx, cy = outer.get("center", [0, 0])
        msp.add_circle((cx, cy), float(outer["diameter"]) / 2)
    elif shape in {"polygon", "profile"}:
        msp.add_lwpolyline([tuple(map(float, p)) for p in outer["points"]], close=True)
    else:
        raise ValueError(f"unsupported outer shape: {shape}")

    for hole in holes:
        if hole.get("shape") == "polygon":
            points = [tuple(map(float, p)) for p in hole["points"]]
            msp.add_lwpolyline(points, close=True)
        else:
            msp.add_circle((float(hole["x"]), float(hole["y"])), float(hole["diameter"]) / 2)
    if shape != "profile":
        _add_dimensions(msp, outer, holes)

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(out))

    operation = spec.get("operation", "extrude")
    depth_mm = float(spec.get("depth_mm", 10.0))
    expected = (expected_revolve_bbox(spec) if operation == "revolve"
                else [*expected_bbox(spec), depth_mm])
    sidecar = out.with_suffix(".expected.json")
    sidecar.write_text(json.dumps({
        "expected_bbox_mm": expected,
        "depth_mm": depth_mm,
        "operation": operation,
        "units": units,
    }, indent=2) + "\n")
    return {
        "dxf": str(out),
        "expected_bbox_mm": expected,
        "depth_mm": depth_mm,
        "operation": operation,
        "holes": len(holes),
    }

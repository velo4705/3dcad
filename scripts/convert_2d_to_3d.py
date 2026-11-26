#!/usr/bin/env python3
"""Standalone 2D → 3D CAD converter CLI (MFG VisualIQ).

Reads a DXF/SVG vector drawing, builds a dimensionally-correct solid, verifies
its bounding box against the source, writes OBJ/GLB/STL files and prints a JSON
measurement report. Raster images are deliberately rejected.

Examples:
    python scripts/convert_2d_to_3d.py part.dxf --depth 20 --out models/
    python scripts/convert_2d_to_3d.py drawing.svg --operation revolve --depth 30
    python scripts/convert_2d_to_3d.py inches.dxf --unit in --depth 0.25
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.convert.converter import convert_file  # noqa: E402
from app.convert.exporters import job_directory  # noqa: E402
from app.convert.geometry import ConversionError  # noqa: E402
from app.services import conversion_service  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert a vector DXF/SVG drawing into a verified 3D solid."
    )
    parser.add_argument("drawing", type=Path, help="Input .dxf or .svg vector drawing")
    parser.add_argument(
        "--operation",
        choices=("extrude", "revolve"),
        default="extrude",
        help="How to build the solid (default: extrude)",
    )
    parser.add_argument(
        "--depth", type=float, default=10.0, help="Extrusion depth in millimetres"
    )
    parser.add_argument(
        "--unit",
        choices=("mm", "cm", "m", "in", "inch", "ft"),
        default=None,
        help="Override the drawing units (DXF only; SVG uses viewBox + width)",
    )
    parser.add_argument("--name", default=None, help="Optional job name")
    parser.add_argument(
        "--out", type=Path, default=None, help="Directory to copy OBJ/GLB/STL into"
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if not args.drawing.is_file():
        print(f"error: file not found: {args.drawing}", file=sys.stderr)
        return 2

    try:
        result = convert_file(
            args.drawing,
            operation=args.operation,
            depth_mm=args.depth,
            unit_override=args.unit,
            name=args.name,
        )
    except ConversionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # Register the job so the REST API and Three.js viewer can load it too.
    conversion_service.save_result(result)

    source_dir = job_directory(result["id"])
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for fmt in ("obj", "glb", "stl"):
            src = source_dir / f"{result['id']}.{fmt}"
            if src.exists():
                shutil.copy2(src, args.out / f"{result['name']}.{fmt}")
        result["exported_to"] = str(args.out.resolve())

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

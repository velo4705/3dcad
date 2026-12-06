"""Regression tests for the 3DSculpt skill's picture -> measured DXF workflow."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from app.convert.converter import convert_file

ROOT = Path(__file__).resolve().parents[2]
AUTHOR = ROOT / ".opencode/skills/3dsculpt/scripts/author_dxf.py"


def author(spec: dict, tmp_path: Path, name: str) -> tuple[Path, dict]:
    spec_path = tmp_path / f"{name}.json"
    spec_path.write_text(json.dumps(spec))
    dxf = tmp_path / f"{name}.dxf"
    subprocess.run(
        [sys.executable, str(AUTHOR), str(spec_path), str(dxf)],
        check=True,
        capture_output=True,
        text=True,
    )
    expected = json.loads(dxf.with_suffix(".expected.json").read_text())
    return dxf, expected


def test_picture_plate_authors_exact_measurements(tmp_path: Path) -> None:
    dxf, expected = author(
        {
            "units": "mm",
            "name": "PlateFromPicture",
            "outer": {"shape": "rectangle", "width": 100, "height": 60},
            "holes": [{"x": 25, "y": 30, "diameter": 10}],
            "depth_mm": 8,
            "operation": "extrude",
        },
        tmp_path,
        "plate",
    )
    result = convert_file(dxf, depth_mm=8)
    assert result["output_bbox_mm"] == expected["expected_bbox_mm"] == [100.0, 60.0, 8.0]
    assert result["measurement_error_mm"] == 0.0
    assert result["watertight"] is True
    assert result["hole_count"] == 1


def test_picture_revolve_expectation_uses_radius(tmp_path: Path) -> None:
    dxf, expected = author(
        {
            "units": "mm",
            "name": "ShaftFromPicture",
            "outer": {"shape": "profile", "points": [[10, 0], [20, 0], [20, 30], [10, 30]]},
            "depth_mm": 30,
            "operation": "revolve",
        },
        tmp_path,
        "shaft",
    )
    assert expected["expected_bbox_mm"] == [40.0, 40.0, 30.0]
    result = convert_file(dxf, operation="revolve", depth_mm=30)
    assert result["output_bbox_mm"] == expected["expected_bbox_mm"]
    assert result["watertight"] is True


def test_picture_inch_units_are_scaled(tmp_path: Path) -> None:
    dxf, expected = author(
        {
            "units": "in",
            "outer": {"shape": "rectangle", "width": 4, "height": 2},
            "depth_mm": 12.7,
            "operation": "extrude",
        },
        tmp_path,
        "inch",
    )
    result = convert_file(dxf, depth_mm=12.7)
    assert result["output_bbox_mm"] == expected["expected_bbox_mm"] == [101.6, 50.8, 12.7]
    assert result["measurement_error_mm"] == 0.0

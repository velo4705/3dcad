"""Regression suite for the measured CAD drawing corpus.

Covers 22 authored drawings with known dimensions plus 10 real downloaded
samples. Authored cases assert exact millimetre results; downloaded cases assert
the converter either produces a mesh or fails *gracefully* with a clear
ConversionError — never a raw AssertionError/AttributeError/IndexError.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.convert.converter import convert_file
from app.convert.exporters import job_directory
from app.convert.geometry import ConversionError

ROOT = Path(__file__).resolve().parents[2]
AUTHORED = ROOT / "tests" / "fixtures" / "authored"
DOWNLOADED = ROOT / "tests" / "fixtures" / "downloaded"

EXPECTED = json.loads((AUTHORED / "expected.json").read_text())
TOLERANCE_BY_SUFFIX = {".dxf": 0.01, ".svg": 0.05}


@pytest.mark.parametrize("name,spec", sorted(EXPECTED.items()))
def test_authored_drawing_dimensions(name, spec):
    """Every authored drawing must match its declared dimensions exactly."""
    path = AUTHORED / name
    kwargs = {
        "operation": spec.get("operation", "extrude"),
        "depth_mm": spec.get("depth_mm", 10.0),
        "unit_override": spec.get("unit_override"),
    }

    if spec.get("expect_error"):
        with pytest.raises(ConversionError):
            convert_file(path, **kwargs)
        return

    result = convert_file(path, **kwargs)
    tolerance = TOLERANCE_BY_SUFFIX[path.suffix.lower()]
    observed = result["output_bbox_mm"]
    assert len(observed) == 3
    for expected, actual in zip(spec["expected_bbox_mm"], observed, strict=False):
        assert abs(expected - actual) <= tolerance, (
            f"{name}: expected {spec['expected_bbox_mm']}, got {observed}"
        )
    assert result["status"] == "completed"
    assert result["watertight"] is True
    assert set(result["downloads"]) == {"obj", "glb", "stl"}


def test_declared_dimensions_are_verified_not_misreported():
    """DIMENSION entities for extents AND hole diameters must agree with geometry."""
    result = convert_file(AUTHORED / "plate_100x60_holes.dxf", depth_mm=8.0)
    assert result["declared_dimensions_mm"] == pytest.approx([100.0, 60.0, 10.0, 8.0])
    assert result["measurement_error_mm"] == 0.0
    assert result["warnings"] == []


@pytest.mark.parametrize(
    "path",
    sorted(p for p in DOWNLOADED.iterdir() if p.suffix.lower() in {".dxf", ".svg"}),
    ids=lambda p: p.name,
)
def test_real_world_sample_fails_gracefully_or_converts(path):
    """Real drawings are messy; failure must be explicit, never a crash."""
    try:
        result = convert_file(path, operation="extrude", depth_mm=5.0)
    except ConversionError as exc:
        assert str(exc).strip(), "rejection must include a reason"
        return
    except (AssertionError, AttributeError, IndexError, KeyError, TypeError) as exc:
        pytest.fail(f"{path.name} crashed with a raw {type(exc).__name__}: {exc}")

    assert result["status"] == "completed"
    assert result["output_bbox_mm"][2] == 5.0
    for fmt in ("obj", "glb", "stl"):
        assert (job_directory(result["id"]) / f"{result['id']}.{fmt}").exists()


def test_a4_template_no_longer_crashes():
    """svgpathtools' isclosed() assertion must be contained."""
    path = DOWNLOADED / "ISO5457_A4_template.svg"
    try:
        convert_file(path, operation="extrude", depth_mm=5.0)
    except ConversionError:
        pass
    except AssertionError as exc:
        pytest.fail(f"ISO A4 template still raises a raw AssertionError: {exc}")


def test_disjoint_outlines_explained_clearly():
    """Multi-part drawings get an actionable message, not 'hole outside shell'."""
    with pytest.raises(ConversionError, match="disjoint closed outlines"):
        convert_file(DOWNLOADED / "forms.dxf", operation="extrude", depth_mm=5.0)

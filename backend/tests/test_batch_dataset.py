"""Regression tests for raster dataset batch conversion."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from app.adapters.drawing_spec_adapter import (
    GoogleVisionSpecExtractor,
    ManualSpecExtractor,
    validate_spec,
)
from app.services.batch_service import process_dataset


def make_image(path: Path, size=(320, 240)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (248, 245, 240)).save(path)


def test_mixed_format_dataset_converts_without_measurement_errors(tmp_path: Path) -> None:
    images = tmp_path / "images"
    specs = tmp_path / "specs"
    out = tmp_path / "out"
    specs.mkdir(parents=True, exist_ok=True)
    make_image(images / "plate.webp")
    make_image(images / "shaft.png")
    make_image(images / "flange.jpg")
    make_image(images / "unknown.jpg")  # deliberately has no spec

    (specs / "plate.json").write_text(json.dumps({
        "units": "mm", "outer": {"shape": "rectangle", "width": 100, "height": 60},
        "holes": [{"x": 25, "y": 30, "diameter": 10}], "depth_mm": 8,
        "operation": "extrude",
    }))
    (specs / "shaft.json").write_text(json.dumps({
        "units": "mm", "outer": {"shape": "profile",
                                 "points": [[10, 0], [20, 0], [20, 30], [10, 30]]},
        "depth_mm": 30, "operation": "revolve",
    }))
    (specs / "flange.json").write_text(json.dumps({
        "units": "mm", "outer": {"shape": "circle", "diameter": 140},
        "holes": [{"x": 40, "y": 0, "diameter": 12}],
        "depth_mm": 12, "operation": "extrude",
    }))

    report = process_dataset(images, out, ManualSpecExtractor(specs))
    assert report["images"] == 4
    assert report["converted"] == 3
    assert report["mismatches"] == 0
    assert report["failed"] == 0
    assert report["needs_dimensions"] == 1

    by_image = {row["image"]: row for row in report["rows"]}
    assert by_image["plate.webp"]["output_bbox_mm"] == [100.0, 60.0, 8.0]
    assert by_image["flange.jpg"]["output_bbox_mm"] == [140.0, 140.0, 12.0]
    assert by_image["shaft.png"]["output_bbox_mm"] == [40.0, 40.0, 30.0]
    assert by_image["unknown.jpg"]["status"] == "needs_dimensions"
    for name in ("plate", "flange", "shaft"):
        for fmt in ("obj", "glb", "stl"):
            assert (out / name / f"{name}.{fmt}").is_file()
    assert (out / "report.csv").is_file()


def test_same_stem_different_extensions_use_distinct_specs(tmp_path: Path) -> None:
    images = tmp_path / "images"
    specs = tmp_path / "specs"
    out = tmp_path / "out"
    specs.mkdir(parents=True, exist_ok=True)
    make_image(images / "part.jpg")
    make_image(images / "part.png")
    (specs / "part.jpg.json").write_text(json.dumps({
        "units": "mm", "outer": {"shape": "rectangle", "width": 20, "height": 10},
        "depth_mm": 2, "operation": "extrude",
    }))
    (specs / "part.png.json").write_text(json.dumps({
        "units": "mm", "outer": {"shape": "rectangle", "width": 50, "height": 30},
        "depth_mm": 4, "operation": "extrude",
    }))
    report = process_dataset(images, out, ManualSpecExtractor(specs))
    rows = {r["image"]: r for r in report["rows"]}
    assert rows["part.jpg"]["output_bbox_mm"] == [20.0, 10.0, 2.0]
    assert rows["part.png"]["output_bbox_mm"] == [50.0, 30.0, 4.0]


def test_google_vision_requires_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    extractor = GoogleVisionSpecExtractor()
    assert extractor.configured is False
    with pytest.raises(ValueError, match="not configured"):
        extractor.extract(Path("drawing.png"))


def test_validate_spec_rejects_missing_or_unsupported_dimensions() -> None:
    with pytest.raises(ValueError, match="missing 'width'"):
        validate_spec({"units": "mm", "outer": {"shape": "rectangle", "height": 60}})
    with pytest.raises(ValueError, match="unsupported outer shape"):
        validate_spec({"units": "mm", "outer": {"shape": "triangle"}})
    with pytest.raises(ValueError, match="no dimension annotations"):
        validate_spec({"error": "no dimension annotations found"})

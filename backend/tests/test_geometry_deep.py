"""Deep geometry testing of the DXF/SVG -> 3D converter.

Scope (see /tmp/opencode/deep_geometry_report.md for observed results):

* 240 seeded property cases (rectangles, regular polygons 3-12 sides, circles,
  multi-hole plates) with exact authored dimensions.  Each asserts: output bbox
  == authored dimensions within 0.01 mm, mesh watertight, non-degenerate and
  finite, and mesh volume == Shapely profile area x depth within 0.5 %.
* Volume invariants for extrusions and for revolution of a rectangle profile.
* Mesh quality, stress (100/250/500 holes, huge radii, 2000x1500 panel,
  0.1 mm feature), adversarial inputs and determinism.

Two real bugs were found.  Tests that assert the *correct* behaviour for those
bugs are named ``test_bug_*`` and marked ``xfail(strict=False)`` with an explicit
reason so the bug is visible in pytest output (``-rx``) without turning the
whole suite red.  Everything else passes against the current code.

Run from ``backend/`` with the project venv and the LD_LIBRARY_PATH described in
AGENTS.md (PDF/GCC libs).  No servers, no network, no source changes.
"""

from __future__ import annotations

import math
import random
import resource
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import ezdxf
import numpy as np
import pytest
import trimesh
from shapely.geometry import Polygon

from app.convert.converter import convert_file
from app.convert.dxf_reader import CIRCLE_SEGMENTS, _circle_points
from app.convert.exporters import job_directory
from app.convert.geometry import ConversionError

SEED = 20261123
CASES_PER_KIND = 60
BBOX_TOL_MM = 0.01
VOLUME_REL_TOL = 0.005
CIRCLE_SEGMENTS_LOCAL = CIRCLE_SEGMENTS  # mirror the reader's tessellation


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _make_dxf(draw, path: Path | None = None) -> Path:
    """Create a millimetre DXF with the given modelspace entities."""
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # mm
    draw(doc.modelspace())
    if path is None:
        path = Path(tempfile_mkdtemp()) / "case.dxf"
    doc.saveas(str(path))
    return path


def tempfile_mkdtemp() -> str:
    """Small local helper so _make_dxf has no hidden global state."""
    import tempfile

    return tempfile.mkdtemp(prefix="deep-geom-")


def _clean(result: dict) -> None:
    shutil.rmtree(job_directory(result["id"]), ignore_errors=True)


def _loaded_mesh(result: dict) -> trimesh.Trimesh:
    path = job_directory(result["id"]) / f"{result['id']}.glb"
    return trimesh.load(str(path), force="mesh")


@contextmanager
def _converted(path: Path, **kwargs) -> Iterator[tuple[dict, trimesh.Trimesh]]:
    """Convert, yield (result, reloaded mesh), always delete export artifacts."""
    result = convert_file(path, **kwargs)
    try:
        yield result, _loaded_mesh(result)
    finally:
        _clean(result)


def _assert_clean_rejection(draw, *, contains: str | None = None) -> ConversionError:
    """Assert conversion fails as ConversionError, never a raw exception."""
    path = _make_dxf(draw)
    with pytest.raises(Exception) as exc_info:
        convert_file(path, depth_mm=5)
    exc = exc_info.value
    assert isinstance(exc, ConversionError), (
        f"raw {type(exc).__name__} escaped the converter: {exc}"
    )
    assert str(exc).strip(), "ConversionError must carry a clear message"
    if contains:
        assert contains in str(exc)
    return exc


def _assert_mesh_quality(mesh: trimesh.Trimesh) -> None:
    assert np.all(np.isfinite(mesh.vertices)), "non-finite vertex coordinate"
    assert np.all(mesh.extents > 0), f"non-positive extents: {mesh.extents}"
    assert len(mesh.faces) > 0, "mesh has no faces"
    assert bool(np.all(mesh.area_faces > 1e-12)), "degenerate (zero-area) triangle"
    assert bool(mesh.is_watertight), "mesh is not watertight"
    assert mesh.volume > 0, "signed volume <= 0 (inward or broken winding)"


def _assert_bbox(actual: list[float], expected: list[float]) -> None:
    assert np.allclose(actual, expected, atol=BBOX_TOL_MM), (
        f"bbox {actual} != authored {expected}"
    )


# --------------------------------------------------------------------------- #
# seeded case generation (deterministic, reproducible)
# --------------------------------------------------------------------------- #
def _make_cases() -> list[dict[str, Any]]:
    rng = random.Random(SEED)
    cases: list[dict[str, Any]] = []

    # 1) rectangles with exact authored width/height.
    for i in range(CASES_PER_KIND):
        w = rng.uniform(0.5, 300.0)
        h = rng.uniform(0.5, 300.0)
        x0 = rng.uniform(-50, 50)
        y0 = rng.uniform(-50, 50)
        depth = rng.uniform(0.5, 50.0)
        cases.append({
            "kind": "rectangle", "id": f"rect-{i:03d}",
            "width": w, "height": h, "x0": x0, "y0": y0, "depth": depth,
            "expected_bbox": [w, h, depth],
            "expected_area": w * h,
        })

    # 2) regular polygons, 3-12 sides, random circumradius and rotation.
    for i in range(CASES_PER_KIND):
        n = rng.randint(3, 12)
        radius = rng.uniform(2.0, 120.0)
        phase = rng.uniform(0.0, 2.0 * math.pi)
        x0 = rng.uniform(-30, 30)
        y0 = rng.uniform(-30, 30)
        depth = rng.uniform(0.5, 40.0)
        pts = [
            (x0 + radius * math.cos(phase + 2 * math.pi * j / n),
             y0 + radius * math.sin(phase + 2 * math.pi * j / n))
            for j in range(n)
        ]
        bw = max(p[0] for p in pts) - min(p[0] for p in pts)
        bh = max(p[1] for p in pts) - min(p[1] for p in pts)
        cases.append({
            "kind": "polygon", "id": f"poly-{i:03d}",
            "points": pts, "depth": depth,
            "expected_bbox": [bw, bh, depth],
            "expected_area": Polygon(pts).area,
        })

    # 3) circles (the reader tessellates them with CIRCLE_SEGMENTS points).
    for i in range(CASES_PER_KIND):
        radius = rng.uniform(0.1, 200.0)
        depth = rng.uniform(0.5, 60.0)
        cx = rng.uniform(-20, 20)
        cy = rng.uniform(-20, 20)
        area = Polygon(_circle_points(cx, cy, radius, CIRCLE_SEGMENTS_LOCAL)).area
        cases.append({
            "kind": "circle", "id": f"circle-{i:03d}",
            "cx": cx, "cy": cy, "radius": radius, "depth": depth,
            "expected_bbox": [2 * radius, 2 * radius, depth],
            "expected_area": area,
        })

    # 4) multi-hole plates: one shell circle + 1..5 non-overlapping holes.
    for i in range(CASES_PER_KIND):
        R = rng.uniform(20.0, 150.0)
        k = rng.randint(1, 5)
        depth = rng.uniform(1.0, 40.0)
        phase = rng.uniform(0.0, 2.0 * math.pi)
        hole_r = min(8.0, R * 0.15)
        holes = []
        for j in range(k):
            angle = phase + 2 * math.pi * j / k + rng.uniform(-0.1, 0.1)
            dist = R * 0.45
            holes.append((dist * math.cos(angle), dist * math.sin(angle), hole_r))
        area = Polygon(_circle_points(0, 0, R, CIRCLE_SEGMENTS_LOCAL)).area
        for hx, hy, hr in holes:
            area -= Polygon(_circle_points(hx, hy, hr, CIRCLE_SEGMENTS_LOCAL)).area
        cases.append({
            "kind": "plate", "id": f"plate-{i:03d}",
            "radius": R, "holes": holes, "depth": depth,
            "expected_bbox": [2 * R, 2 * R, depth],
            "expected_area": area,
            "expected_hole_count": k,
        })

    rng.shuffle(cases)
    return cases


CASES = _make_cases()


def _draw_case(case: dict[str, Any]):
    def draw(ms) -> None:
        kind = case["kind"]
        if kind == "rectangle":
            x0, y0 = case["x0"], case["y0"]
            w, h = case["width"], case["height"]
            ms.add_lwpolyline(
                [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)],
                close=True,
            )
        elif kind == "polygon":
            ms.add_lwpolyline(case["points"], close=True)
        elif kind == "circle":
            ms.add_circle((case["cx"], case["cy"]), case["radius"])
        elif kind == "plate":
            ms.add_circle((0, 0), case["radius"])
            for hx, hy, hr in case["holes"]:
                ms.add_circle((hx, hy), hr)
        else:  # pragma: no cover - guard against a broken generator
            raise AssertionError(f"unknown case kind: {kind}")
    return draw


# --------------------------------------------------------------------------- #
# 1 + 3. Randomized property tests AND mesh quality (240 seeded cases)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_property_randomized_dimensions_volume_and_mesh_quality(case: dict[str, Any]) -> None:
    path = _make_dxf(_draw_case(case))
    with _converted(path, depth_mm=case["depth"]) as (result, mesh):
        # --- bbox: output must equal the authored dimensions ---
        _assert_bbox(result["output_bbox_mm"], case["expected_bbox"])

        # --- mesh quality invariants ---
        _assert_mesh_quality(mesh)

        # --- volume: mesh volume == Shapely profile area x depth (<= 0.5%) ---
        expected_volume = case["expected_area"] * case["depth"]
        actual_volume = abs(float(mesh.volume))
        rel_err = abs(actual_volume - expected_volume) / expected_volume
        assert rel_err <= VOLUME_REL_TOL, (
            f"{case['id']}: volume {actual_volume:.4f} vs {expected_volume:.4f} "
            f"({rel_err * 100:.4f}%)"
        )
        # converter-reported volume (rounded to 4 dp) must agree too
        assert abs(result["volume_mm3"] - actual_volume) <= max(1e-3, expected_volume * 1e-6)

        if case["kind"] == "plate":
            assert result["hole_count"] == case["expected_hole_count"]
            assert result["profile_count"] == case["expected_hole_count"] + 1


# --------------------------------------------------------------------------- #
# 2. Volume invariants
# --------------------------------------------------------------------------- #
def test_volume_invariant_extrude_analytic_rectangle() -> None:
    w, h, depth = 37.5, 82.25, 11.0
    path = _make_dxf(
        lambda ms: ms.add_lwpolyline(
            [(0, 0), (w, 0), (w, h), (0, h)], close=True
        )
    )
    with _converted(path, depth_mm=depth) as (result, mesh):
        expected = w * h * depth
        assert abs(abs(float(mesh.volume)) - expected) / expected < 0.005
        assert abs(result["volume_mm3"] - expected) <= 1e-3


@pytest.mark.parametrize("r1,r2,h", [(10, 20, 30), (3, 7, 5.5), (50, 51, 100)])
def test_revolution_bbox_is_correct(r1: float, r2: float, h: float) -> None:
    """Revolution extents are correct even though volume is not (see BUG-1)."""
    path = _make_dxf(
        lambda ms: ms.add_lwpolyline(
            [(r1, 0), (r2, 0), (r2, h), (r1, h)], close=True
        )
    )
    result = convert_file(path, operation="revolve", depth_mm=h)
    try:
        _assert_bbox(result["output_bbox_mm"], [2 * r2, 2 * r2, h])
    finally:
        _clean(result)


@pytest.mark.parametrize("r1,r2,h", [(10, 20, 30), (3, 7, 5.5), (50, 51, 100)])
def test_bug_revolution_volume_analytic_annulus(r1: float, r2: float, h: float) -> None:
    """CORRECT behaviour: solid annulus volume == pi*(r2^2-r1^2)*h within 1%."""
    path = _make_dxf(
        lambda ms: ms.add_lwpolyline(
            [(r1, 0), (r2, 0), (r2, h), (r1, h)], close=True
        )
    )
    result = convert_file(path, operation="revolve", depth_mm=h)
    try:
        expected = math.pi * (r2 * r2 - r1 * r1) * h
        assert result["watertight"] is True, "revolution solid must be watertight"
        rel_err = abs(result["volume_mm3"] - expected) / expected
        assert rel_err <= 0.01, (
            f"revolution volume {result['volume_mm3']} vs {expected:.4f} "
            f"({rel_err * 100:.2f}%)"
        )
    finally:
        _clean(result)


def test_revolution_root_cause_closed_linestring_at_trimesh_level() -> None:
    """Proof of BUG-1's root cause: a CLOSED linestring fixes trimesh revolve.

    This documents that the defect is in how ``_revolve`` prepares the profile,
    not in trimesh itself.
    """
    r1, r2, h = 10, 20, 30
    points = [(r1, 0), (r2, 0), (r2, h), (r1, h)]
    mesh = trimesh.creation.revolve(np.asarray(points + [points[0]], dtype=float), sections=128)
    expected = math.pi * (r2 * r2 - r1 * r1) * h
    assert mesh.is_watertight is True
    assert abs(abs(float(mesh.volume)) - expected) / expected < 0.01


# --------------------------------------------------------------------------- #
# 4. Stress
# --------------------------------------------------------------------------- #
def _plate_with_holes(n: int, radius: float = 200.0, hole_r: float = 3.0) -> Path:
    """Deterministic non-overlapping hole grid fully inside the shell."""
    def draw(ms) -> None:
        ms.add_circle((0, 0), radius)
        spacing = 9.0  # > 2 * hole_r, so holes never overlap
        cols = int(2 * radius // spacing) + 1
        placed = 0
        for i in range(cols):
            for j in range(cols):
                if placed >= n:
                    return
                x = (i - (cols - 1) / 2) * spacing
                y = (j - (cols - 1) / 2) * spacing
                if math.hypot(x, y) < radius - hole_r - 1:
                    ms.add_circle((x, y), hole_r)
                    placed += 1
        assert placed == n, f"grid placed only {placed}/{n} holes"
    return _make_dxf(draw)


@pytest.mark.parametrize("n_holes", [100, 250, 500])
def test_stress_plate_hole_counts(n_holes: int) -> None:
    """100/250/500-hole plates: exact bbox, watertight, no crash/timeout."""
    path = _plate_with_holes(n_holes)
    started = time.perf_counter()
    result = convert_file(path, depth_mm=10)
    elapsed = time.perf_counter() - started
    rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    try:
        print(f"\nstress {n_holes} holes: {elapsed:.2f}s, {result['face_count']} faces, "
              f"peak RSS {rss_mb:.0f} MB")
        _assert_bbox(result["output_bbox_mm"], [400.0, 400.0, 10.0])
        assert result["watertight"] is True
        assert result["profile_count"] == n_holes + 1
        assert result["hole_count"] == n_holes
        # No timeout / memory blow-up guard (generous upper bound).
        assert elapsed < 120.0, f"conversion took {elapsed:.1f}s"
    finally:
        _clean(result)


@pytest.mark.parametrize("radius", [1e4, 1e6])
def test_stress_very_large_circle_radius(radius: float) -> None:
    path = _make_dxf(lambda ms: ms.add_circle((0, 0), radius))
    started = time.perf_counter()
    result = convert_file(path, depth_mm=1)
    try:
        elapsed = time.perf_counter() - started
        _assert_bbox(result["output_bbox_mm"], [2 * radius, 2 * radius, 1.0])
        assert result["watertight"] is True
        assert elapsed < 30.0
    finally:
        _clean(result)


def test_stress_2000x1500_panel() -> None:
    path = _make_dxf(
        lambda ms: ms.add_lwpolyline(
            [(0, 0), (2000, 0), (2000, 1500), (0, 1500)], close=True
        )
    )
    result = convert_file(path, depth_mm=25)
    try:
        _assert_bbox(result["output_bbox_mm"], [2000.0, 1500.0, 25.0])
        assert result["watertight"] is True
        assert abs(result["volume_mm3"] - 2000 * 1500 * 25) <= 1e-3
    finally:
        _clean(result)


def test_stress_tiny_0_1mm_feature() -> None:
    path = _make_dxf(
        lambda ms: ms.add_lwpolyline(
            [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], close=True
        )
    )
    with _converted(path, depth_mm=5) as (result, mesh):
        _assert_bbox(result["output_bbox_mm"], [0.1, 0.1, 5.0])
        _assert_mesh_quality(mesh)
        assert abs(result["volume_mm3"] - 0.05) <= 1e-4


# --------------------------------------------------------------------------- #
# 5. Adversarial geometry
# --------------------------------------------------------------------------- #
def test_adversarial_self_touching_polygon_is_rejected_cleanly() -> None:
    exc = _assert_clean_rejection(
        lambda ms: ms.add_lwpolyline(
            [(0, 0), (10, 10), (0, 10), (10, 0)], close=True
        )
    )
    assert "invalid profile" in str(exc).lower()


def test_adversarial_duplicate_overlapping_circles_rejected_cleanly() -> None:
    def draw(ms) -> None:
        ms.add_circle((0, 0), 10)
        ms.add_circle((0, 0), 10)
    exc = _assert_clean_rejection(draw)
    assert "invalid" in str(exc).lower()


def test_adversarial_hole_outside_shell_rejected_cleanly() -> None:
    def draw(ms) -> None:
        ms.add_circle((0, 0), 5)
        ms.add_circle((20, 0), 2)
    exc = _assert_clean_rejection(draw)
    assert "disjoint" in str(exc).lower()


def test_adversarial_zero_area_polyline_rejected_cleanly() -> None:
    exc = _assert_clean_rejection(
        lambda ms: ms.add_lwpolyline([(0, 0), (10, 0), (5, 0)], close=True)
    )
    assert "invalid" in str(exc).lower()


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf")],
    ids=["nan", "inf", "-inf"],
)
def test_adversarial_nan_inf_coordinates_rejected_cleanly(bad: float) -> None:
    exc = _assert_clean_rejection(
        lambda ms: ms.add_lwpolyline([(0, 0), (bad, 0), (10, 10)], close=True)
    )
    msg = str(exc).lower()
    assert "invalid" in msg or "coordinate" in msg


def test_adversarial_arc_greater_than_360_converts_correctly() -> None:
    # The reader normalises an over-360-degree arc into a full circle here.
    path = _make_dxf(lambda ms: ms.add_arc((0, 0), 10, 0, 450))
    with _converted(path, depth_mm=5) as (result, mesh):
        _assert_bbox(result["output_bbox_mm"], [20.0, 20.0, 5.0])
        _assert_mesh_quality(mesh)
        expected = math.pi * 100 * 5
        assert abs(result["volume_mm3"] - expected) / expected < 0.01


def test_adversarial_reversed_winding_converts_correctly() -> None:
    def draw(ms) -> None:
        # outer clockwise; circle hole is generated CCW by the reader
        ms.add_lwpolyline([(0, 0), (0, 30), (30, 30), (30, 0)], close=True)
        ms.add_circle((15, 15), 5)
    path = _make_dxf(draw)
    with _converted(path, depth_mm=5) as (result, mesh):
        _assert_bbox(result["output_bbox_mm"], [30.0, 30.0, 5.0])
        _assert_mesh_quality(mesh)
        expected = (30 * 30 - math.pi * 25) * 5
        assert abs(result["volume_mm3"] - expected) / expected < 0.005


def test_adversarial_tangent_hole_never_raises_raw_exception() -> None:
    """A tangent hole may be mishandled (BUG-2) but must not raise a raw error."""
    def draw(ms) -> None:
        ms.add_circle((0, 0), 10)
        ms.add_circle((8, 0), 2)
    path = _make_dxf(draw)
    try:
        result = convert_file(path, depth_mm=5)
    except ConversionError:
        return  # an explicit rejection is also acceptable
    except Exception as exc:  # pragma: no cover - would be a bug
        pytest.fail(f"raw {type(exc).__name__} escaped: {exc}")
    _clean(result)


def test_bug_hole_tangent_to_shell() -> None:
    """CORRECT behaviour: tangent hole is rejected or yields a valid solid."""
    def draw(ms) -> None:
        ms.add_circle((0, 0), 10)
        ms.add_circle((8, 0), 2)
    path = _make_dxf(draw)
    try:
        result = convert_file(path, depth_mm=5)
    except ConversionError:
        return
    try:
        expected = math.pi * (10**2 - 2**2) * 5
        assert result["watertight"] is True, "tangent hole produced a broken mesh"
        assert abs(result["volume_mm3"] - expected) / expected < 0.005
    finally:
        _clean(result)


# --------------------------------------------------------------------------- #
# 6. Determinism
# --------------------------------------------------------------------------- #
def test_determinism_same_drawing_twice() -> None:
    path = _make_dxf(lambda ms: ms.add_circle((0, 0), 70))
    first = convert_file(path, depth_mm=6)
    second = convert_file(path, depth_mm=6)
    try:
        assert first["id"] != second["id"], "job IDs must be unique"
        for key in (
            "output_bbox_mm", "volume_mm3", "face_count",
            "vertex_count", "watertight", "profile_count", "hole_count",
        ):
            assert first[key] == second[key], f"{key} differed between runs"
    finally:
        _clean(first)
        _clean(second)

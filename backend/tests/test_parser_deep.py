"""Deep parser and export-format tests for the vector 2D→3D converter."""

from __future__ import annotations

import struct
from pathlib import Path

import ezdxf
import pytest
import trimesh
from pygltflib import GLTF2

from app.convert.converter import convert_file
from app.convert.exporters import job_directory
from app.convert.geometry import ConversionError


def write_svg(path: Path, body: str) -> Path:
    # `body` starts with the remaining <svg> attributes followed by child tags.
    # Insert the opening tag's closing '>' before the first child element.
    marker = next(
        (body.find(tag) for tag in ("<path", "<circle", "<rect") if body.find(tag) >= 0),
        -1,
    )
    if marker > 0 and body[marker - 1] != ">":
        body = body[:marker].rstrip() + ">" + body[marker:]
    if marker == -1:
        body = body.rstrip() + ">"
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" ' + body + "</svg>")
    return path


def write_dxf(path: Path, units: int = 4, build=None) -> Path:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = units
    if build:
        build(doc.modelspace(), doc)
    doc.saveas(str(path))
    return path


def rectangle(msp, x=0.0, y=0.0, w=100.0, h=60.0):
    msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True)


# ---- SVG edge cases ---------------------------------------------------------

def test_svg_viewbox_offset_is_ignored_for_extents(tmp_path):
    p = write_svg(tmp_path / "offset.svg",
        'viewBox="100 200 200 100" width="200mm" height="100mm" '
        '<path d="M100 200 H300 V300 H100 Z"/>')
    assert convert_file(p, depth_mm=5)["output_bbox_mm"] == [200.0, 100.0, 5.0]


def test_svg_aspect_mismatch_warns(tmp_path):
    p = write_svg(tmp_path / "aspect.svg",
        'viewBox="0 0 200 100" width="200mm" height="300mm" '
        '<path d="M0 0 H200 V100 H0 Z"/>')
    result = convert_file(p, depth_mm=5)
    assert result["output_bbox_mm"] == [200.0, 100.0, 5.0]
    assert any("different scales" in w for w in result["warnings"])


def test_svg_unitless_width_uses_px_at_96dpi(tmp_path):
    p = write_svg(tmp_path / "px.svg",
        'viewBox="0 0 200 100" width="200" height="100" '
        '<path d="M0 0 H200 V100 H0 Z"/>')
    result = convert_file(p, depth_mm=5)
    expected = 200 * 25.4 / 96
    assert result["output_bbox_mm"][0] == pytest.approx(expected, abs=0.01)


def test_svg_percentage_width_falls_back_with_warning(tmp_path):
    p = write_svg(tmp_path / "pct.svg",
        'viewBox="0 0 200 100" width="100%" height="100%" '
        '<path d="M0 0 H200 V100 H0 Z"/>')
    result = convert_file(p, depth_mm=5)
    assert result["output_bbox_mm"] == [200.0, 100.0, 5.0]
    assert any("could not be resolved" in w for w in result["warnings"])


def test_svg_without_viewbox_assumes_px(tmp_path):
    p = write_svg(tmp_path / "novb.svg",
        'width="200mm" height="100mm" <path d="M0 0 H200 V100 H0 Z"/>')
    result = convert_file(p, depth_mm=5)
    assert any("no viewBox" in w for w in result["warnings"])
    assert result["output_bbox_mm"][0] == pytest.approx(200 * 25.4 / 96, abs=0.01)


def test_svg_bezier_and_arc_curves_are_flattened(tmp_path):
    bezier = write_svg(tmp_path / "bezier.svg",
        'viewBox="0 0 100 100" width="100mm" height="100mm" '
        '<path d="M0 0 C 0 100, 100 100, 100 0 L 100 0 Z"/>')
    assert convert_file(bezier, depth_mm=5)["output_bbox_mm"] == pytest.approx(
        [100.0, 75.0, 5.0], abs=0.05
    )
    arc = write_svg(tmp_path / "arc.svg",
        'viewBox="0 0 100 100" width="100mm" height="100mm" '
        '<path d="M0 0 A 50 50 0 0 1 100 0 L 100 20 L 0 20 Z"/>')
    box = convert_file(arc, depth_mm=5)["output_bbox_mm"]
    assert box[0] == pytest.approx(100.0, abs=0.05)
    assert box[1] > 60


def test_svg_negative_coordinates(tmp_path):
    p = write_svg(tmp_path / "neg.svg",
        'viewBox="-50 -50 100 100" width="100mm" height="100mm" '
        '<path d="M-50 -50 H50 V50 H-50 Z"/>')
    assert convert_file(p, depth_mm=5)["output_bbox_mm"] == [100.0, 100.0, 5.0]


def test_svg_empty_is_rejected(tmp_path):
    with pytest.raises(ConversionError, match="no vector paths"):
        convert_file(write_svg(tmp_path / "empty.svg", ""), depth_mm=5)


# ---- DXF edge cases ---------------------------------------------------------

def test_dxf_unsupported_entities_warn_but_do_not_break(tmp_path):
    def build(msp, doc):
        rectangle(msp)
        msp.add_ellipse((50, 30), (20, 0), 0.5, 0, 6.283)
        msp.add_text("NOTE", dxfattribs={"height": 2})
        block = doc.blocks.new("B")
        block.add_line((0, 0), (10, 10))
        msp.add_blockref("B", (5, 5))

    result = convert_file(write_dxf(tmp_path / "misc.dxf", build=build), depth_mm=5)
    assert result["output_bbox_mm"] == [100.0, 60.0, 5.0]
    assert any("ELLIPSE" in w for w in result["warnings"])


def test_dxf_full_circle_arc_has_exact_diameter(tmp_path):
    p = write_dxf(tmp_path / "arc360.dxf", build=lambda m, d: m.add_arc((0, 0), 50, 0, 360))
    assert convert_file(p, depth_mm=5)["output_bbox_mm"] == pytest.approx(
        [100.0, 100.0, 5.0], abs=0.01
    )


def test_dxf_unknown_insunits_assumes_mm(tmp_path):
    p = write_dxf(tmp_path / "weird.dxf", units=99, build=lambda m, d: rectangle(m))
    result = convert_file(p, depth_mm=5)
    assert "assumed mm" in result["source_units"]
    assert result["output_bbox_mm"] == [100.0, 60.0, 5.0]


def test_dxf_large_coordinate_offset_preserves_dimensions(tmp_path):
    def build(m, d):
        m.add_lwpolyline([(1e6, 1e6), (1e6 + 100, 1e6), (1e6 + 100, 1e6 + 60),
                          (1e6, 1e6 + 60)], close=True)
    assert convert_file(write_dxf(tmp_path / "huge.dxf", build=build), depth_mm=5)[
        "output_bbox_mm"
    ] == pytest.approx([100.0, 60.0, 5.0], abs=0.01)


def test_dxf_old_style_polyline(tmp_path):
    p = write_dxf(tmp_path / "r12.dxf",
                  build=lambda m, d: m.add_polyline2d(
                      [(0, 0), (80, 0), (80, 40), (0, 40)], close=True))
    assert convert_file(p, depth_mm=5)["output_bbox_mm"] == [80.0, 40.0, 5.0]


@pytest.mark.parametrize("builder", [
    lambda m, d: (rectangle(m, 0, 0, 100, 100),
                  m.add_circle((50, 50), 20), m.add_circle((50, 50), 20)),
    lambda m, d: (rectangle(m, 0, 0, 100, 100), m.add_circle((0, 50), 20)),
    lambda m, d: m.add_lwpolyline([(0, 0), (10, 0), (20, 0)], close=True),
])
def test_dxf_degenerate_geometry_rejected(tmp_path, builder):
    with pytest.raises(ConversionError):
        convert_file(write_dxf(tmp_path / "bad.dxf", build=builder), depth_mm=5)


# ---- Export formats and determinism ----------------------------------------

def test_glb_spec_accessor_matches_bbox():
    result = convert_file(
        Path(__file__).resolve().parents[2] / "tests/fixtures/authored/plate_100x60_holes.dxf",
        depth_mm=8,
    )
    glb = job_directory(result["id"]) / f"{result['id']}.glb"
    gltf = GLTF2().load(str(glb))
    assert gltf.asset.version == "2.0"
    vec3 = [a for a in gltf.accessors if a.type == "VEC3"]
    assert vec3
    position = max(vec3, key=lambda a: a.count)
    span = [round(mx - mn, 4) for mn, mx in zip(position.min, position.max, strict=False)]
    assert span == pytest.approx(result["output_bbox_mm"], abs=0.01)


def test_stl_binary_header_and_triangle_count():
    result = convert_file(
        Path(__file__).resolve().parents[2] / "tests/fixtures/authored/bracket_L_80x50.dxf",
        depth_mm=10,
    )
    stl = job_directory(result["id"]) / f"{result['id']}.stl"
    raw = stl.read_bytes()
    triangles = struct.unpack("<I", raw[80:84])[0]
    assert 84 + triangles * 50 == len(raw)
    assert triangles == result["face_count"]


def test_obj_and_stl_reload_with_same_extents():
    result = convert_file(
        Path(__file__).resolve().parents[2] / "tests/fixtures/authored/flange_od200_8holes.dxf",
        depth_mm=15,
    )
    for fmt in ("obj", "stl"):
        mesh = trimesh.load(job_directory(result["id"]) / f"{result['id']}.{fmt}", force="mesh")
        assert mesh.extents == pytest.approx(result["output_bbox_mm"], abs=0.01)


def test_conversion_is_deterministic():
    source = Path(__file__).resolve().parents[2] / "tests/fixtures/authored/lines_rect_120x80.dxf"
    first = convert_file(source, depth_mm=6)
    second = convert_file(source, depth_mm=6)
    for key in ("output_bbox_mm", "volume_mm3", "face_count", "vertex_count", "watertight"):
        assert first[key] == second[key]
    assert first["id"] != second["id"]

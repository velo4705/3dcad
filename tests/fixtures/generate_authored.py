#!/usr/bin/env python3
"""Generate a reproducible corpus of measured 2D CAD diagrams for converter tests.

Every file is authored with exact geometry and an expected 3D bounding box in
`expected.json`. Run with the backend venv so ezdxf is available:
    python tests/fixtures/generate_authored.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import ezdxf

HERE = Path(__file__).resolve().parent
OUT = HERE / "authored"
OUT.mkdir(parents=True, exist_ok=True)

expectations: dict[str, dict] = {}


def new_doc(units: int = 4) -> tuple[ezdxf.Document, object]:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = units
    return doc, doc.modelspace()


def add_rect(msp, x: float, y: float, w: float, h: float, closed: bool = True):
    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    msp.add_lwpolyline(pts, close=closed)
    return pts


def save(doc, name: str, expected: list[float], **kwargs):
    path = OUT / name
    doc.saveas(str(path))
    expectations[name] = {"expected_bbox_mm": expected, **kwargs}


def circle_points(cx, cy, r, n=1024):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


# 1. Plate with two holes and declared dimensions.
doc, msp = new_doc()
add_rect(msp, 0, 0, 100, 60)
msp.add_circle((25, 30), 5)
msp.add_circle((75, 30), 4)
msp.add_linear_dim(base=(50, -12), p1=(0, 0), p2=(100, 0), angle=0,
                   dimstyle="EZDXF", override={"dimtxt": 2.5}).render()
msp.add_linear_dim(base=(112, 30), p1=(100, 0), p2=(100, 60), angle=90,
                   dimstyle="EZDXF", override={"dimtxt": 2.5}).render()
msp.add_diameter_dim(center=(25, 30), radius=5, angle=45, dimstyle="EZDXF").render()
msp.add_diameter_dim(center=(75, 30), radius=4, angle=45, dimstyle="EZDXF").render()
save(doc, "plate_100x60_holes.dxf", [100.0, 60.0, 8.0], depth_mm=8.0, operation="extrude",
     note="100x60 plate, holes dia10 and dia8; DIMENSIONs for 100, 60, dia10, dia8")

# 2. Flange OD200 with 8 holes on PCD160.
doc, msp = new_doc()
msp.add_circle((0, 0), 100)
for i in range(8):
    a = 2 * math.pi * i / 8
    msp.add_circle((80 * math.cos(a), 80 * math.sin(a)), 6)
save(doc, "flange_od200_8holes.dxf", [200.0, 200.0, 15.0], depth_mm=15.0, operation="extrude",
     note="OD200 flange, 8x dia12 holes on PCD160")

# 3. L bracket profile.
doc, msp = new_doc()
msp.add_lwpolyline([(0, 0), (80, 0), (80, 6), (6, 6), (6, 50), (0, 50)], close=True)
save(doc, "bracket_L_80x50.dxf", [80.0, 50.0, 10.0], depth_mm=10.0, operation="extrude",
     note="L bracket 80x50 with 6 mm wall")

# 4. Stepped shaft for revolution (x=radius, y=axial).
doc, msp = new_doc()
msp.add_lwpolyline([(0, 0), (10, 0), (10, 20), (15, 20), (15, 45), (8, 45), (8, 70), (0, 70)], close=True)
save(doc, "shaft_stepped_revolve.dxf", [30.0, 30.0, 70.0], depth_mm=10.0, operation="revolve",
     note="stepped shaft, max radius 15 mm; trimesh revolve places the 70 mm axis along Z")

# 5. Inch units.
doc, msp = new_doc(1)
add_rect(msp, 0, 0, 4, 2)
save(doc, "inch_plate_4x2.dxf", [101.6, 50.8, 12.7], depth_mm=12.7, operation="extrude",
     note="4 x 2 inch plate, depth 0.5 inch")

# 6. Centimetre units.
doc, msp = new_doc(5)
add_rect(msp, 0, 0, 12, 8)
save(doc, "cm_plate_12x8.dxf", [120.0, 80.0, 20.0], depth_mm=20.0, operation="extrude",
     note="12 x 8 cm plate")

# 7. Metre units.
doc, msp = new_doc(6)
add_rect(msp, 0, 0, 0.3, 0.2)
save(doc, "m_plate_030x020.dxf", [300.0, 200.0, 50.0], depth_mm=50.0, operation="extrude",
     note="0.3 x 0.2 m panel")

# 8. Unitless drawing needing an override.
doc, msp = new_doc(0)
add_rect(msp, 0, 0, 50, 30)
save(doc, "unitless_override.dxf", [500.0, 300.0, 20.0], depth_mm=20.0,
     operation="extrude", unit_override="cm", note="no $INSUNITS; override cm")

# 9. Rectangle built from four separate LINE entities (edge chaining).
doc, msp = new_doc()
corners = [(0, 0), (120, 0), (120, 80), (0, 80)]
for i in range(4):
    msp.add_line(corners[i], corners[(i + 1) % 4])
save(doc, "lines_rect_120x80.dxf", [120.0, 80.0, 6.0], depth_mm=6.0, operation="extrude",
     note="four disconnected LINE entities forming 120x80 rectangle")

# 10. Slot made of two arcs and two lines.
doc, msp = new_doc()
msp.add_arc((0, 20), 20, 90, 270)
msp.add_arc((80, 20), 20, 270, 90)
msp.add_line((0, 0), (80, 0))
msp.add_line((80, 40), (0, 40))
save(doc, "arc_slot_120x40.dxf", [120.0, 40.0, 10.0], depth_mm=10.0, operation="extrude",
     note="obround slot: two R20 arcs + two 80 mm lines")

# 11. Tiny feature.
doc, msp = new_doc()
add_rect(msp, 0, 0, 1, 1)
save(doc, "micro_1x1.dxf", [1.0, 1.0, 0.5], depth_mm=0.5, operation="extrude",
     note="1x1 mm micro feature")

# 12. Large panel.
doc, msp = new_doc()
add_rect(msp, 0, 0, 2000, 1500)
save(doc, "large_2000x1500.dxf", [2000.0, 1500.0, 25.0], depth_mm=25.0, operation="extrude",
     note="2000x1500 mm large panel")

# 13. Perforated plate (48 holes).
doc, msp = new_doc()
add_rect(msp, 0, 0, 500, 300)
for row in range(6):
    for col in range(8):
        msp.add_circle((35 + col * 60, 30 + row * 48), 5)
save(doc, "many_holes_48.dxf", [500.0, 300.0, 12.0], depth_mm=12.0, operation="extrude",
     note="500x300 plate with 48 dia10 holes")

# 14. Self-intersecting outline — must be rejected.
doc, msp = new_doc()
msp.add_lwpolyline([(0, 0), (100, 100), (0, 100), (100, 0)], close=True)
save(doc, "invalid_bowtie.dxf", None, depth_mm=5.0, operation="extrude",
     expect_error=True, note="self-intersecting bowtie; must be rejected")

# 15. Open outline — must be rejected.
doc, msp = new_doc()
add_rect(msp, 0, 0, 100, 50, closed=False)
save(doc, "invalid_open.dxf", None, depth_mm=5.0, operation="extrude",
     expect_error=True, note="three-sided open rectangle; must be rejected")

# 16. Empty drawing — must be rejected.
doc, msp = new_doc()
save(doc, "invalid_empty.dxf", None, depth_mm=5.0, operation="extrude",
     expect_error=True, note="no entities; must be rejected")

# 17. Override beats declared units.
doc, msp = new_doc(4)
add_rect(msp, 0, 0, 2, 1)
save(doc, "override_beats_declared.dxf", [50.8, 25.4, 10.0], depth_mm=10.0,
     operation="extrude", unit_override="in",
     note="drawing says mm but override 'in' must win")

# ---- SVG drawings -----------------------------------------------------------

def svg(name, viewbox, width, height, body, expected, **kwargs):
    text = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}" '
            f'width="{width}" height="{height}">{body}</svg>')
    (OUT / name).write_text(text)
    expectations[name] = {"expected_bbox_mm": expected, **kwargs}


svg("panel_240x120.svg", "0 0 240 120", "240mm", "120mm",
    '<path d="M0 0 H240 V120 H0 Z"/>', [240.0, 120.0, 8.0],
    depth_mm=8.0, operation="extrude", note="240x120 mm SVG panel")

svg("svg_4in.svg", "0 0 400 200", "4in", "2in",
    '<path d="M0 0 H400 V200 H0 Z"/>', [101.6, 50.8, 6.0],
    depth_mm=6.0, operation="extrude", note="4x2 inch SVG panel")

svg("svg_12cm.svg", "0 0 120 90", "12cm", "9cm",
    '<path d="M0 0 H120 V90 H0 Z"/>', [120.0, 90.0, 5.0],
    depth_mm=5.0, operation="extrude", note="12x9 cm SVG panel")

svg("svg_circle.svg", "0 0 100 100", "100mm", "100mm",
    '<circle cx="50" cy="50" r="40"/>', [80.0, 80.0, 10.0],
    depth_mm=10.0, operation="extrude", note="SVG circle dia80 mm")

svg("svg_plate_with_hole.svg", "0 0 160 100", "160mm", "100mm",
    '<path d="M0 0 H160 V100 H0 Z"/><circle cx="80" cy="50" r="20"/>',
    [160.0, 100.0, 8.0], depth_mm=8.0, operation="extrude",
    note="160x100 SVG plate with dia40 hole")

(OUT / "expected.json").write_text(json.dumps(expectations, indent=2, sort_keys=True) + "\n")
print(f"Generated {len(expectations)} diagrams in {OUT}")

"""Local-only: trace every dataset image into a measured DXF and mesh."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.convert.raster_tracer import trace_raster, to_spec  # noqa: E402
from app.convert.spec_author import author_dxf  # noqa: E402
from app.convert.converter import convert_file  # noqa: E402

DIMS = json.loads((ROOT / "local_test/dims.json").read_text())
IMAGES = ROOT / "datasets"
OUT = ROOT / "local_test/traced"
OUT.mkdir(parents=True, exist_ok=True)

rows = []
for name, (width, height, depth) in DIMS.items():
    path = IMAGES / name
    try:
        traced = trace_raster(str(path), width, height)
        spec = to_spec(traced, depth, path.stem)
        dxf = OUT / f"{path.stem}.dxf"
        author_dxf(spec, dxf)
        result = convert_file(dxf, operation="extrude", depth_mm=depth)
        rows.append({
            "image": name,
            "status": "converted",
            "outer_points": len(traced.outer_mm),
            "holes": len(traced.holes_mm),
            "bbox": result["output_bbox_mm"],
            "watertight": result["watertight"],
            "id": result["id"],
        })
    except Exception as exc:
        rows.append({"image": name, "status": "failed", "detail": f"{type(exc).__name__}: {exc}"})

(ROOT / "local_test/trace_report.json").write_text(json.dumps(rows, indent=2))
for row in rows:
    if row["status"] == "converted":
        print(f"PASS {row['image'][:42]:42} pts={row['outer_points']:3} holes={row['holes']} "
              f"bbox={row['bbox']} wt={row['watertight']}")
    else:
        print(f"FAIL {row['image'][:42]:42} {row['detail'][:120]}")
print(f"\ntraced {sum(r['status']=='converted' for r in rows)}/{len(rows)}")

"""Batch conversion of a raster drawing dataset into measured 3D meshes.

Every image must carry its dimensions, either in a sidecar spec or through the
optional Google vision adapter. Images without readable dimensions are reported
as `needs_dimensions` and are never guessed from pixels.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from PIL import Image

from app.adapters.drawing_spec_adapter import DrawingSpecExtractor
from app.convert.converter import convert_file
from app.convert.exporters import job_directory
from app.convert.spec_author import author_dxf

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".avif"}


def _copy_artifacts(result: dict, destination: Path) -> list[str]:
    source = job_directory(result["id"])
    destination.mkdir(parents=True, exist_ok=True)
    written = []
    for fmt in ("obj", "glb", "stl"):
        artifact = source / f"{result['id']}.{fmt}"
        if artifact.exists():
            shutil.copy2(artifact, destination / f"{result['name']}.{fmt}")
            written.append(fmt)
    (destination / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return written


def process_dataset(
    images_dir: str | Path,
    output_dir: str | Path,
    extractor: DrawingSpecExtractor,
    work_dir: str | Path | None = None,
) -> dict:
    images_root = Path(images_dir)
    out_root = Path(output_dir)
    work_root = Path(work_dir) if work_dir else out_root / "_dxf"
    out_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)

    images = sorted(
        path for path in images_root.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )
    rows: list[dict] = []
    for image in images:
        row = {
            "image": image.name,
            "status": "failed",
            "dimensions": None,
            "expected_bbox_mm": None,
            "output_bbox_mm": None,
            "measurement_error_mm": None,
            "watertight": None,
            "artifacts": [],
            "detail": "",
        }
        try:
            with Image.open(image) as picture:
                row["dimensions"] = list(picture.size)
                picture.verify()
            spec = extractor.extract(image)
            authored = author_dxf(spec, work_root / f"{image.stem}.dxf")
            result = convert_file(
                authored["dxf"],
                operation=authored["operation"],
                depth_mm=authored["depth_mm"],
                name=image.stem,
                source_filename=image.name,
            )
            expected = authored["expected_bbox_mm"]
            bbox = result["output_bbox_mm"]
            error = result["measurement_error_mm"]
            ok = (
                all(abs(a - b) <= 0.05 for a, b in zip(bbox, expected, strict=False))
                and result["watertight"] is True
                and (error is None or abs(error) <= 0.01)
            )
            written = _copy_artifacts(result, out_root / image.stem)
            row.update({
                "status": "converted" if ok else "mismatch",
                "expected_bbox_mm": expected,
                "output_bbox_mm": bbox,
                "measurement_error_mm": error,
                "watertight": result["watertight"],
                "artifacts": written,
                "detail": "" if ok else "measured mesh differs from the drawing spec",
            })
        except Exception as exc:
            message = str(exc)
            if "spec" in message.lower() or "dimension" in message.lower():
                row["status"] = "needs_dimensions"
            row["detail"] = message
        rows.append(row)

    report = {
        "source": extractor.name,
        "images": len(rows),
        "converted": sum(r["status"] == "converted" for r in rows),
        "mismatches": sum(r["status"] == "mismatch" for r in rows),
        "needs_dimensions": sum(r["status"] == "needs_dimensions" for r in rows),
        "failed": sum(r["status"] == "failed" for r in rows),
        "rows": rows,
    }
    (out_root / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    with (out_root / "report.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "image", "status", "dimensions", "expected_bbox_mm", "output_bbox_mm",
            "measurement_error_mm", "watertight", "artifacts", "detail",
        ])
        writer.writeheader()
        writer.writerows(rows)
    return report

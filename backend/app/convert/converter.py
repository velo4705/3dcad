"""Orchestration: parse -> build -> verify -> export -> result metadata.

This module never talks HTTP or the database. It returns a plain dictionary
that matches the frontend's ``ConversionResult`` contract exactly; persistence
is handled by :mod:`app.services.conversion_service`.
"""

from __future__ import annotations

import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.convert.dxf_reader import read_dxf
from app.convert.exporters import download_urls, export_mesh, job_directory, verify_exports
from app.convert.geometry import (
    ConversionError,
    build_solid,
    measurement_error_mm,
    mesh_metrics,
    profiles_bbox_mm,
)
from app.convert.svg_reader import read_svg

VECTOR_EXTENSIONS = frozenset({".dxf", ".svg"})
_RASTER_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF8", b"BM", b"RIFF")
_RASTER_MESSAGE = (
    "raster image is not a vector drawing; supply DXF or SVG for metric conversion"
)


def new_job_id() -> str:
    """Generate a collision-resistant conversion id, e.g. ``CNV-A1B2C3D4``."""
    return f"CNV-{uuid.uuid4().hex[:8].upper()}"


def looks_like_raster(content: bytes) -> bool:
    """Detect common image signatures regardless of the declared extension."""
    return any(content.startswith(signature) for signature in _RASTER_MAGIC)


def convert_file(
    path: str | Path,
    *,
    operation: str = "extrude",
    depth_mm: float = 10.0,
    unit_override: str | None = None,
    name: str | None = None,
    job_id: str | None = None,
    source_filename: str | None = None,
) -> dict:
    """Convert one vector drawing into a verified solid plus result metadata."""
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix not in VECTOR_EXTENSIONS:
        if looks_like_raster(source.read_bytes()[:16]):
            raise ConversionError(_RASTER_MESSAGE)
        raise ConversionError(
            f"unsupported file type '{suffix or 'none'}'; "
            "supply DXF or SVG for metric conversion"
        )
    if looks_like_raster(source.read_bytes()[:16]):
        raise ConversionError(_RASTER_MESSAGE)

    if suffix == ".dxf":
        drawing = read_dxf(source, unit_override=unit_override)
    else:
        drawing = read_svg(source)

    warnings = list(drawing.warnings)
    if unit_override and suffix == ".svg":
        warnings.append(
            "unit_override is ignored for SVG; scale comes from viewBox and width/height"
        )

    closed = [profile for profile in drawing.profiles if profile.closed]
    if not closed:
        if any(not profile.closed for profile in drawing.profiles):
            raise ConversionError("profile is not closed; cannot build a solid")
        raise ConversionError("no vector profiles found in drawing")

    source_dimensions = profiles_bbox_mm(closed)
    mesh = build_solid(drawing.profiles, operation, depth_mm)
    metrics = mesh_metrics(mesh)

    error = measurement_error_mm(
        drawing.declared_dimensions_mm, source_dimensions, drawing.features_mm
    )
    if error is not None and error > 0.1:
        warnings.append(
            f"declared DXF dimensions differ from derived geometry by up to {error} mm"
        )

    resolved_id = job_id or new_job_id()
    job_dir = job_directory(resolved_id)
    directory_existed = job_dir.exists()
    try:
        artifacts = export_mesh(mesh, resolved_id)
        verify_exports(mesh, artifacts)
    except Exception:
        # A failed conversion must not leave orphaned .obj/.glb/.stl files.
        if not directory_existed:
            shutil.rmtree(job_dir, ignore_errors=True)
        raise

    return {
        "id": resolved_id,
        "name": name or source.stem,
        "source_filename": source_filename or source.name,
        "source_format": suffix[1:],
        "operation": operation,
        "status": "completed",
        "source_units": drawing.source_units,
        "unit_scale_to_mm": round(drawing.scale, 8),
        "source_dimensions_mm": source_dimensions,
        "output_bbox_mm": metrics["output_bbox_mm"],
        "declared_dimensions_mm": [
            round(float(value), 4) for value in drawing.declared_dimensions_mm
        ],
        "measurement_error_mm": error,
        "depth_mm": float(depth_mm),
        "profile_count": len(closed),
        "hole_count": max(0, len(closed) - 1) if operation == "extrude" else 0,
        "vertex_count": metrics["vertex_count"],
        "face_count": metrics["face_count"],
        "watertight": metrics["watertight"],
        "volume_mm3": metrics["volume_mm3"],
        "warnings": warnings,
        "created_at": datetime.now(UTC).isoformat(),
        "downloads": download_urls(resolved_id),
    }


def convert_bytes(content: bytes, filename: str, **kwargs) -> dict:
    """Convert uploaded bytes; useful for tests and in-process callers."""
    suffix = Path(filename or "").suffix.lower() or ".dxf"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    try:
        return convert_file(
            temporary,
            source_filename=Path(filename or temporary.name).name,
            **kwargs,
        )
    finally:
        temporary.unlink(missing_ok=True)

"""Export converted meshes and resolve conversion-job artifact paths."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import trimesh

from app.convert.geometry import ConversionError
from app.core.config import settings

EXPORT_FORMATS = ("obj", "glb", "stl")
MEDIA_TYPES = {
    "obj": "text/plain",
    "glb": "model/gltf-binary",
    "stl": "model/stl",
}
_JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def validate_job_id(job_id: str) -> str:
    """Reject ids containing path separators or traversal segments."""
    if not job_id or not _JOB_ID_RE.fullmatch(str(job_id)):
        raise ConversionError("invalid conversion id")
    return str(job_id)


def conversions_dir() -> Path:
    """Root directory for conversion artifacts (under the configured data dir)."""
    return settings.data_dir / "conversions"


def job_directory(job_id: str) -> Path:
    """Directory holding one job's ``result.json`` and mesh artifacts."""
    return conversions_dir() / validate_job_id(job_id)


def export_mesh(mesh: trimesh.Trimesh, job_id: str) -> dict[str, Path]:
    """Write OBJ/GLB/STL files for a job and return their paths."""
    directory = job_directory(job_id)
    directory.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for fmt in EXPORT_FORMATS:
        path = directory / f"{validate_job_id(job_id)}.{fmt}"
        try:
            mesh.export(str(path))
        except Exception as exc:
            raise ConversionError(f"could not export {fmt.upper()} mesh: {exc}") from exc
        paths[fmt] = path
    return paths


def verify_exports(
    mesh: trimesh.Trimesh, paths: dict[str, Path], tolerance_mm: float = 0.01
) -> None:
    """Reload exported files and confirm their bbox matches the source mesh."""
    for fmt, path in paths.items():
        try:
            reloaded = trimesh.load(path, force="mesh")
        except Exception as exc:
            raise ConversionError(f"could not read back exported {fmt.upper()}: {exc}") from exc
        if not np.allclose(reloaded.extents, mesh.extents, atol=tolerance_mm):
            raise ConversionError(
                f"{fmt.upper()} round-trip changed the bounding box: "
                f"{reloaded.extents} != {mesh.extents}"
            )


def download_urls(job_id: str) -> dict[str, str]:
    """REST paths for a job's exported artifacts."""
    safe_id = validate_job_id(job_id)
    return {
        fmt: f"/api/v1/conversion/{safe_id}/download/{fmt}" for fmt in EXPORT_FORMATS
    }

"""Deterministic mesh cleanup for photogrammetry output.

Trimesh is always available in the worker. Blender is optional: when installed,
the headless script in ``backend/blender/cleanup.py`` performs voxel remesh,
smoothing and decimation. Both paths are deterministic and local.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import trimesh

BLENDER_SCRIPT = Path(__file__).resolve().parents[2] / "blender" / "cleanup.py"


def cleanup_trimesh(
    mesh: trimesh.Trimesh,
    *,
    target_faces: int | None = None,
    smooth: bool = True,
) -> tuple[trimesh.Trimesh, dict]:
    """Repair, smooth and optionally decimate a mesh without Blender."""
    if mesh.is_empty or len(mesh.faces) == 0:
        raise ValueError("cannot clean an empty mesh")
    result = mesh.copy()
    result.merge_vertices()
    result.update_faces(result.nondegenerate_faces())
    trimesh.repair.fill_holes(result)
    result.fix_normals()

    if smooth and len(result.faces) > 8:
        trimesh.smoothing.filter_taubin(result, iterations=3)

    if target_faces and target_faces > 0 and len(result.faces) > target_faces:
        result = result.simplify_quadric_decimation(face_count=target_faces)
        result.fix_normals()

    meta = {
        "engine": "trimesh",
        "watertight": bool(result.is_watertight),
        "faces": int(len(result.faces)),
        "vertices": int(len(result.vertices)),
    }
    return result, meta


def _find_blender() -> str | None:
    """Locate Blender: explicit override, PATH, then common NixOS profile paths."""
    configured = os.environ.get("BLENDER_BIN")
    if configured and Path(configured).exists():
        return configured
    found = shutil.which("blender")
    if found:
        return found
    for candidate in (
        Path.home() / ".nix-profile" / "bin" / "blender",
        Path("/run/current-system/sw/bin/blender"),
    ):
        if candidate.exists():
            return str(candidate)
    return None


def cleanup_glb(
    glb_bytes: bytes,
    *,
    target_faces: int | None = None,
    engine: str = "auto",
) -> tuple[bytes, dict]:
    """Clean a GLB payload using Blender when available, else Trimesh."""
    blender = _find_blender()
    if engine == "blender" and not blender:
        raise RuntimeError("Blender is not installed")
    if engine in {"auto", "blender"} and blender and BLENDER_SCRIPT.exists():
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.glb"
            destination = Path(directory) / "output.glb"
            source.write_bytes(glb_bytes)
            command = [
                blender,
                "--background",
                "--factory-startup",
                "--python",
                str(BLENDER_SCRIPT),
                "--",
                str(source),
                str(destination),
                str(target_faces or 0),
            ]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=300)
            if completed.returncode != 0 or not destination.exists():
                raise RuntimeError(completed.stderr[-500:] or "Blender cleanup failed")
            cleaned = destination.read_bytes()
        mesh = trimesh.load(io.BytesIO(cleaned), file_type="glb", force="mesh")
        # glTF splits vertices at UV/normal seams, so index-based watertightness
        # is misleading; report it on the position-welded surface.
        welded = mesh.copy()
        welded.merge_vertices()
        meta = {
            "engine": "blender",
            "watertight": bool(welded.is_watertight),
            "faces": int(len(mesh.faces)),
            "vertices": int(len(mesh.vertices)),
        }
        return cleaned, meta

    mesh = trimesh.load(io.BytesIO(glb_bytes), file_type="glb", force="mesh")
    result, meta = cleanup_trimesh(mesh, target_faces=target_faces)
    buffer = io.BytesIO()
    result.export(buffer, file_type="glb")
    return buffer.getvalue(), meta

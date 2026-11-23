"""Persistence for conversion jobs using JSON metadata (no ORM model needed).

Each job lives at ``data/conversions/{id}/`` with a ``result.json`` metadata
file and its OBJ/GLB/STL artifacts. Reads are defensive: a missing or corrupt
file is treated as "not found" rather than raising into the HTTP layer.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.convert.exporters import conversions_dir, job_directory, validate_job_id
from app.convert.geometry import ConversionError

RESULT_FILENAME = "result.json"
DOWNLOAD_FORMATS = frozenset({"obj", "glb", "stl"})


def save_result(result: dict) -> Path:
    """Persist a conversion result and return the path to its JSON file."""
    directory = job_directory(result["id"])
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / RESULT_FILENAME
    path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return path


def list_results() -> list[dict]:
    """Return all job metadata, newest first."""
    root = conversions_dir()
    if not root.exists():
        return []
    results: list[dict] = []
    for path in root.glob(f"*/{RESULT_FILENAME}"):
        try:
            results.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    results.sort(
        key=lambda item: (str(item.get("created_at", "")), str(item.get("id", ""))),
        reverse=True,
    )
    return results


def get_result(job_id: str) -> dict | None:
    """Return one job's metadata, or ``None`` when it does not exist."""
    try:
        path = job_directory(job_id) / RESULT_FILENAME
    except ConversionError:
        return None
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def artifact_path(job_id: str, fmt: str) -> Path | None:
    """Resolve a job artifact path, or ``None`` if it is missing/invalid."""
    if fmt not in DOWNLOAD_FORMATS:
        return None
    try:
        path = job_directory(job_id) / f"{validate_job_id(job_id)}.{fmt}"
    except ConversionError:
        return None
    return path if path.is_file() else None

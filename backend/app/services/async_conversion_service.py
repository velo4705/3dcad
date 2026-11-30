"""Async conversion job records.

State lives beside the normal conversion artifacts so the status endpoint can
find it without an external queue. This is intentionally simple: a daemon
thread runs the conversion after the HTTP response is returned.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.convert.converter import new_job_id
from app.convert.exporters import job_directory, validate_job_id
from app.convert.geometry import ConversionError

STATUS_FILENAME = "job.json"
INPUT_FILENAME = "input.bin"
ALLOWED_STATUSES = {"pending", "running", "completed", "failed"}


def _status_path(job_id: str) -> Path:
    return job_directory(validate_job_id(job_id)) / STATUS_FILENAME


def create_job(payload: dict[str, Any], content: bytes) -> str:
    """Persist inputs for a new job and return its ID."""
    job_id = new_job_id()
    directory = job_directory(job_id)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / INPUT_FILENAME).write_bytes(content)
    _status_path(job_id).write_text(
        json.dumps(
            {
                "id": job_id,
                "status": "pending",
                "error": None,
                "result_id": None,
                "progress": 0,
                "stage": "queued",
                "message": "Waiting to start",
                "payload": payload,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return job_id


def get_job(job_id: str) -> dict[str, Any] | None:
    """Return a job record, or ``None`` when it does not exist."""
    try:
        path = _status_path(job_id)
    except (ConversionError, ValueError):
        return None
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def set_status(
    job_id: str,
    status: str,
    *,
    error: str | None = None,
    result_id: str | None = None,
) -> None:
    """Atomically update a job's status."""
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"invalid job status: {status}")
    job = get_job(job_id)
    if job is None:
        return
    job["status"] = status
    job["error"] = error
    if result_id is not None:
        job["result_id"] = result_id
    _status_path(job_id).write_text(
        json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def set_progress(job_id: str, stage: str, percent: int, message: str) -> None:
    """Record the current tracing/conversion stage for polling clients."""
    job = get_job(job_id)
    if job is None:
        return
    job["progress"] = max(0, min(100, int(percent)))
    job["stage"] = stage
    job["message"] = message
    _status_path(job_id).write_text(
        json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def input_content(job_id: str) -> bytes:
    """Read the uploaded bytes for a job."""
    try:
        path = job_directory(validate_job_id(job_id)) / INPUT_FILENAME
    except (ConversionError, ValueError) as exc:
        raise FileNotFoundError("job input missing") from exc
    if not path.is_file():
        raise FileNotFoundError("job input missing")
    return path.read_bytes()


def start_worker(job_id: str, runner: Callable[[str], None]) -> None:
    """Start a daemon thread. Local-first; see docs for serverless caveats."""
    thread = threading.Thread(
        target=_worker, args=(job_id, runner), name=f"convert-{job_id}", daemon=True
    )
    thread.start()


def _worker(job_id: str, runner: Callable[[str], None]) -> None:
    set_status(job_id, "running")
    try:
        runner(job_id)
    except Exception as exc:  # noqa: BLE001 - jobs must never hang in "running"
        detail = getattr(exc, "detail", None) or str(exc)
        set_status(job_id, "failed", error=str(detail))

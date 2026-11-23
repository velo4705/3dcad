"""Upload validation: extension allow-lists, size caps, generated names, safe paths.

Uploaded bytes are only ever written as opaque blobs under ``data/uploads``. They are
never executed, interpreted, or used as file paths themselves.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

KNOWLEDGE_EXTENSIONS = frozenset({".pdf", ".txt", ".md"})
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"})

_SAFE_CHARS = re.compile(r"[^A-Za-z0-9._ -]")


class UploadValidationError(ValueError):
    """Raised when an upload fails extension, size, or filename validation."""


def sanitize_filename(filename: str) -> str:
    """Reduce an arbitrary client filename to a safe display basename.

    Handles both Unix and Windows separators and rejects traversal segments by taking
    only the final path component. The returned name is safe to display and store.
    """
    if not filename or "\x00" in filename:
        raise UploadValidationError("A non-empty filename is required")

    normalized = str(filename).replace("\\", "/")
    basename = normalized.rsplit("/", 1)[-1].strip()
    basename = Path(basename).name  # belt-and-braces for OS-specific separators
    cleaned = _SAFE_CHARS.sub("_", basename).strip(" .")
    if not cleaned or cleaned in {".", ".."}:
        raise UploadValidationError("Invalid filename")
    return cleaned[:180]


def validate_upload(
    filename: str,
    size_bytes: int,
    allowed_extensions: frozenset[str] | set[str],
    max_bytes: int,
) -> str:
    """Validate an upload and return its sanitized display name."""
    display_name = sanitize_filename(filename)
    suffix = Path(display_name).suffix.lower()
    if suffix not in allowed_extensions:
        allowed = ", ".join(sorted(allowed_extensions))
        raise UploadValidationError(f"Unsupported file type '{suffix or 'none'}'. Allowed: {allowed}")
    if size_bytes < 0:
        raise UploadValidationError("Invalid content length")
    if size_bytes > max_bytes:
        raise UploadValidationError(
            f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit"
        )
    return display_name


def generate_stored_name(display_name: str) -> str:
    """Create an opaque, collision-resistant storage name preserving only the extension."""
    suffix = Path(display_name).suffix.lower()
    return f"{uuid.uuid4().hex}{suffix}"


def safe_upload_path(directory: Path, stored_name: str) -> Path:
    """Resolve a storage path and guarantee it stays directly inside ``directory``."""
    base = directory.resolve()
    name = str(stored_name)
    parts = Path(name.replace("\\", "/")).parts
    if not name or ".." in parts or "/" in name or "\\" in name or name in {".", ".."}:
        raise UploadValidationError("Upload path contains traversal segments")
    candidate = (base / name).resolve()
    if candidate.parent != base:
        raise UploadValidationError("Resolved upload path escapes the upload directory")
    return candidate


def save_upload(
    directory: Path,
    filename: str,
    content: bytes,
    allowed_extensions: frozenset[str] | set[str],
    max_bytes: int,
) -> tuple[str, Path]:
    """Validate and persist an upload. Returns ``(display_name, stored_path)``."""
    display_name = validate_upload(filename, len(content), allowed_extensions, max_bytes)
    stored_name = generate_stored_name(display_name)
    path = safe_upload_path(directory, stored_name)
    directory.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(content)
    return display_name, path

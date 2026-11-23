"""Upload validation: extensions, size, path traversal and stored names."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.security import (
    KNOWLEDGE_EXTENSIONS,
    UploadValidationError,
    safe_upload_path,
    sanitize_filename,
    validate_upload,
)


def test_extension_size_and_traversal_validation() -> None:
    with pytest.raises(UploadValidationError):
        validate_upload("payload.exe", 10, KNOWLEDGE_EXTENSIONS, 1000)
    with pytest.raises(UploadValidationError):
        validate_upload("manual.pdf", 1001, KNOWLEDGE_EXTENSIONS, 1000)
    with pytest.raises(UploadValidationError):
        sanitize_filename("")

    assert sanitize_filename("../../etc/passwd.txt") == "passwd.txt"
    assert sanitize_filename("..\\..\\windows\\system32\\evil.md") == "evil.md"
    assert validate_upload("../../notes.txt", 100, KNOWLEDGE_EXTENSIONS, 1000) == "notes.txt"

    directory = Path("/tmp/visualiq-uploads")
    assert safe_upload_path(directory, "abc.txt") == directory / "abc.txt"
    with pytest.raises(UploadValidationError):
        safe_upload_path(directory, "../escape.txt")


def test_api_rejects_bad_extension_and_sanitizes_name(client: TestClient) -> None:
    rejected = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("payload.exe", b"MZ\x00\x00", "application/octet-stream")},
    )
    assert rejected.status_code == 400

    accepted = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("../../traversal.txt", b"DEMO traversal file content", "text/plain")},
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["source_name"] == "traversal.txt"


def test_generated_storage_names_are_opaque(client: TestClient) -> None:
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("manual.md", b"# DEMO\n\nSection about greasing.", "text/markdown")},
    )
    assert response.status_code == 201
    document = response.json()
    assert document["source_name"] == "manual.md"
    assert document["id"].startswith("DOC-")

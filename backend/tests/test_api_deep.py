"""Deep adversarial tests for the conversion REST API.

Most cases run in-process through the ``client`` fixture from ``conftest.py``
(isolated temporary data directory). Tests prefixed ``live_`` exercise the
already-running server at ``http://localhost:8000`` and skip cleanly when it is
unreachable. See /tmp/opencode/deep_api_report.md for the observed results and
the explicitly marked BUG-x cases.
"""

from __future__ import annotations

import io
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import ezdxf
import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings

CONVERT_URL = "/api/v1/conversion/convert"
JOBS_URL = "/api/v1/conversion/jobs"
LIVE_BASE = "http://localhost:8000"
# Live server uses the default data dir; the in-process client uses a temp dir.
LIVE_CONVERSIONS = Path(__file__).resolve().parents[1] / "data" / "conversions"


def _simple_dxf() -> bytes:
    """A minimal, valid 10x10 mm closed rectangle ($INSUNITS=4)."""
    document = ezdxf.new("R2010")
    document.header["$INSUNITS"] = 4
    document.modelspace().add_lwpolyline(
        [(0, 0), (10, 0), (10, 10), (0, 10)], close=True
    )
    stream = io.StringIO()
    document.write(stream)
    return stream.getvalue().encode()


def _detail(response: httpx.Response) -> str:
    """Return a printable error detail from any 4xx response."""
    body = response.json()
    detail = body.get("detail", "") if isinstance(body, dict) else str(body)
    return detail if isinstance(detail, str) else json.dumps(detail)


@pytest.fixture(scope="module")
def live() -> httpx.Client:
    """HTTP client for the running backend, or skip if it is not up."""
    try:
        probe = httpx.get(f"{LIVE_BASE}/health", timeout=3.0)
        probe.raise_for_status()
    except Exception as exc:  # pragma: no cover - depends on external server
        pytest.skip(f"live backend unavailable at {LIVE_BASE}: {exc}")
    with httpx.Client(base_url=LIVE_BASE, timeout=60.0) as client:
        yield client


# ---------------------------------------------------------------------------
# 1. Parameter validation
# ---------------------------------------------------------------------------


def test_missing_file_returns_422_with_detail(client: TestClient) -> None:
    response = client.post(CONVERT_URL)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list) and detail
    assert any("file" in str(item.get("loc", "")) for item in detail)


def test_empty_file_returns_400(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL, files={"file": ("empty.dxf", b"", "application/octet-stream")}
    )
    assert response.status_code == 400
    assert "empty" in _detail(response).lower()


@pytest.mark.parametrize("extension", ["txt", "png", "exe", "jpg", "pdf"])
def test_wrong_extension_returns_400(client: TestClient, extension: str) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": (f"payload.{extension}", _simple_dxf(), "application/octet-stream")},
    )
    assert response.status_code == 400
    detail = _detail(response)
    assert detail
    if extension in {"png", "jpg"}:
        assert "vector drawing" in detail
    else:
        assert "unsupported" in detail.lower()


def test_invalid_operation_returns_400(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"operation": "slice"},
    )
    assert response.status_code == 400
    assert "extrude" in _detail(response) and "revolve" in _detail(response)


@pytest.mark.parametrize(
    "value", ["0", "-5", "nan", "NaN", "inf", "-Infinity", "1e309"]
)
def test_nonpositive_or_nonfinite_depth_rejected(
    client: TestClient, value: str
) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"depth_mm": value},
    )
    assert response.status_code == 400, (value, response.text)
    assert "positive number" in _detail(response)


def test_non_numeric_depth_returns_422(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"depth_mm": "abc"},
    )
    assert response.status_code == 422
    assert "float_parsing" in _detail(response)


def test_unit_override_invalid_rejected_but_case_insensitive(
    client: TestClient,
) -> None:
    bad = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"unit_override": "parsecs"},
    )
    assert bad.status_code == 400
    assert "unit_override" in _detail(bad)

    for value in ("mm", "MM", " in ", "INCH"):
        good = client.post(
            CONVERT_URL,
            files={"file": ("plate.dxf", _simple_dxf())},
            data={"unit_override": value},
        )
        assert good.status_code == 201, (value, good.text)


def test_malformed_multipart_without_boundary_returns_400(
    client: TestClient,
) -> None:
    payload = (
        b'--bad\r\nContent-Disposition: form-data; name="file"; '
        b'filename="a.dxf"\r\n\r\n' + _simple_dxf() + b"\r\n--bad--\r\n"
    )
    response = client.post(
        CONVERT_URL,
        content=payload,
        headers={"Content-Type": "multipart/form-data"},
    )
    assert response.status_code == 400
    assert "boundary" in _detail(response).lower()


def test_oversized_upload_returns_400(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("huge.dxf", b"0" * (settings.max_upload_bytes + 1))},
    )
    assert response.status_code == 400
    assert "MB upload limit" in _detail(response)


def test_bug_absurd_depth_1e12_is_rejected(client: TestClient) -> None:
    """A 1e12 mm extrusion is dimensionally absurd and must be a 400/422."""
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"depth_mm": "1e12"},
    )
    assert response.status_code in (400, 422), response.text


def test_bug_empty_unit_override_is_rejected(client: TestClient) -> None:
    """The route's own validation intends to reject an empty override string."""
    response = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"unit_override": ""},
    )
    assert response.status_code in (400, 422), response.text


# ---------------------------------------------------------------------------
# 2. Filename / upload safety
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "filename",
    [
        "../../etc/passwd.dxf",
        "C:\\evil\\a.dxf",
        "  café 坯件.dxf",
        "..\\..\\windows\\system32\\evil.dxf",
    ],
)
def test_traversal_and_odd_filenames_are_sanitized(
    client: TestClient, filename: str
) -> None:
    escape_paths = [
        Path("/etc/passwd.dxf"),
        Path("/passwd.dxf"),
        Path.cwd() / "passwd.dxf",
        Path(__file__).resolve().parents[1] / "passwd.dxf",
    ]
    before = [path.exists() for path in escape_paths]

    response = client.post(
        CONVERT_URL, files={"file": (filename, _simple_dxf(), "application/octet-stream")}
    )
    assert response.status_code == 201, response.text
    source_name = response.json()["source_filename"]
    assert source_name.endswith(".dxf")
    assert "\x00" not in source_name
    assert "/" not in source_name and "\\" not in source_name
    assert ".." not in source_name
    assert [path.exists() for path in escape_paths] == before

    uploads = settings.uploads_dir
    if uploads.exists():
        assert all(
            re.fullmatch(r"[0-9a-f]{32}\.dxf", path.name)
            for path in uploads.glob("*")
        )


def test_raw_null_byte_filename_rejected(client: TestClient) -> None:
    payload = (
        b'--X\r\nContent-Disposition: form-data; name="file"; '
        b'filename="evil\x00.dxf"\r\n\r\n' + _simple_dxf() + b"\r\n--X--\r\n"
    )
    response = client.post(
        CONVERT_URL,
        content=payload,
        headers={"Content-Type": "multipart/form-data; boundary=X"},
    )
    assert response.status_code == 400
    assert "filename" in _detail(response).lower()


def test_httpx_encoded_null_byte_filename_never_lands_on_disk(
    client: TestClient,
) -> None:
    """httpx rewrites NUL to '_00'; either outcome is safe, neither may crash."""
    response = client.post(
        CONVERT_URL, files={"file": ("evil\x00.dxf", _simple_dxf())}
    )
    assert response.status_code in (201, 400), response.text
    if response.status_code == 201:
        assert "\x00" not in response.json()["source_filename"]
        job_id = response.json()["id"]
        assert (settings.data_dir / "conversions" / job_id / "result.json").is_file()


def test_download_rejects_bad_format_and_traversal_id(client: TestClient) -> None:
    created = client.post(CONVERT_URL, files={"file": ("a.dxf", _simple_dxf())})
    assert created.status_code == 201
    job_id = created.json()["id"]

    for fmt in ("json", "exe", "../../etc/passwd"):
        response = client.get(f"/api/v1/conversion/{job_id}/download/{fmt}")
        assert response.status_code == 404

    traversal = client.get("/api/v1/conversion/..%2F..%2Fetc%2Fpasswd")
    assert traversal.status_code == 404


def test_bug_failed_conversion_cleans_artifacts(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rejected conversion should not leave 3 exported files behind."""
    monkeypatch.setattr(
        "app.api.routes.conversion.new_job_id", lambda: "CNV-TESTFAIL"
    )
    response = client.post(
        CONVERT_URL,
        files={"file": ("a.dxf", _simple_dxf())},
        data={"depth_mm": "1e100"},
    )
    assert response.status_code == 400, response.text
    assert not (settings.data_dir / "conversions" / "CNV-TESTFAIL").exists()


# ---------------------------------------------------------------------------
# 3. Magic-byte mislabeling
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 40, "fake.dxf"),
        (b"", "empty.svg"),
        (b"\x00\x01hello world\xff" * 4, "random.dxf"),
    ],
)
def test_mislabeled_non_vector_bytes_rejected(
    client: TestClient, content: bytes, filename: str
) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": (filename, content, "application/octet-stream")},
    )
    assert response.status_code == 400
    assert _detail(response)


def test_dxf_bytes_named_png_rejected_with_raster_message(
    client: TestClient,
) -> None:
    response = client.post(
        CONVERT_URL, files={"file": ("actually_vector.png", _simple_dxf())}
    )
    assert response.status_code == 400
    assert "vector drawing" in _detail(response)


def test_truncated_dxf_rejected(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={"file": ("truncated.dxf", _simple_dxf()[:200])},
    )
    assert response.status_code == 400
    assert "parse" in _detail(response).lower()


def test_svg_without_paths_rejected(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files={
            "file": (
                "empty.svg",
                b'<svg xmlns="http://www.w3.org/2000/svg"></svg>',
                "image/svg+xml",
            )
        },
    )
    assert response.status_code == 400
    assert "no vector paths" in _detail(response).lower()


# ---------------------------------------------------------------------------
# 4. Multiple files in one request (documented observed behaviour)
# ---------------------------------------------------------------------------


def test_multiple_files_same_field_uses_last_one(client: TestClient) -> None:
    """Starlette exposes a list; FastAPI binds the last UploadFile for 'file'."""
    dxf = _simple_dxf()
    response = client.post(
        CONVERT_URL,
        files=[("file", ("first.dxf", dxf)), ("file", ("second.dxf", dxf))],
    )
    assert response.status_code == 201, response.text
    assert response.json()["source_filename"] == "second.dxf"


def test_unknown_multipart_fields_are_ignored(client: TestClient) -> None:
    response = client.post(
        CONVERT_URL,
        files=[
            ("file", ("real.dxf", _simple_dxf())),
            ("file2", ("payload.exe", b"MZ\x00\x00")),
        ],
    )
    assert response.status_code == 201, response.text
    assert response.json()["source_filename"] == "real.dxf"


# ---------------------------------------------------------------------------
# 5. Persistence / determinism (in-process)
# ---------------------------------------------------------------------------


def test_result_json_and_downloads_persist_in_data_dir(client: TestClient) -> None:
    created = client.post(CONVERT_URL, files={"file": ("plate.dxf", _simple_dxf())})
    assert created.status_code == 201
    job_id = created.json()["id"]

    result_path = settings.data_dir / "conversions" / job_id / "result.json"
    assert result_path.is_file()
    on_disk = json.loads(result_path.read_text(encoding="utf-8"))
    assert on_disk["id"] == job_id
    assert on_disk["output_bbox_mm"] == created.json()["output_bbox_mm"]

    fetched = client.get(f"/api/v1/conversion/{job_id}")
    assert fetched.status_code == 200
    assert fetched.json()["output_bbox_mm"] == on_disk["output_bbox_mm"]

    for fmt in ("obj", "glb", "stl"):
        artifact = settings.data_dir / "conversions" / job_id / f"{job_id}.{fmt}"
        assert artifact.is_file()
        downloaded = client.get(f"/api/v1/conversion/{job_id}/download/{fmt}")
        assert downloaded.status_code == 200
        assert downloaded.content == artifact.read_bytes()


def test_same_drawing_twice_is_deterministic(client: TestClient) -> None:
    first = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"depth_mm": "7"},
    )
    second = client.post(
        CONVERT_URL,
        files={"file": ("plate.dxf", _simple_dxf())},
        data={"depth_mm": "7"},
    )
    assert first.status_code == second.status_code == 201
    a, b = first.json(), second.json()

    for key in (
        "output_bbox_mm",
        "source_dimensions_mm",
        "volume_mm3",
        "face_count",
        "vertex_count",
        "profile_count",
        "hole_count",
        "unit_scale_to_mm",
        "watertight",
    ):
        assert a[key] == b[key], key
    assert a["id"] != b["id"]


# ---------------------------------------------------------------------------
# 6. LIVE server: concurrency, no-500-under-load, persistence
# ---------------------------------------------------------------------------


def test_live_concurrent_conversions(live: httpx.Client) -> None:
    """20 simultaneous uploads: all 201, unique ids, 3 artifacts + metadata."""
    dxf = _simple_dxf()
    count = 20

    def submit(index: int) -> tuple[int, int, dict]:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                f"{LIVE_BASE}/api/v1/conversion/convert",
                files={"file": (f"load_{index}.dxf", dxf, "application/octet-stream")},
                data={"depth_mm": str(5 + index % 3)},
            )
        return index, response.status_code, response.json()

    started = time.perf_counter()
    results: list[tuple[int, int, dict]] = []
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(submit, i) for i in range(count)]
        for future in as_completed(futures):
            results.append(future.result())  # any exception fails the test
    elapsed = time.perf_counter() - started

    print(
        f"\nLIVE concurrency: n={count} elapsed={elapsed:.3f}s "
        f"statuses={sorted({code for _, code, _ in results})}"
    )
    assert len(results) == count
    assert all(code == 201 for _, code, _ in results)
    job_ids = [body["id"] for _, _, body in results]
    assert len(set(job_ids)) == count
    for job_id in job_ids:
        directory = LIVE_CONVERSIONS / job_id
        assert (directory / "result.json").is_file(), job_id
        for fmt in ("obj", "glb", "stl"):
            assert (directory / f"{job_id}.{fmt}").is_file(), (job_id, fmt)
    assert elapsed < 60.0


def test_live_concurrent_invalid_requests_never_500(live: httpx.Client) -> None:
    """A mixed invalid batch under load must stay in 4xx territory."""
    requests = [
        {"files": {"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 8)}},
        {"files": {"file": ("x.dxf", _simple_dxf())}, "data": {"operation": "nope"}},
        {"files": {"file": ("x.dxf", _simple_dxf())}, "data": {"depth_mm": "nan"}},
        {"files": {"file": ("x.dxf", _simple_dxf())}, "data": {"unit_override": "bogus"}},
    ] * 3

    def submit(kwargs: dict) -> httpx.Response:
        with httpx.Client(timeout=30.0) as client:
            return client.post(f"{LIVE_BASE}/api/v1/conversion/convert", **kwargs)

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        responses = list(pool.map(submit, requests))

    assert all(400 <= r.status_code < 500 for r in responses), [
        r.status_code for r in responses
    ]


def test_live_persistence_metadata_and_downloads(live: httpx.Client) -> None:
    """result.json on disk == GET /{id} == bytes served by download endpoints.

    A genuine across-restart check requires stopping/restarting uvicorn, which is
    deliberately left to the parent agent; this proves on-disk persistence and
    that the same session reads it back through every public endpoint.
    """
    created = live.post(
        "/api/v1/conversion/convert",
        files={"file": ("persist.dxf", _simple_dxf())},
        data={"depth_mm": "9"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    job_id = body["id"]

    result_path = LIVE_CONVERSIONS / job_id / "result.json"
    assert result_path.is_file()
    on_disk = json.loads(result_path.read_text(encoding="utf-8"))
    assert on_disk["id"] == job_id
    assert on_disk["output_bbox_mm"] == body["output_bbox_mm"]
    assert on_disk["depth_mm"] == 9.0

    fetched = live.get(f"/api/v1/conversion/{job_id}")
    assert fetched.status_code == 200
    assert fetched.json()["output_bbox_mm"] == on_disk["output_bbox_mm"]
    assert any(job["id"] == job_id for job in live.get(JOBS_URL).json())

    for fmt in ("obj", "glb", "stl"):
        downloaded = live.get(f"/api/v1/conversion/{job_id}/download/{fmt}")
        assert downloaded.status_code == 200
        assert downloaded.headers["content-disposition"] == (
            f'attachment; filename="{job_id}.{fmt}"'
        )
        assert len(downloaded.content) == (
            LIVE_CONVERSIONS / job_id / f"{job_id}.{fmt}"
        ).stat().st_size

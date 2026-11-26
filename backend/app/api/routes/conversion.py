"""REST endpoints for local, dimensionally-correct vector 2D -> 3D conversion."""

from __future__ import annotations

import io
import json
import shutil
import zipfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse

from app.convert.converter import (
    VECTOR_EXTENSIONS,
    ConversionError,
    convert_file,
    new_job_id,
)
from app.convert.exporters import MEDIA_TYPES, job_directory
from app.core.config import settings
from app.core.security import UploadValidationError, save_upload
from app.schemas.conversion import ConversionCapabilities, ConversionResult
from app.services import conversion_service

router = APIRouter(prefix="/conversion", tags=["conversion"])

_ALLOWED_UNITS = frozenset({"mm", "cm", "m", "in", "inch", "ft"})
_RASTER_MESSAGE = (
    "raster image is not a vector drawing; supply DXF or SVG for metric conversion"
)


@router.post("/convert", response_model=ConversionResult, status_code=201)
async def convert_upload(
    request: Request,
    file: UploadFile = File(..., description="DXF or SVG vector drawing"),
    operation: str = Form("extrude"),
    depth_mm: float = Form(10.0),
    unit_override: str | None = Form(None),
    name: str | None = Form(None),
) -> ConversionResult:
    """Convert an uploaded vector drawing into a verified 3D solid."""
    if operation not in {"extrude", "revolve"}:
        raise HTTPException(
            status_code=400,
            detail="operation must be 'extrude' or 'revolve'",
        )
    # Pydantic coerces an empty form string to None, so inspect the raw form to
    # keep the API's own "omit it or choose a unit" contract honest.
    raw_form = await request.form()
    raw_unit = raw_form.get("unit_override")
    if isinstance(raw_unit, str) and not raw_unit.strip():
        raise HTTPException(
            status_code=400,
            detail="unit_override must not be empty; omit it or choose mm, cm, m, in, inch or ft",
        )
    if unit_override is not None and unit_override.strip().lower() not in _ALLOWED_UNITS:
        raise HTTPException(
            status_code=400,
            detail="unit_override must be one of mm, cm, m, in, inch, ft",
        )

    original_name = file.filename or "drawing"
    suffix = Path(original_name).suffix.lower()
    if suffix not in VECTOR_EXTENSIONS:
        detail = (
            _RASTER_MESSAGE
            if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
            else f"unsupported file type '{suffix or 'none'}'; supply DXF or SVG for metric conversion"
        )
        raise HTTPException(status_code=400, detail=detail)

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="uploaded file is empty")

    try:
        display_name, stored_path = save_upload(
            settings.uploads_dir,
            original_name,
            content,
            VECTOR_EXTENSIONS,
            settings.max_upload_bytes,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        result = convert_file(
            stored_path,
            operation=operation,
            depth_mm=depth_mm,
            unit_override=unit_override,
            name=name or Path(display_name).stem,
            job_id=new_job_id(),
            source_filename=display_name,
        )
    except ConversionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"conversion failed: {exc}") from exc
    finally:
        stored_path.unlink(missing_ok=True)

    conversion_service.save_result(result)
    return ConversionResult.model_validate(result)


@router.post("/convert/download", response_class=Response)
async def convert_download(
    request: Request,
    file: UploadFile = File(..., description="DXF or SVG vector drawing"),
    operation: str = Form("extrude"),
    depth_mm: float = Form(10.0),
    unit_override: str | None = Form(None),
    name: str | None = Form(None),
) -> Response:
    """Stateless conversion: convert, then return a ZIP; persist nothing.

    Needs only a writable temp directory. No database and no cross-request
    storage are used. OBJ/GLB/STL plus result.json are returned in one body.
    """
    if operation not in {"extrude", "revolve"}:
        raise HTTPException(status_code=400, detail="operation must be 'extrude' or 'revolve'")
    raw_form = await request.form()
    raw_unit = raw_form.get("unit_override")
    if isinstance(raw_unit, str) and not raw_unit.strip():
        raise HTTPException(status_code=400, detail="unit_override must not be empty; omit it")
    if unit_override is not None and unit_override.strip().lower() not in _ALLOWED_UNITS:
        raise HTTPException(status_code=400, detail="unit_override must be one of mm, cm, m, in, inch, ft")

    original_name = file.filename or "drawing"
    suffix = Path(original_name).suffix.lower()
    if suffix not in VECTOR_EXTENSIONS:
        raise HTTPException(status_code=400, detail="supply DXF or SVG for metric conversion")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="uploaded file is empty")

    try:
        display_name, stored_path = save_upload(
            settings.uploads_dir, original_name, content, VECTOR_EXTENSIONS, settings.max_upload_bytes
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = new_job_id()
    try:
        result = convert_file(
            stored_path,
            operation=operation,
            depth_mm=depth_mm,
            unit_override=unit_override,
            name=name or Path(display_name).stem,
            job_id=job_id,
            source_filename=display_name,
        )
    except ConversionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        stored_path.unlink(missing_ok=True)

    job_dir = job_directory(job_id)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("result.json", json.dumps(result, indent=2))
        for fmt in ("obj", "glb", "stl"):
            artifact = job_dir / f"{job_id}.{fmt}"
            if artifact.exists():
                archive.write(artifact, f"{result['name']}.{fmt}")
    shutil.rmtree(job_dir, ignore_errors=True)

    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in (result["name"] or "model"))
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_3dcad.zip"'},
    )


@router.get("/jobs", response_model=list[ConversionResult])
def list_conversions() -> list[ConversionResult]:
    """List persisted conversions, newest first."""
    return [
        ConversionResult.model_validate(item)
        for item in conversion_service.list_results()
    ]


@router.get("/capabilities", response_model=ConversionCapabilities)
def capabilities() -> ConversionCapabilities:
    """Describe the local converter and optional, unconfigured providers."""
    return ConversionCapabilities.model_validate(
        {
            "local_vector_converter": {
                "status": "available",
                "formats": ["dxf", "svg"],
                "operations": ["extrude", "revolve"],
                "exports": ["obj", "glb", "stl"],
                "description": (
                    "Real offline vector converter: source units and coordinates "
                    "drive dimensionally-correct meshes; bbox and exports are verified."
                ),
            },
            "providers": [
                {
                    "key": "blender_mcp",
                    "name": "Blender via MCP",
                    "status": "not_configured",
                    "kind": "optional",
                    "description": "Optional Blender bridge for scene control and materials.",
                },
                {
                    "key": "rodin_image_to_3d",
                    "name": "Rodin image-to-3D",
                    "status": "not_configured",
                    "kind": "optional",
                    "description": "Optional external image-to-3D; visual only, not dimensional.",
                },
                {
                    "key": "claude_design",
                    "name": "Claude Design / Design-to-3D",
                    "status": "not_configured",
                    "kind": "optional",
                    "description": "Optional external design-to-3D; visual only, not dimensional.",
                },
            ],
        }
    )


@router.get("/{job_id}", response_model=ConversionResult)
def get_conversion(job_id: str) -> ConversionResult:
    """Return metadata for a single conversion job."""
    result = conversion_service.get_result(job_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Conversion not found")
    return ConversionResult.model_validate(result)


@router.get("/{job_id}/download/{fmt}")
def download_artifact(job_id: str, fmt: str) -> FileResponse:
    """Download an exported OBJ/GLB/STL artifact as an attachment."""
    path = conversion_service.artifact_path(job_id, fmt)
    if path is None:
        raise HTTPException(status_code=404, detail="Conversion artifact not found")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[fmt],
        filename=f"{job_id}.{fmt}",
    )

"""REST endpoints for local, dimensionally-correct vector 2D -> 3D conversion."""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse

from app.adapters.drawing_spec_adapter import validate_spec
from app.convert.converter import (
    VECTOR_EXTENSIONS,
    ConversionError,
    convert_file,
    new_job_id,
)
from app.convert.exporters import MEDIA_TYPES, job_directory
from app.convert.spec_author import author_dxf
from app.core.config import settings
from app.core.security import UploadValidationError, save_upload, validate_upload
from app.schemas.conversion import (
    ConversionCapabilities,
    ConversionJobAccepted,
    ConversionJobStatus,
    ConversionResult,
    TracePreview,
)
from app.services import async_conversion_service, conversion_service

router = APIRouter(prefix="/conversion", tags=["conversion"])

_ALLOWED_UNITS = frozenset({"mm", "cm", "m", "in", "inch", "ft"})
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".avif"})
_RASTER_SPEC_REQUIRED = (
    "raster drawing needs a dimension spec; supply the numbers read from the drawing "
    "(a raster image is not a vector drawing; dimensions cannot be guessed from pixels)"
)


def _parse_raster_spec(raw_spec: str | None) -> dict:
    """Parse and validate the dimension spec that accompanies a raster upload."""
    if raw_spec is None or not raw_spec.strip():
        raise HTTPException(status_code=400, detail=_RASTER_SPEC_REQUIRED)
    try:
        parsed = json.loads(raw_spec)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"invalid dimension spec JSON: {exc}") from exc
    try:
        return validate_spec(parsed)
    except (TypeError, ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=f"invalid dimension spec: {exc}") from exc


@contextmanager
def _authored_dxf(spec: dict) -> Iterator[Path]:
    """Author a measured DXF from a spec, removing it (and its sidecar) after use."""
    with tempfile.TemporaryDirectory(prefix="visualiq-raster-") as directory:
        authored = Path(directory) / "authored.dxf"
        try:
            author_dxf(spec, authored)
        except (TypeError, ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=400, detail=f"could not author DXF from dimension spec: {exc}"
            ) from exc
        yield authored


def _run_conversion(
    path: Path,
    *,
    operation: str,
    depth_mm: float,
    unit_override: str | None,
    name: str,
    source_filename: str,
) -> dict:
    """Convert one file through the real converter, mapping failures to clear 400s."""
    try:
        return convert_file(
            path,
            operation=operation,
            depth_mm=depth_mm,
            unit_override=unit_override,
            name=name,
            job_id=new_job_id(),
            source_filename=source_filename,
        )
    except ConversionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"conversion failed: {exc}") from exc


def _parse_crop(
    x: float | None,
    y: float | None,
    width: float | None,
    height: float | None,
) -> tuple[float, float, float, float] | None:
    values = (x, y, width, height)
    if all(value is None for value in values):
        return None
    if any(value is None for value in values):
        raise HTTPException(status_code=400, detail="crop needs x, y, width and height")
    assert x is not None and y is not None and width is not None and height is not None
    if x + width > 100 or y + height > 100:
        raise HTTPException(status_code=400, detail="crop box must stay inside the image")
    return (x, y, width, height)


def _parse_erase_boxes(value: str | None) -> list[tuple[float, float, float, float]]:
    """Parse JSON [[x, y, w, h], ...] percentages of the image."""
    if not value or not value.strip():
        return []
    try:
        raw = json.loads(value)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="erase_boxes must be valid JSON") from exc
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail="erase_boxes must be a list")
    boxes: list[tuple[float, float, float, float]] = []
    for item in raw:
        if not isinstance(item, list) or len(item) != 4:
            raise HTTPException(status_code=400, detail="each erase box needs x, y, w, h")
        try:
            x, y, width, height = (float(number) for number in item)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="erase box values must be numbers") from exc
        if min(x, y) < 0 or width <= 0 or height <= 0 or x + width > 100 or y + height > 100:
            raise HTTPException(status_code=400, detail="erase box must stay inside the image")
        boxes.append((x, y, width, height))
    return boxes


def _trace_raster_spec(
    *,
    content: bytes,
    suffix: str,
    width_mm: float | None,
    height_mm: float | None,
    depth_mm: float,
    name: str,
    auto_scale: bool = False,
    crop: tuple[float, float, float, float] | None = None,
    erase_boxes: list[tuple[float, float, float, float]] | None = None,
    enhanced: bool = False,
    on_progress: Callable[[str, int, str], None] | None = None,
    revolve: bool = False,
) -> tuple[dict, bool]:
    """Trace the drawing's real outline; scale comes from dimensions or pixels."""
    try:
        from PIL import Image, ImageDraw

        from app.convert.raster_tracer import to_spec, trace_raster
    except ImportError as exc:
        raise HTTPException(
            status_code=500,
            detail="raster tracing unavailable: required image dependencies are missing",
        ) from exc

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(content)
        image_path = Path(handle.name)
    cropped_path: Path | None = None
    erased_path: Path | None = None
    try:
        trace_path = image_path
        if crop is not None:
            x, y, w, h = crop
            with Image.open(image_path) as image:
                px_w, px_h = image.size
                left = max(0, min(px_w - 1, round(x / 100 * px_w)))
                top = max(0, min(px_h - 1, round(y / 100 * px_h)))
                right = max(left + 1, min(px_w, round((x + w) / 100 * px_w)))
                bottom = max(top + 1, min(px_h, round((y + h) / 100 * px_h)))
                cropped_path = image_path.with_name(image_path.stem + "_crop" + image_path.suffix)
                image.crop((left, top, right, bottom)).save(cropped_path)
            trace_path = cropped_path
        if erase_boxes:
            with Image.open(trace_path).convert("RGB") as image:
                draw = ImageDraw.Draw(image)
                px_w, px_h = image.size
                for x, y, width, height in erase_boxes:
                    left = max(0, round(x / 100 * px_w))
                    top = max(0, round(y / 100 * px_h))
                    right = min(px_w, round((x + width) / 100 * px_w))
                    bottom = min(px_h, round((y + height) / 100 * px_h))
                    draw.rectangle((left, top, right, bottom), fill="white")
                erased_path = trace_path.with_name(trace_path.stem + "_erased" + trace_path.suffix)
                image.save(erased_path)
            trace_path = erased_path
        trace_meta: dict = {}
        if enhanced:
            from app.convert.tracer_v2 import trace_enhanced

            callback = on_progress or (lambda _stage, _percent, _message: None)
            traced, trace_meta = trace_enhanced(
                str(trace_path),
                width_mm,
                height_mm,
                on_progress=callback,
            )
        else:
            traced = trace_raster(str(trace_path), width_mm, height_mm)
        spec = to_spec(
            traced,
            depth_mm,
            name,
            operation="revolve" if revolve else "extrude",
            smooth_curve=True,
        )
        if trace_meta:
            spec["trace_metadata"] = trace_meta
        return validate_spec(spec), auto_scale
    except (TypeError, ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=f"could not trace drawing: {exc}") from exc
    except Exception as exc:  # surface the real cause instead of a bare 500
        raise HTTPException(
            status_code=500,
            detail=f"raster tracing crashed: {type(exc).__name__}: {exc}",
        ) from exc
    finally:
        image_path.unlink(missing_ok=True)
        if cropped_path is not None:
            cropped_path.unlink(missing_ok=True)
        if erased_path is not None:
            erased_path.unlink(missing_ok=True)


def _convert_raster(
    *,
    spec: dict,
    content: bytes,
    original_name: str,
    suffix: str,
    name: str | None,
) -> dict:
    """Build a solid from the spec's numbers, labelled with the image's format."""
    try:
        display_name = validate_upload(
            original_name, len(content), IMAGE_EXTENSIONS, settings.max_upload_bytes
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # For raster input the spec's numbers are authoritative: the form's depth and
    # unit fields must not rescale an already-measured, authored DXF.
    operation = str(spec.get("operation", "extrude"))
    depth_mm = float(spec.get("depth_mm", 10.0))
    try:
        with _authored_dxf(spec) as authored:
            result = _run_conversion(
                authored,
                operation=operation,
                depth_mm=depth_mm,
                unit_override=None,
                name=name or Path(display_name).stem,
                source_filename=display_name,
            )
    except ConversionError as exc:
        raise HTTPException(status_code=400, detail=f"invalid drawing geometry: {exc}") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"raster conversion crashed: {type(exc).__name__}: {exc}",
        ) from exc
    result["source_format"] = suffix[1:]
    from app.convert.image_character import looks_like_figure

    if looks_like_figure(content):
        result["warnings"].append(
            "This looks like a shaded or figure-like image. The result is a "
            "silhouette extrusion, not a volumetric reconstruction."
        )
    return result


def _inline_artifacts(result: dict) -> dict:
    """Embed generated files so serverless deployments need no cross-request disk."""
    import base64

    directory = job_directory(result["id"])
    embedded: dict[str, str] = {}
    for fmt in ("obj", "glb", "stl"):
        artifact = directory / f"{result['id']}.{fmt}"
        if artifact.exists():
            embedded[fmt] = base64.b64encode(artifact.read_bytes()).decode("ascii")
    if embedded:
        result["artifacts_base64"] = embedded
    return result


def _vision_raster_spec(
    *,
    content: bytes,
    suffix: str,
    width_mm: float | None,
    height_mm: float | None,
    depth_mm: float,
    name: str,
    auto_scale: bool,
) -> tuple[dict, bool, str]:
    """Read the outline with Gemini Vision; scale comes from dims or pixels."""
    from app.providers.gemini_vision import extract_vision_spec

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(content)
        image_path = Path(handle.name)
    try:
        spec, note = extract_vision_spec(
            image_path=image_path,
            width_mm=width_mm,
            height_mm=height_mm,
            depth_mm=depth_mm,
            name=name,
        )
        return validate_spec(spec), auto_scale, note
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"vision spec rejected: {exc}") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        image_path.unlink(missing_ok=True)


def _perform_conversion(
    *,
    content: bytes,
    original_name: str,
    operation: str,
    depth_mm: float,
    unit_override: str | None,
    name: str | None,
    spec: str | None,
    trace: bool,
    width_mm: float | None,
    height_mm: float | None,
    auto_scale: bool,
    vision: bool,
    crop: tuple[float, float, float, float] | None = None,
    erase_boxes: list[tuple[float, float, float, float]] | None = None,
    enhanced: bool = True,
    on_progress: Callable[[str, int, str], None] | None = None,
    revolve: bool = False,
) -> dict:
    """Run the conversion core. Shared by the sync and async endpoints."""
    if operation not in {"extrude", "revolve"}:
        raise HTTPException(
            status_code=400,
            detail="operation must be 'extrude' or 'revolve'",
        )
    if unit_override is not None and unit_override.strip().lower() not in _ALLOWED_UNITS:
        raise HTTPException(
            status_code=400,
            detail="unit_override must be one of mm, cm, m, in, inch, ft",
        )

    suffix = Path(original_name).suffix.lower()
    is_raster = suffix in IMAGE_EXTENSIONS
    if suffix not in VECTOR_EXTENSIONS and not is_raster:
        raise HTTPException(
            status_code=400,
            detail=(
                f"unsupported file type '{suffix or 'none'}'; supply DXF, SVG or a "
                "raster drawing with a dimension spec"
            ),
        )
    if not content:
        raise HTTPException(status_code=400, detail="uploaded file is empty")

    approximate_scale = False
    vision_note: str | None = None
    ldt_used = False
    if not is_raster:
        raster_spec = None
    elif spec and spec.strip():
        raster_spec = _parse_raster_spec(spec)
    elif (vision or trace) and (auto_scale or (width_mm and height_mm)):
        # AI-first: Gemini Vision produces the material mask before any pixel tracer.
        if vision:
            try:
                raster_spec, approximate_scale, vision_note = _vision_raster_spec(
                    content=content,
                    suffix=suffix,
                    width_mm=None if auto_scale else (width_mm or 1.0),
                    height_mm=None if auto_scale else (height_mm or 1.0),
                    depth_mm=depth_mm,
                    name=name or Path(original_name).stem,
                    auto_scale=auto_scale,
                )
            except HTTPException as vision_error:
                if not trace:
                    raise
                raster_spec, approximate_scale = _trace_raster_spec(
                    content=content,
                    suffix=suffix,
                    width_mm=None if auto_scale else (width_mm or 1.0),
                    height_mm=None if auto_scale else (height_mm or 1.0),
                    depth_mm=depth_mm,
                    name=name or Path(original_name).stem,
                    auto_scale=auto_scale,
                    crop=crop,
                    erase_boxes=erase_boxes,
                    revolve=revolve,
                )
                ldt_used = True
                vision_note = f"Gemini Vision failed; used local tracing: {vision_error.detail}"
        else:
            raster_spec, approximate_scale = _trace_raster_spec(
                content=content,
                suffix=suffix,
                width_mm=None if auto_scale else (width_mm or 1.0),
                height_mm=None if auto_scale else (height_mm or 1.0),
                depth_mm=depth_mm,
                name=name or Path(original_name).stem,
                auto_scale=auto_scale,
                crop=crop,
                erase_boxes=erase_boxes,
                revolve=revolve,
            )
            ldt_used = True
    else:
        raise HTTPException(
            status_code=400,
            detail=(_RASTER_SPEC_REQUIRED
                    + " or enable trace with width_mm and height_mm or auto_scale"),
        )

    if is_raster:
        result = _convert_raster(
            spec=raster_spec,
            content=content,
            original_name=original_name,
            suffix=suffix,
            name=name,
        )
        if approximate_scale:
            result["warnings"].append(
                "Approximate scale: 1 image pixel = 1 mm. Dimensions are not measured from the drawing."
            )
        if vision_note is not None:
            result["warnings"].append("Outline interpreted by Gemini Vision; verify manually.")
            if vision_note:
                result["warnings"].append(f"Gemini Vision: {vision_note}")
        result["warnings"].extend((raster_spec or {}).get("cleanup_warnings", []))
        if ldt_used:
            result["warnings"].append("Outline traced locally from image pixels (LDT).")
    else:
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
            result = _run_conversion(
                stored_path,
                operation=operation,
                depth_mm=depth_mm,
                unit_override=unit_override,
                name=name or Path(display_name).stem,
                source_filename=display_name,
            )
        finally:
            stored_path.unlink(missing_ok=True)

    return _inline_artifacts(result)


@router.post("/convert", response_model=ConversionResult, status_code=201)
async def convert_upload(
    request: Request,
    file: UploadFile = File(..., description="DXF, SVG or raster drawing"),
    operation: str = Form("extrude"),
    depth_mm: float = Form(10.0),
    unit_override: str | None = Form(None),
    name: str | None = Form(None),
    spec: str | None = Form(None, description="JSON dimension spec for raster drawings"),
    trace: bool = Form(False, description="Trace the real outline from raster pixels"),
    width_mm: float | None = Form(None, gt=0, description="Drawing width read by AI"),
    height_mm: float | None = Form(None, gt=0, description="Drawing height read by AI"),
    auto_scale: bool = Form(False, description="Use image pixels as mm when no dimensions are available"),
    vision: bool = Form(False, description="Use Gemini Vision to read the outline instead of local tracing"),
    crop_x: float | None = Form(None, ge=0, le=100, description="Crop left in percent"),
    crop_y: float | None = Form(None, ge=0, le=100, description="Crop top in percent"),
    crop_w: float | None = Form(None, gt=0, le=100, description="Crop width in percent"),
    crop_h: float | None = Form(None, gt=0, le=100, description="Crop height in percent"),
    erase_boxes: str | None = Form(None, description="JSON list of [x,y,w,h] percent regions to whiten"),
    revolve: bool = Form(False, description="Revolve the outline around its axis instead of extruding"),
) -> ConversionResult:
    """Synchronous conversion. Kept for API compatibility and local tests."""
    raw_form = await request.form()
    raw_unit = raw_form.get("unit_override")
    if isinstance(raw_unit, str) and not raw_unit.strip():
        raise HTTPException(
            status_code=400,
            detail="unit_override must not be empty; omit it or choose mm, cm, m, in, inch or ft",
        )
    crop = _parse_crop(crop_x, crop_y, crop_w, crop_h)
    erase_boxes = _parse_erase_boxes(erase_boxes)
    result = _perform_conversion(
        content=await file.read(),
        original_name=file.filename or "drawing",
        operation=operation,
        depth_mm=depth_mm,
        unit_override=unit_override,
        name=name,
        spec=spec,
        trace=trace,
        width_mm=width_mm,
        height_mm=height_mm,
        auto_scale=auto_scale,
        vision=vision,
        crop=crop,
        erase_boxes=erase_boxes,
    )
    conversion_service.save_result(result)
    return ConversionResult.model_validate(result)


def _run_async_job(job_id: str) -> None:
    """Worker invoked in a daemon thread after the HTTP response is returned."""
    job = async_conversion_service.get_job(job_id)
    if job is None:
        return
    payload = job["payload"]
    result = _perform_conversion(
        content=async_conversion_service.input_content(job_id),
        original_name=payload["original_name"],
        operation=payload["operation"],
        depth_mm=payload["depth_mm"],
        unit_override=payload["unit_override"],
        name=payload["name"],
        spec=payload["spec"],
        trace=payload["trace"],
        width_mm=payload["width_mm"],
        height_mm=payload["height_mm"],
        auto_scale=payload["auto_scale"],
        vision=payload["vision"],
        crop=payload.get("crop"),
        erase_boxes=payload.get("erase_boxes"),
        on_progress=lambda stage, percent, message: async_conversion_service.set_progress(
            job_id, stage, percent, message
        ),
    )
    conversion_service.save_result(result)
    async_conversion_service.set_status(
        job_id, "completed", result_id=result["id"]
    )


@router.post("/convert-async", response_model=ConversionJobAccepted, status_code=202)
async def convert_upload_async(
    request: Request,
    file: UploadFile = File(..., description="DXF, SVG or raster drawing"),
    operation: str = Form("extrude"),
    depth_mm: float = Form(10.0),
    unit_override: str | None = Form(None),
    name: str | None = Form(None),
    spec: str | None = Form(None, description="JSON dimension spec for raster drawings"),
    trace: bool = Form(False, description="Trace the real outline from raster pixels"),
    width_mm: float | None = Form(None, gt=0, description="Drawing width read by AI"),
    height_mm: float | None = Form(None, gt=0, description="Drawing height read by AI"),
    auto_scale: bool = Form(False, description="Use image pixels as mm when no dimensions are available"),
    vision: bool = Form(False, description="Use Gemini Vision to read the outline instead of local tracing"),
    crop_x: float | None = Form(None, ge=0, le=100, description="Crop left in percent"),
    crop_y: float | None = Form(None, ge=0, le=100, description="Crop top in percent"),
    crop_w: float | None = Form(None, gt=0, le=100, description="Crop width in percent"),
    crop_h: float | None = Form(None, gt=0, le=100, description="Crop height in percent"),
    erase_boxes: str | None = Form(None, description="JSON list of [x,y,w,h] percent regions to whiten"),
    revolve: bool = Form(False, description="Revolve the outline around its axis instead of extruding"),
) -> ConversionJobAccepted:
    """Accept a conversion and return immediately; poll the returned URL."""
    raw_form = await request.form()
    raw_unit = raw_form.get("unit_override")
    if isinstance(raw_unit, str) and not raw_unit.strip():
        raise HTTPException(
            status_code=400,
            detail="unit_override must not be empty; omit it or choose mm, cm, m, in, inch or ft",
        )
    crop = _parse_crop(crop_x, crop_y, crop_w, crop_h)
    erase_boxes = _parse_erase_boxes(erase_boxes)
    payload = {
        "original_name": file.filename or "drawing",
        "operation": operation,
        "depth_mm": depth_mm,
        "unit_override": unit_override,
        "name": name,
        "spec": spec,
        "trace": trace,
        "width_mm": width_mm,
        "height_mm": height_mm,
        "auto_scale": auto_scale,
        "vision": vision,
        "crop": crop,
        "erase_boxes": erase_boxes,
    }
    content = await file.read()

    # Vercel function instances do not share /tmp between invocations, so a
    # daemon-thread job cannot be polled reliably. Run inline there and return
    # the completed result in the same response (artifacts are already inline).
    if settings.on_vercel:
        result = _perform_conversion(
            content=content,
            original_name=payload["original_name"],
            operation=operation,
            depth_mm=depth_mm,
            unit_override=unit_override,
            name=name,
            spec=spec,
            trace=trace,
            width_mm=width_mm,
            height_mm=height_mm,
            auto_scale=auto_scale,
            vision=vision,
            crop=crop,
            erase_boxes=erase_boxes,
        )
        conversion_service.save_result(result)
        return ConversionJobAccepted(
            id=result["id"],
            status="completed",
            poll_url=f"/api/v1/conversion/jobs/{result['id']}",
            result=ConversionResult.model_validate(result),
        )

    job_id = async_conversion_service.create_job(payload, content)
    async_conversion_service.start_worker(job_id, _run_async_job)
    return ConversionJobAccepted(
        id=job_id,
        status="pending",
        poll_url=f"/api/v1/conversion/jobs/{job_id}",
    )


@router.post("/trace", response_model=TracePreview)
async def trace_preview(
    request: Request,
    file: UploadFile = File(..., description="Raster drawing to trace"),
    auto_scale: bool = Form(True, description="Use image pixels as mm"),
    width_mm: float | None = Form(None, gt=0),
    height_mm: float | None = Form(None, gt=0),
    crop_x: float | None = Form(None, ge=0, le=100),
    crop_y: float | None = Form(None, ge=0, le=100),
    crop_w: float | None = Form(None, gt=0, le=100),
    crop_h: float | None = Form(None, gt=0, le=100),
    erase_boxes: str | None = Form(None, description="JSON list of [x,y,w,h] percent regions to whiten"),
    revolve: bool = Form(False, description="Revolve the outline around its axis instead of extruding"),
) -> TracePreview:
    """Return the raw editable outline without building a mesh."""
    raw_form = await request.form()
    raw_unit = raw_form.get("unit_override")
    if isinstance(raw_unit, str) and not raw_unit.strip():
        raise HTTPException(status_code=400, detail="unit_override must not be empty")
    crop = _parse_crop(crop_x, crop_y, crop_w, crop_h)
    erase_boxes = _parse_erase_boxes(erase_boxes)
    spec, _ = _trace_raster_spec(
        content=await file.read(),
        suffix=Path(file.filename or "drawing").suffix.lower(),
        width_mm=width_mm,
        height_mm=height_mm,
        depth_mm=10.0,
        name="trace-preview",
        auto_scale=auto_scale,
        crop=crop,
        erase_boxes=erase_boxes,
    )
    return TracePreview(
        outer=spec["outer"]["points"],
        holes=[hole["points"] for hole in spec.get("holes", [])],
        warnings=spec.get("cleanup_warnings", []),
    )


@router.post("/multi-view")
async def multi_view_reconstruction(
    front: UploadFile = File(..., description="Front silhouette image"),
    side: UploadFile | None = File(None, description="Optional side view image"),
    top: UploadFile | None = File(None, description="Optional top view image"),
    resolution: int = Form(96, ge=16, le=192),
) -> dict:
    """Deterministic multi-view visual-hull reconstruction (no GPU/API)."""
    import base64

    from app.convert.multiview import reconstruct_multiview, silhouette_from_image

    temp_paths: list[Path] = []
    views: dict[str, object] = {}
    try:
        async def add_view(name: str, upload: UploadFile | None) -> None:
            if upload is None:
                return
            suffix = Path(upload.filename or f"{name}.png").suffix.lower() or ".png"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
                handle.write(await upload.read())
                temp_paths.append(Path(handle.name))
            views[name] = silhouette_from_image(str(temp_paths[-1]))

        await add_view("front", front)
        await add_view("side", side)
        await add_view("top", top)
        mesh = reconstruct_multiview(views, resolution=resolution, extent=0.5)
    finally:
        for path in temp_paths:
            path.unlink(missing_ok=True)

    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    return {
        "watertight": mesh.is_watertight,
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "extents_mm": [round(float(value), 4) for value in mesh.extents],
        "volume_mm3": round(float(mesh.volume), 4),
        "artifacts_base64": {"glb": base64.b64encode(buffer.getvalue()).decode("ascii")},
    }


@router.post("/convert/download", response_class=Response)
async def convert_download(
    request: Request,
    file: UploadFile = File(..., description="DXF, SVG or raster drawing"),
    operation: str = Form("extrude"),
    depth_mm: float = Form(10.0),
    unit_override: str | None = Form(None),
    name: str | None = Form(None),
    spec: str | None = Form(None, description="JSON dimension spec for raster drawings"),
    trace: bool = Form(False, description="Trace the real outline from raster pixels"),
    width_mm: float | None = Form(None, gt=0, description="Drawing width read by AI"),
    height_mm: float | None = Form(None, gt=0, description="Drawing height read by AI"),
    auto_scale: bool = Form(False, description="Use image pixels as mm when no dimensions are available"),
    vision: bool = Form(False, description="Use Gemini Vision to read the outline instead of local tracing"),
    crop_x: float | None = Form(None, ge=0, le=100, description="Crop left in percent"),
    crop_y: float | None = Form(None, ge=0, le=100, description="Crop top in percent"),
    crop_w: float | None = Form(None, gt=0, le=100, description="Crop width in percent"),
    crop_h: float | None = Form(None, gt=0, le=100, description="Crop height in percent"),
    erase_boxes: str | None = Form(None, description="JSON list of [x,y,w,h] percent regions to whiten"),
    revolve: bool = Form(False, description="Revolve the outline around its axis instead of extruding"),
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
    is_raster = suffix in IMAGE_EXTENSIONS
    if suffix not in VECTOR_EXTENSIONS and not is_raster:
        raise HTTPException(
            status_code=400,
            detail="supply DXF, SVG or a raster drawing with a dimension spec",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="uploaded file is empty")
    crop = _parse_crop(crop_x, crop_y, crop_w, crop_h)
    erase_boxes = _parse_erase_boxes(erase_boxes)

    approximate_scale = False
    vision_note: str | None = None
    ldt_used = False
    if not is_raster:
        raster_spec = None
    elif spec and spec.strip():
        raster_spec = _parse_raster_spec(spec)
    elif (vision or trace) and (auto_scale or (width_mm and height_mm)):
        # AI-first: Gemini Vision produces the material mask before any pixel tracer.
        if vision:
            try:
                raster_spec, approximate_scale, vision_note = _vision_raster_spec(
                    content=content,
                    suffix=suffix,
                    width_mm=None if auto_scale else (width_mm or 1.0),
                    height_mm=None if auto_scale else (height_mm or 1.0),
                    depth_mm=depth_mm,
                    name=name or Path(original_name).stem,
                    auto_scale=auto_scale,
                )
            except HTTPException as vision_error:
                if not trace:
                    raise
                raster_spec, approximate_scale = _trace_raster_spec(
                    content=content,
                    suffix=suffix,
                    width_mm=None if auto_scale else (width_mm or 1.0),
                    height_mm=None if auto_scale else (height_mm or 1.0),
                    depth_mm=depth_mm,
                    name=name or Path(original_name).stem,
                    auto_scale=auto_scale,
                    crop=crop,
                    erase_boxes=erase_boxes,
                    revolve=revolve,
                )
                ldt_used = True
                vision_note = f"Gemini Vision failed; used local tracing: {vision_error.detail}"
        else:
            raster_spec, approximate_scale = _trace_raster_spec(
                content=content,
                suffix=suffix,
                width_mm=None if auto_scale else (width_mm or 1.0),
                height_mm=None if auto_scale else (height_mm or 1.0),
                depth_mm=depth_mm,
                name=name or Path(original_name).stem,
                auto_scale=auto_scale,
                crop=crop,
                erase_boxes=erase_boxes,
                revolve=revolve,
            )
            ldt_used = True
    else:
        raise HTTPException(
            status_code=400,
            detail=(_RASTER_SPEC_REQUIRED
                    + " or enable trace with width_mm and height_mm or auto_scale"),
        )

    if is_raster:
        result = _convert_raster(
            spec=raster_spec,
            content=content,
            original_name=original_name,
            suffix=suffix,
            name=name,
        )
        if approximate_scale:
            result["warnings"].append(
                "Approximate scale: 1 image pixel = 1 mm. Dimensions are not measured from the drawing."
            )
        if vision_note is not None:
            result["warnings"].append("Outline interpreted by Gemini Vision; verify manually.")
            if vision_note:
                result["warnings"].append(f"Gemini Vision: {vision_note}")
        result["warnings"].extend((raster_spec or {}).get("cleanup_warnings", []))
        if ldt_used:
            result["warnings"].append("Outline traced locally from image pixels (LDT).")
    else:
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
            result = _run_conversion(
                stored_path,
                operation=operation,
                depth_mm=depth_mm,
                unit_override=unit_override,
                name=name or Path(display_name).stem,
                source_filename=display_name,
            )
        finally:
            stored_path.unlink(missing_ok=True)

    job_dir = job_directory(result["id"])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("result.json", json.dumps(result, indent=2))
        for fmt in ("obj", "glb", "stl"):
            artifact = job_dir / f"{result['id']}.{fmt}"
            if artifact.exists():
                archive.write(artifact, f"{result['name']}.{fmt}")
    shutil.rmtree(job_dir, ignore_errors=True)

    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in (result["name"] or "model"))
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_3DSculpt.zip"'},
    )


@router.get("/jobs/{job_id}", response_model=ConversionJobStatus)
def get_async_job(job_id: str) -> ConversionJobStatus:
    """Poll an async conversion job."""
    job = async_conversion_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Conversion job not found")
    result = None
    if job.get("status") == "completed" and job.get("result_id"):
        data = conversion_service.get_result(job["result_id"])
        if data is not None:
            result = ConversionResult.model_validate(data)
    return ConversionJobStatus(
        id=job["id"],
        status=job["status"],
        error=job.get("error"),
        result=result,
        progress=int(job.get("progress", 0)),
        stage=str(job.get("stage", "queued")),
        message=str(job.get("message", "")),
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
def download_artifact(
    job_id: str,
    fmt: str,
    depth_mm: float | None = Query(default=None, gt=0),
) -> Response:
    """Download an artifact, optionally rescaled on Z without re-converting."""
    path = conversion_service.artifact_path(job_id, fmt)
    if path is None:
        raise HTTPException(status_code=404, detail="Conversion artifact not found")

    if depth_mm is not None:
        import trimesh

        result = conversion_service.get_result(job_id)
        original_depth = float(result["depth_mm"]) if result else 0.0
        if original_depth <= 0:
            raise HTTPException(status_code=400, detail="Source depth is unknown")
        ratio = depth_mm / original_depth
        mesh = trimesh.load(path, force="mesh")
        mesh.apply_scale([1.0, 1.0, ratio])
        data = mesh.export(file_type=fmt)
        if isinstance(data, str):
            data = data.encode()
        return Response(
            content=data,
            media_type=MEDIA_TYPES[fmt],
            headers={"Content-Disposition": f'attachment; filename="{job_id}.{fmt}"'},
        )

    return FileResponse(
        path,
        media_type=MEDIA_TYPES[fmt],
        filename=f"{job_id}.{fmt}",
    )

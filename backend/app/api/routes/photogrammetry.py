"""Proxy to the separate local photogrammetry worker."""

from __future__ import annotations

import json

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.core.config import settings
from app.providers.burn_ai import analyse_burn, provider_status

router = APIRouter(prefix="/photogrammetry", tags=["photogrammetry"])


@router.get("/status")
def worker_status() -> dict:
    try:
        response = httpx.get(f"{settings.photogrammetry_worker_url}/health", timeout=5.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"photogrammetry worker unavailable: {exc}") from exc


@router.post("/hand/video/reconstruct")
async def hand_video_reconstruct(
    file: UploadFile = File(..., description="Hand/forearm sweep video"),
    detail: str = Form("balanced"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    forearm_mm: float = Form(120.0, ge=0, le=500),
    max_frames: int = Form(12, ge=2, le=60),
) -> dict:
    upload = ("file", (file.filename or "sweep.mp4", await file.read(), file.content_type or "video/mp4"))
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/hand/video/reconstruct",
                files=[upload],
                data={
                    "detail": detail,
                    "target_length_mm": str(target_length_mm),
                    "forearm_mm": str(forearm_mm),
                    "max_frames": str(max_frames),
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"video hand worker failed: {exc}") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    body = response.json()
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body


@router.get("/hand/status")
def hand_status() -> dict:
    try:
        response = httpx.get(f"{settings.photogrammetry_worker_url}/hand/status", timeout=10.0)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"hand worker unavailable: {exc}") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    return response.json()


@router.post("/hand/reconstruct")
async def hand_reconstruct(
    files: list[UploadFile] = File(..., description="Hand photos"),
    detail: str = Form("balanced"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    forearm_mm: float = Form(120.0, ge=0, le=500),
    cleanup: bool = Form(False),
    cleanup_engine: str = Form("auto"),
    body_segment: str = Form(""),
    age_band: str = Form("adult"),
) -> dict:
    upload_files: list[tuple[str, tuple[str, bytes, str]]] = []
    for index, upload in enumerate(files):
        name = upload.filename or f"hand_{index}.png"
        content_type = upload.content_type or "image/png"
        upload_files.append(("files", (name, await upload.read(), content_type)))
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/hand/reconstruct",
                files=upload_files,
                data={
                    "detail": detail,
                    "target_length_mm": str(target_length_mm),
                    "forearm_mm": str(forearm_mm),
                    "cleanup": "true" if cleanup else "false",
                    "cleanup_engine": cleanup_engine,
                    "body_segment": body_segment,
                    "age_band": age_band,
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"hand worker failed: {exc}") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    body = response.json()
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body


@router.get("/body-segments")
def body_segments() -> dict:
    """Lund--Browder surface segment catalogue for TBSA estimation."""
    from app.convert.body_segments import AGE_BANDS, list_segments

    return {"age_bands": list(AGE_BANDS), "segments": list_segments()}


@router.get("/hand/ai/status")
def hand_ai_status() -> dict:
    try:
        response = httpx.get(
            f"{settings.photogrammetry_worker_url}/hand/ai/status", timeout=10.0
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"AI hand worker unavailable: {exc}") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    return response.json()


@router.post("/hand/ai/reconstruct")
async def hand_ai_reconstruct(
    files: list[UploadFile] = File(..., description="Hand photos"),
    detail: str = Form("balanced"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    cleanup: bool = Form(False),
    cleanup_engine: str = Form("auto"),
) -> dict:
    upload_files: list[tuple[str, tuple[str, bytes, str]]] = []
    for index, upload in enumerate(files):
        name = upload.filename or f"hand_{index}.png"
        content_type = upload.content_type or "image/png"
        upload_files.append(("files", (name, await upload.read(), content_type)))
    try:
        async with httpx.AsyncClient(timeout=600.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/hand/ai/reconstruct",
                files=upload_files,
                data={
                    "detail": detail,
                    "target_length_mm": str(target_length_mm),
                    "cleanup": "true" if cleanup else "false",
                    "cleanup_engine": cleanup_engine,
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"AI hand worker failed: {exc}") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    body = response.json()
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body


@router.post("/hand/import")
async def hand_import(
    file: UploadFile = File(..., description="3D hand model"),
    unit_scale_mm: float = Form(1.0, gt=0),
) -> dict:
    upload = (
        file.filename or "model.glb",
        await file.read(),
        file.content_type or "application/octet-stream",
    )
    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/hand/import",
                files={"file": upload},
                data={"unit_scale_mm": str(unit_scale_mm)},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"hand worker failed: {exc}") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    body = response.json()
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body


@router.post("/hand/import/ai-estimate")
async def hand_import_ai_estimate(
    file: UploadFile = File(..., description="3D hand model to render and assess"),
) -> dict:
    upload = (
        file.filename or "model.glb",
        await file.read(),
        file.content_type or "application/octet-stream",
    )
    try:
        async with httpx.AsyncClient(timeout=600.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/hand/import/ai-estimate",
                files={"file": upload},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503, detail=f"AI hand worker failed: {exc}"
        ) from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    body = response.json()
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body


@router.post("/hand/panorama/reconstruct")
async def hand_panorama_reconstruct(
    file: UploadFile = File(..., description="Panoramic hand photo"),
    detail: str = Form("balanced"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    forearm_mm: float = Form(0.0, ge=0, le=500),
) -> dict:
    upload = (
        file.filename or "panorama.jpg",
        await file.read(),
        file.content_type or "image/jpeg",
    )
    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/hand/panorama/reconstruct",
                files={"file": upload},
                data={
                    "detail": detail,
                    "target_length_mm": str(target_length_mm),
                    "forearm_mm": str(forearm_mm),
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"hand worker failed: {exc}") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    body = response.json()
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    try:
        response = httpx.get(
            f"{settings.photogrammetry_worker_url}/jobs/{job_id}", timeout=10.0
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"worker status failed: {exc}") from exc
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Reconstruction job not found")
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=response.text[:300])
    return response.json()


@router.post("/reconstruct")
async def reconstruct(
    files: list[UploadFile] = File(..., description="Overlapping photos of one object"),
    azimuths: str = Form(..., description="JSON array of camera azimuth degrees"),
    focal_px: float = Form(500.0, gt=0),
    elevation_deg: float = Form(15.0),
    radius: float = Form(3.5, gt=0),
    resolution: int = Form(32, ge=8, le=128),
    crops: str | None = Form(None, description="JSON array of [x,y,w,h] percent boxes"),
    cleanup: bool = Form(True),
    target_faces: int | None = Form(None, gt=0),
    cleanup_engine: str = Form("auto", description="auto, blender or trimesh"),
    quality: str = Form("medium", description="low, medium, high, ultra or custom"),
    image_max_dim: int | None = Form(None, ge=256, le=4096),
    target_length_mm: float = Form(200.0, gt=1, le=5000),
) -> dict:
    try:
        parsed = json.loads(azimuths)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="azimuths must be a JSON array") from exc
    if not isinstance(parsed, list) or len(parsed) != len(files) or len(files) < 1:
        raise HTTPException(status_code=400, detail="supply one azimuth per photo, at least one photo")

    upload_files: list[tuple[str, tuple[str, bytes, str]]] = []
    for index, upload in enumerate(files):
        name = upload.filename or f"view_{index}.png"
        content_type = upload.content_type or "image/png"
        upload_files.append(("files", (name, await upload.read(), content_type)))
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/reconstruct",
                files=upload_files,
                data={
                    "azimuths": azimuths,
                    "focal_px": str(focal_px),
                    "elevation_deg": str(elevation_deg),
                    "radius": str(radius),
                    "resolution": str(resolution),
                    "crops": crops or "",
                    "cleanup": str(cleanup).lower(),
                    "target_faces": "" if target_faces is None else str(target_faces),
                    "cleanup_engine": cleanup_engine,
                    "quality": quality,
                    "image_max_dim": "" if image_max_dim is None else str(image_max_dim),
                    "target_length_mm": str(target_length_mm),
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"photogrammetry worker failed: {type(exc).__name__}: {exc}",
        ) from exc

    if response.status_code >= 400:
        detail = response.text[:400].strip() or f"HTTP {response.status_code}"
        raise HTTPException(status_code=502, detail=f"photogrammetry worker returned {detail}")
    try:
        body = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="photogrammetry worker returned invalid JSON") from exc
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body


@router.get("/burn/ai/status")
def burn_ai_status() -> dict:
    """Whether an AI vision provider is configured for burn second opinions."""
    return provider_status()


@router.post("/burn/ai/analysis")
async def burn_ai_analysis(
    file: UploadFile = File(...),
    manual_json: str = Form("{}"),
) -> dict:
    """Ask the configured VLM for a second opinion on one hand photo.

    The result is returned alongside (never instead of) the manual colour
    analysis, and is not a validated burn assessment.
    """
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="AI analysis needs a hand photo")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="empty image")
    try:
        manual = json.loads(manual_json) if manual_json else {}
    except ValueError:
        manual = {}
    if not isinstance(manual, dict):
        manual = {}
    try:
        return analyse_burn(data, file.content_type or "image/jpeg", manual)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - provider errors vary
        raise HTTPException(status_code=502, detail=f"AI analysis failed: {exc}") from exc

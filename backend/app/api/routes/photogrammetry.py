"""Proxy to the separate local photogrammetry worker."""

from __future__ import annotations

import json

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.core.config import settings

router = APIRouter(prefix="/photogrammetry", tags=["photogrammetry"])


@router.get("/status")
def worker_status() -> dict:
    try:
        response = httpx.get(f"{settings.photogrammetry_worker_url}/health", timeout=5.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"photogrammetry worker unavailable: {exc}") from exc


@router.post("/reconstruct")
async def reconstruct(
    files: list[UploadFile] = File(..., description="Overlapping photos of one object"),
    azimuths: str = Form(..., description="JSON array of camera azimuth degrees"),
    focal_px: float = Form(500.0, gt=0),
    elevation_deg: float = Form(15.0),
    radius: float = Form(3.5, gt=0),
    resolution: int = Form(32, ge=8, le=128),
) -> dict:
    try:
        parsed = json.loads(azimuths)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="azimuths must be a JSON array") from exc
    if not isinstance(parsed, list) or len(parsed) != len(files) or len(files) < 2:
        raise HTTPException(status_code=400, detail="supply one azimuth per photo, at least two photos")

    upload_files: list[tuple[str, tuple[str, bytes, str]]] = []
    for index, upload in enumerate(files):
        name = upload.filename or f"view_{index}.png"
        content_type = upload.content_type or "image/png"
        upload_files.append(("files", (name, await upload.read(), content_type)))
    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(
                f"{settings.photogrammetry_worker_url}/reconstruct",
                files=upload_files,
                data={
                    "azimuths": azimuths,
                    "focal_px": str(focal_px),
                    "elevation_deg": str(elevation_deg),
                    "radius": str(radius),
                    "resolution": str(resolution),
                },
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"photogrammetry worker failed: {exc}") from exc

    body = response.json()
    if "error" in body:
        raise HTTPException(status_code=400, detail=body["error"])
    return body

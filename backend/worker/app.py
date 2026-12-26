"""Separate local worker for non-AI photogrammetry.

Reconstruction runs as a background job so the browser never waits on a long
CPU-bound call. Poll ``/jobs/{job_id}`` for progress and the finished GLB.

Run with OpenCV/scikit-image from requirements-worker.txt, not the Vercel
backend bundle:

    uvicorn worker.app:app --host 127.0.0.1 --port 8010
"""

from __future__ import annotations

import base64
import io
import json
import os
import subprocess
import threading
import time
import uuid
from typing import Any

import cv2
import numpy as np
import trimesh
from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from app.convert.camera_pose import orbit_pose
from app.convert.hand_service import (
    ensure_model,
    reconstruct_hand,
    reconstruct_hand_ai,
    reconstruct_hand_panorama,
)
from app.convert.hand_video import reconstruct_hand_video
from app.convert.mesh_cleanup import cleanup_glb
from app.convert.model_import import (
    _texture_image,
    import_model,
    load_model,
    triage_textured_model,
)
from app.convert.model_render import render_best_view, strip_emissive
from app.convert.object_photo import reconstruct_object
from app.convert.photogrammetry_sfm import reconstruct_known_poses
from app.providers.burn_ai import analyse_burn

DETAIL_PRESETS = {
    "low": {"resolution": 24, "target_faces": 5000, "image_max_dim": 768},
    "medium": {"resolution": 48, "target_faces": 20000, "image_max_dim": 1024},
    "high": {"resolution": 96, "target_faces": 60000, "image_max_dim": 1536},
    "ultra": {"resolution": 128, "target_faces": None, "image_max_dim": 2048},
}

_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()


def _memory_gb() -> float:
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return round(pages * page_size / (1024**3), 2)
    except (ValueError, OSError, AttributeError):
        return 0.0


def _detail_settings(
    quality: str,
    resolution: int,
    target_faces: int | None,
    image_max_dim: int | None,
) -> dict:
    preset = DETAIL_PRESETS.get(quality.lower())
    if preset:
        resolution = int(preset["resolution"])
        target_faces = preset["target_faces"]
        image_max_dim = int(preset["image_max_dim"])
    return {
        "quality": quality if preset else "custom",
        "resolution": resolution,
        "target_faces": target_faces,
        "image_max_dim": image_max_dim or 1024,
        "cpu_count": os.cpu_count() or 1,
        "memory_gb": _memory_gb(),
    }


def _parse_crops(value: str, count: int) -> list[tuple[float, float, float, float] | None]:
    if not value or not value.strip():
        return [None] * count
    try:
        raw = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"crops must be a JSON array: {exc}") from exc
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError("supply one crop per photo")
    result: list[tuple[float, float, float, float] | None] = []
    for item in raw:
        if item is None:
            result.append(None)
            continue
        if not isinstance(item, list) or len(item) != 4:
            raise ValueError("each crop needs [x, y, width, height] in percent")
        x, y, width, height = (float(number) for number in item)
        if min(x, y) < 0 or width <= 0 or height <= 0 or x + width > 100 or y + height > 100:
            raise ValueError("crop box must stay inside the image")
        result.append((x, y, width, height))
    return result


def _apply_crop(image: np.ndarray, crop: tuple[float, float, float, float] | None) -> np.ndarray:
    if crop is None:
        return image
    height, width = image.shape[:2]
    x, y, box_w, box_h = crop
    left = max(0, round(x / 100 * width))
    top = max(0, round(y / 100 * height))
    right = min(width, round((x + box_w) / 100 * width))
    bottom = min(height, round((y + box_h) / 100 * height))
    masked = image.copy()
    masked[:top, :] = 255
    masked[bottom:, :] = 255
    masked[:, :left] = 255
    masked[:, right:] = 255
    return masked


def _set_job(job_id: str, **changes: Any) -> None:
    with _jobs_lock:
        if job_id in _jobs:
            _jobs[job_id].update(changes)


def _progress(job_id: str, percent: int, message: str) -> None:
    _set_job(job_id, progress=percent, message=message)


def _run_job(job_id: str, payload: dict[str, Any]) -> None:
    _set_job(job_id, status="running", progress=5, message="Preparing photos")
    try:
        started = time.monotonic()
        images: list[np.ndarray] = payload["images"]
        alpha_masks: list[np.ndarray | None] = payload["alpha_masks"]
        detail = payload["detail"]
        angle_values = payload["angles"]

        images = [
            _apply_crop(image, crop)
            for image, crop in zip(images, payload["crops"], strict=True)
        ]
        masks = [
            _apply_crop_to_mask(mask, crop) if mask is not None else None
            for mask, crop in zip(alpha_masks, payload["crops"], strict=True)
        ]
        focal_px = payload["focal_px"]
        max_dimension = max(max(image.shape[:2]) for image in images)
        scale = min(1.0, float(detail["image_max_dim"]) / max_dimension)
        if scale < 1.0:
            resized: list[np.ndarray] = []
            resized_masks: list[np.ndarray | None] = []
            for index, image in enumerate(images):
                height, width = image.shape[:2]
                resized.append(
                    cv2.resize(
                        image,
                        (max(1, round(width * scale)), max(1, round(height * scale))),
                        interpolation=cv2.INTER_AREA,
                    )
                )
                mask = masks[index]
                resized_masks.append(
                    cv2.resize(
                        mask.astype(np.uint8),
                        (max(1, round(width * scale)), max(1, round(height * scale))),
                        interpolation=cv2.INTER_NEAREST,
                    ).astype(bool)
                    if mask is not None
                    else None
                )
            images = resized
            masks = resized_masks
            focal_px *= scale

        if len(images) == 1:
            # One photo: the hand-style silhouette inflation replaces the
            # multi-view visual hull, which needs at least two views.
            _progress(job_id, 30, "Building the surface from the photo")
            detail_name = {
                "low": "draft",
                "medium": "balanced",
                "high": "ultra",
                "ultra": "ultra",
            }.get(str(detail["quality"]).lower(), "balanced")
            mesh, object_meta = reconstruct_object(
                images,
                masks,
                detail=detail_name,
                target_length_mm=payload["target_length_mm"],
            )
            _progress(job_id, 80, "Exporting mesh")
            buffer = io.BytesIO()
            mesh.export(buffer, file_type="glb")
            _set_job(
                job_id,
                status="completed",
                progress=100,
                message="Done",
                result={
                    "status": "completed",
                    "watertight": bool(mesh.is_watertight),
                    "faces": int(len(mesh.faces)),
                    "vertices": int(len(mesh.vertices)),
                    "extents_mm": [round(float(value), 4) for value in mesh.extents],
                    "volume_mm3": round(float(mesh.volume), 4),
                    "cleanup": None,
                    "detail": {
                        **detail,
                        "elapsed_seconds": round(time.monotonic() - started, 2),
                        "source_images": 1,
                    },
                    "object": object_meta,
                    "artifacts_base64": {
                        "glb": base64.b64encode(buffer.getvalue()).decode("ascii")
                    },
                },
            )
            return

        _progress(job_id, 15, "Estimating camera poses")
        poses = [orbit_pose(angle, payload["elevation_deg"], payload["radius"]) for angle in angle_values]
        result = reconstruct_known_poses(
            images,
            poses,
            detail["resolution"],
            focal_px=focal_px,
            masks=masks if any(mask is not None for mask in masks) else None,
        )

        _progress(job_id, 65, "Exporting mesh")
        buffer = io.BytesIO()
        result.mesh.export(buffer, file_type="glb")
        glb = buffer.getvalue()
        cleanup_meta: dict | None = None
        if payload["cleanup"]:
            _progress(job_id, 75, "Cleaning mesh")
            try:
                glb, cleanup_meta = cleanup_glb(
                    glb,
                    target_faces=detail["target_faces"],
                    engine=payload["cleanup_engine"],
                )
            except (ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                cleanup_meta = {"engine": payload["cleanup_engine"], "error": str(exc)}

        final_mesh = trimesh.load(io.BytesIO(glb), file_type="glb", force="mesh")
        # glTF splits vertices at UV/normal seams; report watertightness on the
        # welded geometry so the field reflects the surface, not the indexing.
        welded = final_mesh.copy()
        welded.merge_vertices()
        output = {
            "status": "completed",
            "watertight": bool(welded.is_watertight),
            "faces": int(len(final_mesh.faces)),
            "vertices": int(len(final_mesh.vertices)),
            "extents_mm": [round(float(value), 4) for value in final_mesh.extents],
            "volume_mm3": round(float(final_mesh.volume), 4),
            "cleanup": cleanup_meta,
            "detail": {
                **detail,
                "elapsed_seconds": round(time.monotonic() - started, 2),
                "source_images": len(images),
            },
            "artifacts_base64": {"glb": base64.b64encode(glb).decode("ascii")},
        }
        _set_job(job_id, status="completed", progress=100, message="Done", result=output)
    except Exception as exc:  # noqa: BLE001 - jobs must never hang
        _set_job(
            job_id,
            status="failed",
            error=f"{type(exc).__name__}: {exc}",
            message="Failed",
        )


def _apply_crop_to_mask(mask: np.ndarray, crop: tuple[float, float, float, float] | None) -> np.ndarray:
    if crop is None:
        return mask.copy()
    height, width = mask.shape
    x, y, box_w, box_h = crop
    left = max(0, round(x / 100 * width))
    top = max(0, round(y / 100 * height))
    right = min(width, round((x + box_w) / 100 * width))
    bottom = min(height, round((y + box_h) / 100 * height))
    masked = np.zeros_like(mask, dtype=bool)
    masked[top:bottom, left:right] = mask[top:bottom, left:right]
    return masked


def _maybe_cleanup(glb: bytes, cleanup: bool, engine: str) -> tuple[bytes, dict | None]:
    """Run optional mesh cleanup; Blender is used when it is installed."""
    if not cleanup:
        return glb, None
    try:
        return cleanup_glb(glb, engine=engine)
    except Exception as exc:  # noqa: BLE001 - subprocess and trimesh errors vary
        return glb, {"engine": engine, "error": str(exc)}


app = FastAPI(title="3DSculpt photogrammetry worker")


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "worker": "photogrammetry",
        "mode": "local-only",
        "cpu_count": os.cpu_count() or 1,
        "memory_gb": _memory_gb(),
        "presets": sorted(DETAIL_PRESETS),
    }


@app.get("/hand/status")
def hand_status() -> dict:
    return {
        "status": "ok" if ensure_model().exists() else "missing",
        "model": str(ensure_model()),
        "detail_levels": ["draft", "balanced", "ultra"],
        "landmarks_per_hand": 21,
        "mode": "landmark-parametric",
    }


@app.post("/hand/reconstruct")
async def hand_reconstruct(
    files: list[UploadFile] = File(..., description="Hand photos, front/back or sweep frames"),
    detail: str = Form("balanced", description="draft, balanced or ultra"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    forearm_mm: float = Form(120.0, ge=0, le=500),
    cleanup: bool = Form(False, description="Run mesh cleanup before export"),
    cleanup_engine: str = Form("auto", description="auto, blender or trimesh"),
    body_segment: str = Form("", description="Lund-Browder surface segment id (empty = hand)"),
    age_band: str = Form("adult"),
) -> dict:
    images: list[np.ndarray] = []
    for upload in files:
        raw = await upload.read()
        decoded = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
        if decoded is None:
            return {"error": f"could not decode {upload.filename}"}
        if decoded.ndim == 3 and decoded.shape[2] == 4:
            colour = decoded[:, :, :3].copy()
            colour[decoded[:, :, 3] <= 8] = 255
            images.append(colour)
        elif decoded.ndim == 2:
            images.append(cv2.cvtColor(decoded, cv2.COLOR_GRAY2BGR))
        else:
            images.append(decoded[:, :, :3].copy())
    try:
        mesh, meta = reconstruct_hand(
            images,
            detail=detail,
            target_length_mm=target_length_mm,
            forearm_mm=forearm_mm,
            body_segment=body_segment or None,
            age_band=age_band,
        )
    except (ValueError, RuntimeError) as exc:
        return {"error": str(exc)}
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    glb, cleanup_meta = _maybe_cleanup(buffer.getvalue(), cleanup, cleanup_engine)
    return {
        "status": "completed",
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "hand": meta,
        "cleanup": cleanup_meta,
        "artifacts_base64": {"glb": base64.b64encode(glb).decode("ascii")},
    }


@app.get("/hand/ai/status")
def hand_ai_status() -> dict:
    from app.convert import ai_segment

    available = ai_segment.sam_available()
    return {
        "status": "ok" if available else "unavailable",
        "mode": "ai",
        "runtime": "torch-cpu + segment-anything",
        "segmentation": "segment-anything vit_b",
        "model_present": ai_segment.MODEL_PATH.exists(),
    }


@app.post("/hand/ai/reconstruct")
async def hand_ai_reconstruct(
    files: list[UploadFile] = File(..., description="Hand photos"),
    detail: str = Form("balanced", description="draft, balanced or ultra"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    cleanup: bool = Form(False, description="Run mesh cleanup before export"),
    cleanup_engine: str = Form("auto", description="auto, blender or trimesh"),
) -> dict:
    images: list[np.ndarray] = []
    for upload in files:
        raw = await upload.read()
        decoded = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
        if decoded is None:
            return {"error": f"could not decode {upload.filename}"}
        if decoded.ndim == 3 and decoded.shape[2] == 4:
            colour = decoded[:, :, :3].copy()
            colour[decoded[:, :, 3] <= 8] = 255
            images.append(colour)
        elif decoded.ndim == 2:
            images.append(cv2.cvtColor(decoded, cv2.COLOR_GRAY2BGR))
        else:
            images.append(decoded[:, :, :3].copy())
    try:
        mesh, meta = reconstruct_hand_ai(
            images,
            detail=detail,
            target_length_mm=target_length_mm,
        )
    except (ValueError, RuntimeError) as exc:
        return {"error": str(exc)}
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    glb, cleanup_meta = _maybe_cleanup(buffer.getvalue(), cleanup, cleanup_engine)
    return {
        "status": "completed",
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "hand": meta,
        "cleanup": cleanup_meta,
        "artifacts_base64": {"glb": base64.b64encode(glb).decode("ascii")},
    }


@app.post("/hand/import")
async def hand_model_import(
    file: UploadFile = File(..., description="3D hand model (GLB, GLTF, OBJ, PLY, STL, OFF)"),
    unit_scale_mm: float = Form(1.0, gt=0, le=100000),
) -> dict:
    try:
        mesh, meta = import_model(
            await file.read(),
            file.filename or "model.glb",
            unit_scale_mm=unit_scale_mm,
        )
    except (ValueError, RuntimeError) as exc:
        return {"error": str(exc)}
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    return {
        "status": "completed",
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "hand": meta,
        "artifacts_base64": {"glb": base64.b64encode(buffer.getvalue()).decode("ascii")},
    }


@app.post("/hand/import/ai-estimate")
async def hand_model_ai_estimate(
    file: UploadFile = File(..., description="3D hand model to render and assess"),
) -> dict:
    """AI-only burn estimation for an imported model.

    The model is rendered from four sides with Blender; the clearest view is
    assessed by the configured vision model. No manual colour triage is used
    in this path.
    """
    data = await file.read()
    try:
        mesh = load_model(data, file.filename or "model.glb")
    except (ValueError, RuntimeError) as exc:
        return {"error": str(exc)}
    if _texture_image(mesh) is None:
        return {
            "status": "unavailable",
            "available": False,
            "mode": "ai",
            "reason": "this model has no texture atlas, so there is no surface colour to assess",
        }
    # Char evidence from the model's own texture gates the degree claim: a
    # "second" with a large near-black neutral share is really charred.
    triage = triage_textured_model(mesh)
    buffer = io.BytesIO()
    strip_emissive(mesh).export(buffer, file_type="glb")
    try:
        sheet, render_meta = render_best_view(buffer.getvalue())
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        return {
            "status": "unavailable",
            "available": False,
            "mode": "ai",
            "reason": str(exc),
        }
    try:
        result = analyse_burn(sheet, "image/png", {})
    except RuntimeError as exc:
        return {"error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - provider errors vary
        return {"error": f"AI burn estimation failed: {exc}"}
    dark_share = float(triage.get("dark_neutral_share", 0.0))
    pale_share = float(triage.get("pale_blister_share", 0.0))
    if (
        result.get("burn_degree") == "second"
        and result.get("severity") in {"moderate", "severe"}
        and dark_share >= 0.15
    ):
        result = {**result, "burn_degree": "third"}
    elif result.get("burn_degree") == "second" and pale_share < 0.01:
        # No pale blister texels in the model's own texture: a flat red patch
        # is first-degree at most, whatever the render suggested.
        degree = (
            "first" if result.get("severity") in {"mild", "moderate"} else "indeterminate"
        )
        result = {**result, "burn_degree": degree}
    return {
        "status": "completed",
        "available": True,
        "dark_neutral_share": round(dark_share, 4),
        "pale_blister_share": round(pale_share, 4),
        **result,
        **render_meta,
    }


@app.post("/hand/panorama/reconstruct")
async def hand_panorama_reconstruct(
    file: UploadFile = File(..., description="Panoramic hand photo"),
    detail: str = Form("balanced", description="draft, balanced or ultra"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    forearm_mm: float = Form(0.0, ge=0, le=500),
) -> dict:
    decoded = cv2.imdecode(
        np.frombuffer(await file.read(), np.uint8), cv2.IMREAD_COLOR
    )
    if decoded is None:
        return {"error": "could not decode the panorama image"}
    try:
        mesh, meta = reconstruct_hand_panorama(
            decoded,
            detail=detail,
            target_length_mm=target_length_mm,
            forearm_mm=forearm_mm,
        )
    except (ValueError, RuntimeError) as exc:
        return {"error": str(exc)}
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    return {
        "status": "completed",
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "hand": meta,
        "artifacts_base64": {"glb": base64.b64encode(buffer.getvalue()).decode("ascii")},
    }


@app.post("/hand/video/reconstruct")
async def hand_video_reconstruct(
    file: UploadFile = File(..., description="Hand/forearm sweep video"),
    detail: str = Form("balanced", description="draft, balanced or ultra"),
    target_length_mm: float = Form(180.0, gt=20, le=500),
    forearm_mm: float = Form(120.0, ge=0, le=500),
    max_frames: int = Form(12, ge=2, le=60),
) -> dict:
    content = await file.read()
    if not content:
        return {"error": "uploaded video is empty"}
    try:
        mesh, meta = reconstruct_hand_video(
            content,
            detail=detail,
            target_length_mm=target_length_mm,
            forearm_mm=forearm_mm,
            max_frames=max_frames,
        )
    except (ValueError, RuntimeError) as exc:
        return {"error": str(exc)}
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    return {
        "status": "completed",
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "hand": meta,
        "artifacts_base64": {"glb": base64.b64encode(buffer.getvalue()).decode("ascii")},
    }


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    with _jobs_lock:
        job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/cleanup")
async def cleanup_mesh(
    file: UploadFile = File(..., description="GLB mesh to clean"),
    target_faces: int | None = Form(None, gt=0),
    engine: str = Form("auto", description="auto, blender or trimesh"),
) -> dict:
    try:
        cleaned, meta = cleanup_glb(
            await file.read(), target_faces=target_faces, engine=engine
        )
    except (ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}
    return {
        "status": "completed",
        "cleanup": meta,
        "artifacts_base64": {"glb": base64.b64encode(cleaned).decode("ascii")},
    }


@app.post("/reconstruct")
async def reconstruct(
    files: list[UploadFile] = File(..., description="Overlapping photos of one object"),
    azimuths: str = Form(..., description="JSON array of camera azimuth degrees"),
    focal_px: float = Form(500.0, gt=0),
    elevation_deg: float = Form(15.0),
    radius: float = Form(3.5, gt=0),
    resolution: int = Form(32, ge=8, le=128),
    crops: str | None = Form(None, description="JSON array of [x,y,w,h] percent boxes"),
    cleanup: bool = Form(True, description="Run mesh cleanup before export"),
    target_faces: int | None = Form(None, gt=0),
    cleanup_engine: str = Form("auto", description="auto, blender or trimesh"),
    quality: str = Form("medium", description="low, medium, high, ultra or custom"),
    image_max_dim: int | None = Form(None, ge=256, le=4096),
    target_length_mm: float = Form(200.0, gt=1, le=5000),
) -> dict:
    detail = _detail_settings(quality, resolution, target_faces, image_max_dim)
    try:
        angles = json.loads(azimuths)
    except json.JSONDecodeError:
        return {"error": "azimuths must be a JSON array"}
    if not isinstance(angles, list) or len(angles) != len(files) or len(files) < 1:
        return {"error": "supply one azimuth per photo, at least one photo"}
    try:
        angle_values = [float(value) for value in angles]
    except (TypeError, ValueError):
        return {"error": "azimuth values must be numbers"}

    images: list[np.ndarray] = []
    alpha_masks: list[np.ndarray | None] = []
    for upload in files:
        raw = await upload.read()
        decoded = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
        if decoded is None:
            return {"error": f"could not decode {upload.filename}"}
        alpha: np.ndarray | None = None
        if decoded.ndim == 3 and decoded.shape[2] == 4:
            alpha = decoded[:, :, 3] > 8
            colour = decoded[:, :, :3]
            # Composite removed background onto white so GrabCut fallback is sane.
            image = colour.copy()
            image[~alpha] = 255
        elif decoded.ndim == 2:
            image = cv2.cvtColor(decoded, cv2.COLOR_GRAY2BGR)
        else:
            image = decoded[:, :, :3].copy()
        images.append(image)
        alpha_masks.append(alpha)

    try:
        crop_boxes = _parse_crops(crops or "", len(images))
    except ValueError as exc:
        return {"error": str(exc)}

    job_id = uuid.uuid4().hex[:10]
    payload = {
        "images": images,
        "angles": angle_values,
        "focal_px": focal_px,
        "elevation_deg": elevation_deg,
        "radius": radius,
        "detail": detail,
        "crops": crop_boxes,
        "alpha_masks": alpha_masks,
        "cleanup": cleanup,
        "cleanup_engine": cleanup_engine,
        "target_length_mm": target_length_mm,
    }
    with _jobs_lock:
        _jobs[job_id] = {
            "id": job_id,
            "status": "pending",
            "progress": 0,
            "message": "Queued",
            "result": None,
            "error": None,
        }
    threading.Thread(
        target=_run_job, args=(job_id, payload), name=f"photo3d-{job_id}", daemon=True
    ).start()
    return {"id": job_id, "status": "pending", "poll_url": f"/jobs/{job_id}"}

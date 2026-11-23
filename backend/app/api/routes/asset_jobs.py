"""Image-to-3D intake jobs and their downloadable task packages."""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse

from app.api.deps import DbSession
from app.core.config import settings
from app.core.security import IMAGE_EXTENSIONS, UploadValidationError, save_upload
from app.schemas import AssetJob
from app.services import asset_service

router = APIRouter(prefix="/asset-jobs", tags=["asset-jobs"])


@router.get("", response_model=list[AssetJob])
def list_jobs(db: DbSession) -> list[AssetJob]:
    return [AssetJob.model_validate(job) for job in asset_service.list_jobs(db)]


@router.post("", response_model=AssetJob, status_code=201)
async def create_job(
    db: DbSession,
    files: list[UploadFile] = File(..., description="Reference images"),
    asset_name: str = Form(...),
    asset_type: str = Form("pump"),
    plant: str = Form(""),
    description: str = Form(""),
    source_notes: str = Form(""),
) -> AssetJob:
    image_names: list[str] = []
    for upload in files:
        content = await upload.read()
        try:
            _, path = save_upload(
                settings.uploads_dir,
                upload.filename or "image",
                content,
                IMAGE_EXTENSIONS,
                settings.max_upload_bytes,
            )
        except UploadValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        image_names.append(path.name)

    job = asset_service.create_job(
        db,
        asset_name=asset_name,
        asset_type=asset_type,
        plant=plant,
        description=description,
        source_notes=source_notes,
        image_names=image_names,
    )
    return AssetJob.model_validate(job)


@router.get("/{job_id}", response_model=AssetJob)
def get_job(job_id: str, db: DbSession) -> AssetJob:
    job = asset_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Asset job not found")
    return AssetJob.model_validate(job)


@router.get("/{job_id}/task-prompt")
def get_task_prompt(job_id: str, db: DbSession) -> PlainTextResponse:
    job = asset_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Asset job not found")
    prompt = asset_service.build_task_prompt(job)
    return PlainTextResponse(
        content=prompt,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{job_id}_task_prompt.txt"'},
    )

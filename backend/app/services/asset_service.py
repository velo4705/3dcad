"""Asset, component and image-to-3D intake job operations."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, AssetGenerationJob, Component, utcnow


def list_assets(db: Session) -> list[Asset]:
    return list(db.scalars(select(Asset).order_by(Asset.id)).all())


def get_asset(db: Session, asset_id: str) -> Asset | None:
    return db.get(Asset, asset_id)


def list_components(db: Session, asset_id: str) -> list[Component]:
    return list(
        db.scalars(
            select(Component).where(Component.asset_id == asset_id).order_by(Component.id)
        ).all()
    )


def get_component(db: Session, component_id: str) -> Component | None:
    return db.get(Component, component_id)


def list_jobs(db: Session) -> list[AssetGenerationJob]:
    return list(db.scalars(select(AssetGenerationJob).order_by(AssetGenerationJob.created_at.desc())).all())


def get_job(db: Session, job_id: str) -> AssetGenerationJob | None:
    return db.get(AssetGenerationJob, job_id)


def build_task_prompt(job: AssetGenerationJob) -> str:
    """Build a realistic, copyable img2threejs task package from job metadata.

    This is a prompt/handoff document for a downstream modelling workflow — the POC
    never actually invokes a 3D reconstruction service.
    """
    images = "\n".join(f"  - {name}" for name in job.image_names) or "  - (none supplied)"
    node_ids = "casing, impeller, shaft, bearings, coupling, motor, seal"
    return "\n".join(
        [
            "IMG2THREEJS TASK PACKAGE — MFG VisualIQ (DEMO DATA)",
            "=" * 56,
            "",
            "1. OBJECTIVE",
            "   Reconstruct a review-ready 3D asset from the supplied reference images.",
            f"   Target asset: {job.asset_name}",
            f"   Asset type  : {job.asset_type}",
            f"   Plant/area  : {job.plant or 'not specified'}",
            "",
            "2. INPUTS",
            images,
            "",
            "3. SOURCE NOTES / OPERATOR CONTEXT",
            f"   {job.source_notes or 'No additional notes supplied.'}",
            "",
            "4. WORK DESCRIPTION",
            f"   {job.description or 'No description supplied.'}",
            "",
            "5. REQUIRED WORKFLOW",
            "   a. Pre-process images: de-skew, crop to asset silhouette, normalise exposure.",
            "   b. Establish scale from a known reference dimension in the images.",
            "   c. Recover camera poses and a coarse point cloud; clean outliers.",
            "   d. Build a watertight base mesh; decimate to a web-friendly polygon budget.",
            "   e. Re-project textures and bake a single albedo map (2048px max).",
            "   f. Segment the model and name nodes exactly: " + node_ids + ".",
            "   g. Export GLB/glTF with Y-up, metres as units, and named materials.",
            "   h. Generate a low-resolution preview thumbnail for the asset card.",
            "",
            "6. DELIVERABLES",
            f"   - glb/{job.id}.glb",
            f"   - preview/{job.id}.png",
            f"   - manifest/{job.id}.json (node ids, bounds, units, source image list)",
            "",
            "7. ACCEPTANCE / QA CHECKLIST",
            "   - All seven named nodes are present and selectable in the viewer.",
            "   - No inverted normals, floating parts, or orphaned meshes.",
            "   - Approximate proportions match the reference images and plant dimensions.",
            "   - Texture has no obvious seams or baked-in background.",
            "   - File loads with no external dependencies and is under 25 MB.",
            "",
            "8. SAFETY / DATA HANDLING",
            "   - Synthetic demo imagery only. Never connect to PLCs or live plant systems.",
            "   - Treat uploaded images as untrusted bytes; do not execute or interpret them.",
            "",
            f"Generated: {datetime.utcnow().isoformat(timespec='seconds')}Z | Job: {job.id}",
            "Status at generation: " + job.status,
        ]
    )


def create_job(
    db: Session,
    *,
    asset_name: str,
    asset_type: str,
    plant: str,
    description: str,
    source_notes: str,
    image_names: list[str],
) -> AssetGenerationJob:
    job = AssetGenerationJob(
        id=f"JOB-{uuid.uuid4().hex[:10].upper()}",
        asset_name=asset_name,
        asset_type=asset_type or "pump",
        plant=plant,
        description=description,
        source_notes=source_notes,
        status="Submitted",
        created_at=utcnow(),
        image_names=image_names,
        task_prompt="",
    )
    job.task_prompt = build_task_prompt(job)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job

"""Pydantic v2 models mirroring the conversion API contract exactly."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ConversionDownloads(BaseModel):
    """Download URLs for a job's exported meshes."""

    model_config = ConfigDict(extra="ignore")

    obj: str
    glb: str
    stl: str


class ConversionResult(BaseModel):
    """Metadata returned by ``POST /conversion/convert`` and the job reads."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    source_filename: str
    source_format: str
    operation: str
    status: str
    source_units: str
    unit_scale_to_mm: float
    source_dimensions_mm: list[float]
    output_bbox_mm: list[float]
    declared_dimensions_mm: list[float]
    measurement_error_mm: float | None
    depth_mm: float
    profile_count: int
    hole_count: int
    vertex_count: int
    face_count: int
    watertight: bool
    volume_mm3: float
    warnings: list[str]
    created_at: str
    downloads: ConversionDownloads
    # Inline base64 artifacts for stateless serverless deployments.
    artifacts_base64: dict[str, str] | None = None


class TracePreview(BaseModel):
    """Editable outline returned before any mesh is built."""

    outer: list[list[float]]
    holes: list[list[list[float]]]
    warnings: list[str] = []


class ConversionJobAccepted(BaseModel):
    """Job acceptance. On serverless the result is returned inline instead."""

    id: str
    status: str
    poll_url: str
    result: ConversionResult | None = None


class ConversionJobStatus(BaseModel):
    """Polling response for an async conversion job."""

    id: str
    status: str
    error: str | None = None
    result: ConversionResult | None = None
    progress: int = 0
    stage: str = "queued"
    message: str = ""


class LocalConverterCapability(BaseModel):
    status: str
    formats: list[str]
    operations: list[str]
    exports: list[str]
    description: str


class ProviderCapability(BaseModel):
    key: str
    name: str
    status: str
    kind: str
    description: str


class ConversionCapabilities(BaseModel):
    local_vector_converter: LocalConverterCapability
    providers: list[ProviderCapability]

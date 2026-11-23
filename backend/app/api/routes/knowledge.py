"""Knowledge document ingestion, listing, deletion and local retrieval."""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from app.api.deps import DbSession
from app.core.config import settings
from app.core.security import KNOWLEDGE_EXTENSIONS, UploadValidationError, save_upload
from app.schemas import KnowledgeDocument, KnowledgeSearchRequest, SearchResult
from app.services import knowledge_service

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("/documents", response_model=list[KnowledgeDocument])
def list_documents(db: DbSession) -> list[KnowledgeDocument]:
    return [KnowledgeDocument.model_validate(doc) for doc in knowledge_service.list_documents(db)]


@router.post(
    "/documents", response_model=KnowledgeDocument, status_code=status.HTTP_201_CREATED
)
async def upload_document(
    db: DbSession,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    asset_applicability: str | None = Form(None),
) -> KnowledgeDocument:
    content = await file.read()
    try:
        display_name, stored_path = save_upload(
            settings.uploads_dir,
            file.filename or "document",
            content,
            KNOWLEDGE_EXTENSIONS,
            settings.max_upload_bytes,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        document = knowledge_service.ingest_document(
            db, stored_path, display_name, title, asset_applicability
        )
    except Exception as exc:
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Could not ingest document: {exc}") from exc
    return KnowledgeDocument.model_validate(document)


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, db: DbSession) -> dict:
    deleted, chunks_removed = knowledge_service.delete_document(db, document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"deleted": True, "chunks_removed": chunks_removed}


@router.post("/search", response_model=list[SearchResult])
def search(payload: KnowledgeSearchRequest, db: DbSession) -> list[SearchResult]:
    return knowledge_service.search(db, payload.query, payload.asset_id, payload.top_k)

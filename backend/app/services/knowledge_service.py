"""Knowledge ingestion, chunking, FTS5 indexing, retrieval and deletion.

Retrieval is lexical (SQLite FTS5 + token-overlap scoring) so the POC needs no external
vector database and works fully offline. All SQL is parameterized.
"""

from __future__ import annotations

import json
import logging
import math
import re
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.base import fts_table_exists
from app.models import KnowledgeChunk, KnowledgeDocument
from app.models import KnowledgeDocument as Document
from app.schemas import SearchResult

logger = logging.getLogger(__name__)

CHUNK_SIZE = 800
CHUNK_OVERLAP = 120

STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
        "from", "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "our",
        "should", "tell", "the", "to", "what", "when", "where", "which", "who",
        "with", "you", "your", "about", "please", "show", "give", "need", "check",
    }
)

_HEADING_RE = re.compile(r"^\s*#{1,6}\s+(.+?)\s*$")
_SECTION_RE = re.compile(r"^\s*(?:section|section\s*\d+[:.]?|chapter\s*\d+[:.]?)\s*(.*)$", re.I)


def _tokenize(value: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", value.lower()) if t not in STOPWORDS]


def list_documents(db: Session) -> list[KnowledgeDocument]:
    return list(
        db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.upload_date.desc())).all()
    )


def get_document(db: Session, document_id: str) -> Document | None:
    return db.get(Document, document_id)


def _index_chunk(db: Session, chunk: KnowledgeChunk) -> None:
    if not fts_table_exists(db):
        return
    try:
        db.execute(
            text(
                "INSERT INTO knowledge_fts (chunk_id, document_id, text, section) "
                "VALUES (:chunk_id, :document_id, :text, :section)"
            ),
            {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "text": chunk.text,
                "section": chunk.section,
            },
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Failed to FTS-index chunk %s: %s", chunk.id, exc)


def unindex_document(db: Session, document_id: str) -> int:
    """Remove a document's chunks from the FTS index; returns rows removed."""
    if not fts_table_exists(db):
        return 0
    result = db.execute(
        text("DELETE FROM knowledge_fts WHERE document_id = :document_id"),
        {"document_id": document_id},
    )
    return int(result.rowcount or 0)


def _extract_blocks(path: Path) -> list[tuple[str, int, str]]:
    """Return ``(text, page, section)`` blocks from a TXT/MD/PDF upload."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            import fitz  # PyMuPDF

            pdf = fitz.open(path)
            blocks: list[tuple[str, int, str]] = []
            for index, page in enumerate(pdf, start=1):
                page_text = page.get_text("text").strip()
                if page_text:
                    blocks.append((page_text, index, f"Page {index}"))
            pdf.close()
            return blocks or [("No machine-readable text found in this PDF.", 1, "Page 1")]
        except Exception as exc:  # pragma: no cover - malformed PDF
            logger.warning("PDF extraction failed for %s: %s", path.name, exc)
            return [("PDF text could not be extracted.", 1, "Page 1")]

    raw = path.read_text(encoding="utf-8", errors="replace")
    blocks = []
    current_section = "Document"
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            blocks.append((body, 1, current_section))
        buffer.clear()

    for line in raw.splitlines():
        heading = _HEADING_RE.match(line)
        section = _SECTION_RE.match(line)
        if heading or (section and len(line.strip()) < 100):
            flush()
            current_section = (heading.group(1) if heading else section.group(1)).strip()
            current_section = current_section or "Document"
        else:
            buffer.append(line)
    flush()
    return blocks or [("Document contains no readable text.", 1, "Document")]


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Word-aware chunking with a fixed character budget and trailing-word overlap."""
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for word in words:
        addition = len(word) + (1 if current else 0)
        if current and current_len + addition > size:
            chunks.append(" ".join(current))
            tail: list[str] = []
            tail_len = 0
            for previous in reversed(current):
                cost = len(previous) + (1 if tail else 0)
                if tail_len + cost > overlap:
                    break
                tail.insert(0, previous)
                tail_len += cost
            current = tail
            current_len = tail_len
        current.append(word)
        current_len += len(word) + (1 if len(current) > 1 else 0)

    if current:
        chunks.append(" ".join(current))
    return chunks


def create_document(
    db: Session,
    *,
    document_id: str,
    title: str,
    doc_type: str,
    asset_applicability: list[str],
    source_name: str,
    storage_path: str | None,
    blocks: list[tuple[str, int, str]],
    ingestion_status: str = "indexed",
) -> KnowledgeDocument:
    """Persist a document and all of its chunks, then index them for retrieval."""
    document = KnowledgeDocument(
        id=document_id,
        title=title,
        doc_type=doc_type,
        asset_applicability=asset_applicability,
        source_name=source_name,
        storage_path=storage_path,
        ingestion_status=ingestion_status,
        chunk_count=0,
    )
    db.add(document)
    db.flush()

    index = 0
    for body, page, section in blocks:
        for piece in chunk_text(body):
            chunk_id = f"{document_id}-c{index + 1:03d}"
            reference = f"{source_name} · {section} · p.{page}"
            chunk = KnowledgeChunk(
                id=chunk_id,
                document_id=document_id,
                chunk_index=index,
                text=piece,
                page=page,
                section=section,
                source_ref=reference,
            )
            db.add(chunk)
            db.flush()
            _index_chunk(db, chunk)
            index += 1

    document.chunk_count = index
    db.commit()
    db.refresh(document)
    return document


def ingest_document(
    db: Session,
    stored_path: Path,
    display_name: str,
    title: str | None = None,
    asset_applicability: str | None = None,
) -> KnowledgeDocument:
    """Ingest an already-validated upload into the local knowledge base."""
    import uuid

    applicability = [part.strip() for part in (asset_applicability or "").split(",") if part.strip()]
    if not applicability:
        applicability = ["*"]
    clean_title = (title or "").strip() or display_name.rsplit(".", 1)[0].replace("_", " ").replace("-", " ")
    doc_type = {"pdf": "manual", "txt": "note", "md": "procedure"}.get(
        stored_path.suffix.lower().lstrip("."), "document"
    )
    return create_document(
        db,
        document_id=f"DOC-{uuid.uuid4().hex[:12].upper()}",
        title=clean_title,
        doc_type=doc_type,
        asset_applicability=applicability,
        source_name=display_name,
        storage_path=str(stored_path),
        blocks=_extract_blocks(stored_path),
    )


def _applicable(asset_ids: list[str], asset_id: str | None) -> bool:
    if asset_id is None or not asset_ids:
        return True
    return "*" in asset_ids or asset_id in asset_ids


def search(
    db: Session, query: str, asset_id: str | None = None, top_k: int = 5
) -> list[SearchResult]:
    """Retrieve the most relevant chunks with bounded, explainable scores."""
    tokens = _tokenize(query)
    if not tokens:
        return []
    unique_tokens = list(dict.fromkeys(tokens))
    required_overlap = max(1, math.ceil(len(set(tokens)) * 0.2))

    metadata: dict[str, dict] = {}
    rows = db.execute(
        text(
            "SELECT c.id, c.document_id, c.text, c.page, c.section, c.source_ref, "
            "c.chunk_index, d.title, d.asset_applicability "
            "FROM knowledge_chunks c JOIN knowledge_documents d ON d.id = c.document_id"
        )
    ).all()
    for row in rows:
        try:
            applicability = json.loads(row[8]) if row[8] else []
        except (TypeError, ValueError):
            applicability = []
        if not _applicable(applicability, asset_id):
            continue
        metadata[row[0]] = {
            "document_id": row[1],
            "text": row[2] or "",
            "page": int(row[3] or 1),
            "section": row[4] or "Document",
            "source_ref": row[5] or "",
            "chunk_index": int(row[6] or 0),
            "title": row[7] or "Untitled",
        }

    candidates: list[tuple[float, str]] = []
    fts_quality: dict[str, float] = {}

    if fts_table_exists(db):
        match_query = " OR ".join(f'"{token}"' for token in unique_tokens)
        try:
            fts_rows = db.execute(
                text(
                    "SELECT chunk_id, bm25(knowledge_fts) AS rank "
                    "FROM knowledge_fts WHERE knowledge_fts MATCH :query LIMIT 500"
                ),
                {"query": match_query},
            ).all()
            for fts_row in fts_rows:
                # bm25() is negative; smaller magnitude means a stronger match.
                fts_quality[fts_row[0]] = 1.0 / (1.0 + abs(float(fts_row[1])))
        except Exception as exc:  # pragma: no cover - malformed user query guard
            logger.warning("FTS query failed (%s); using overlap fallback", exc)

    iterable = list(fts_quality.items()) if fts_quality else [
        (chunk_id, 0.0) for chunk_id in metadata
    ]
    for chunk_id, quality in iterable:
        meta = metadata.get(chunk_id)
        if meta is None:
            continue
        chunk_tokens = set(_tokenize(meta["text"]))
        overlap = len(set(tokens) & chunk_tokens)
        if overlap < required_overlap:
            continue
        coverage = overlap / max(1, len(set(tokens)))
        score = round(min(1.0, 0.65 * coverage + 0.35 * quality), 4)
        candidates.append((score, chunk_id))

    candidates.sort(key=lambda item: (-item[0], metadata[item[1]]["chunk_index"]))
    results: list[SearchResult] = []
    for score, chunk_id in candidates[:top_k]:
        meta = metadata[chunk_id]
        results.append(
            SearchResult(
                document_id=meta["document_id"],
                document_title=meta["title"],
                chunk_id=chunk_id,
                text=meta["text"],
                page=meta["page"],
                section=meta["section"],
                score=score,
                source_ref=meta["source_ref"],
            )
        )
    return results


def delete_document(db: Session, document_id: str) -> tuple[bool, int]:
    """Delete a document, its chunks, its FTS rows and its stored upload blob."""
    document = get_document(db, document_id)
    if document is None:
        return False, 0
    chunks_removed = len(document.chunks)
    stored_path = document.storage_path
    unindex_document(db, document_id)
    db.delete(document)
    db.commit()

    if stored_path:
        try:
            candidate = Path(stored_path).resolve()
            if candidate.parent == settings.uploads_dir.resolve() and candidate.is_file():
                candidate.unlink()
        except OSError as exc:  # pragma: no cover - best-effort cleanup
            logger.warning("Could not remove upload %s: %s", stored_path, exc)
    return True, chunks_removed

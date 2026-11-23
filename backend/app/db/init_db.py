"""Database initialization: create tables, rebuild the FTS5 index, seed demo data.

This project uses the documented ``Base.metadata.create_all`` initialization path;
Alembic configuration is included for teams that prefer migrations. Both paths are
idempotent and safe on restart.
"""

from __future__ import annotations

import logging

from sqlalchemy import select, text

from app.core.config import settings
from app.db.base import Base, SessionLocal, engine, fts_table_exists
from app.models import KnowledgeChunk

logger = logging.getLogger(__name__)

FTS_INSERT = text(
    "INSERT INTO knowledge_fts (chunk_id, document_id, text, section) "
    "VALUES (:chunk_id, :document_id, :text, :section)"
)


def rebuild_fts_index(db) -> int:
    """Recreate the FTS5 index contents from the authoritative chunk table.

    Returns the number of indexed chunks. Falls back to a no-op (with a warning) on
    SQLite builds without FTS5; retrieval then uses a token-overlap fallback.
    """
    try:
        if fts_table_exists(db):
            db.execute(text("DELETE FROM knowledge_fts"))
        else:
            db.execute(
                text(
                    "CREATE VIRTUAL TABLE knowledge_fts USING fts5("
                    "chunk_id UNINDEXED, document_id UNINDEXED, text, section, "
                    "tokenize='unicode61')"
                )
            )
    except Exception as exc:  # pragma: no cover - depends on SQLite build
        logger.warning("FTS5 unavailable (%s); using token-overlap retrieval", exc)
        return 0

    count = 0
    for chunk in db.scalars(select(KnowledgeChunk)):
        try:
            db.execute(
                FTS_INSERT,
                {
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "text": chunk.text,
                    "section": chunk.section,
                },
            )
            count += 1
        except Exception as exc:  # pragma: no cover - defensive per-row guard
            logger.warning("Could not index chunk %s: %s", chunk.id, exc)
    return count


def initialize_database() -> None:
    """Create the schema and rebuild the local search index."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        try:
            rebuild_fts_index(db)
            db.commit()
        except Exception as exc:  # pragma: no cover - keep startup resilient
            db.rollback()
            logger.warning("FTS index rebuild skipped: %s", exc)


def seed_database() -> None:
    """Insert demo entities. Safe to call repeatedly (no duplicates)."""
    from app.seed.seed_data import seed_all

    with SessionLocal() as db:
        seed_all(db)


def initialize_and_seed() -> None:
    """Startup hook used by the FastAPI lifespan."""
    initialize_database()
    seed_database()


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    initialize_and_seed()
    print(f"Database initialized and seeded at {settings.database_url}")

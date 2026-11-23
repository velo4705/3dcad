"""Initial schema (create_all-backed).

The runtime initialization path is Base.metadata.create_all; this revision mirrors it
for teams that run Alembic. It is idempotent and also creates the FTS5 index table.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-23
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

FTS_CREATE = """
CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
    chunk_id UNINDEXED, document_id UNINDEXED, text, section, tokenize='unicode61'
)
"""


def upgrade() -> None:
    import app.models  # noqa: F401  register tables
    from app.db.base import Base

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    try:
        bind.execute(text(FTS_CREATE))
    except Exception:  # pragma: no cover - FTS5 unavailable in this SQLite build
        pass


def downgrade() -> None:
    import app.models  # noqa: F401
    from app.db.base import Base

    bind = op.get_bind()
    try:
        bind.execute(text("DROP TABLE IF EXISTS knowledge_fts"))
    except Exception:  # pragma: no cover
        pass
    Base.metadata.drop_all(bind=bind)

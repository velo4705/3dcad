"""Isolated temporary SQLite database and seeded TestClient for every test."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

# Set the environment BEFORE importing the app (settings/engine are built at import).
_TMP_DIR = tempfile.mkdtemp(prefix="visualiq-tests-")
os.environ["VISUALIQ_DATABASE_URL"] = f"sqlite:///{_TMP_DIR}/test.db"
os.environ["VISUALIQ_DATA_DIR"] = f"{_TMP_DIR}/data"

from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.db.init_db import initialize_database  # noqa: E402
from app.main import app  # noqa: E402
from app.seed.seed_data import seed_all  # noqa: E402


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """Fresh, seeded database per test. Startup lifespan also runs idempotently."""
    Base.metadata.drop_all(bind=engine)
    initialize_database()
    with SessionLocal() as db:
        seed_all(db)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session():
    """Direct ORM session for service-level checks (same test database)."""
    with SessionLocal() as db:
        yield db

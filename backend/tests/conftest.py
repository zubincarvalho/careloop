"""Test setup: a throwaway SQLite file and mock LLM mode, set before the app is imported."""

import os
import tempfile

# TEST_DATABASE_URL runs the suite against Postgres instead; its tables are dropped each test.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp.name}"
os.environ["LLM_MODE"] = "mock"
os.environ["SOAP_MODE"] = "mock"
os.environ["AGENT_REPLAY_DELAY"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import reset_db, seed  # noqa: E402


@pytest.fixture()
def db():
    reset_db()
    with SessionLocal() as session:
        seed(session, with_demo_plans=False)
        yield session


@pytest.fixture()
def client(db):
    return TestClient(app)

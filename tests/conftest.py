"""Test setup: SQLite + local storage, so tests need no AWS or PostgreSQL.
Run from repo root:  pip install -r app/requirements.txt pytest httpx && python -m pytest tests -v
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp()
os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "SESSION_SECRET": "test-secret",
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "admin-test-pass",
    "STORAGE_BACKEND": "local",
    "LOCAL_UPLOAD_DIR": f"{_tmp}/uploads",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client_factory():
    def make():
        c = TestClient(app)
        c.__enter__()  # runs startup (create tables, seed admin)
        return c
    return make


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


def register(client, username, password="password123"):
    return client.post("/register", data={"username": username, "password": password}, follow_redirects=False)


@pytest.fixture
def admin(client_factory):
    c = client_factory()
    assert login(c, "admin", "admin-test-pass").headers["location"] == "/dashboard"
    return c


@pytest.fixture
def make_user(client_factory):
    counter = {"n": 0}

    def _make(prefix="user"):
        counter["n"] += 1
        name = f"{prefix}{os.getpid()}_{counter['n']}_{id(counter)}"
        c = client_factory()
        register(c, name)
        login(c, name, "password123")
        return c, name
    return _make

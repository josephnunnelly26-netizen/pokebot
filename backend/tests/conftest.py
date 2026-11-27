import os
import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet

_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "correct-horse-battery",
    "COOKIE_SECURE": "false",
    "FRONTEND_DIR": f"{_tmp}/nofrontend",
    "HEARTBEAT_FILE": f"{_tmp}/hb",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

H = {"X-Requested-With": "pokebot"}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "admin", "password": "correct-horse-battery"}, headers=H)
        assert r.status_code == 200, r.text
        c.headers.update(H)
        yield c

"""Tests run on a fresh, separate database, so they never touch demo data."""

import os
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "db"), str(ROOT / "backend")]

TEST_DB = "supermart_test"
os.environ["POSTGRES_DB"] = TEST_DB

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402

os.environ["APP_TODAY"] = get_settings().seed_today.isoformat()
get_settings.cache_clear()

import seed  # noqa: E402

from app.auth.context import build_context, clear_user_cache  # noqa: E402
from app.db import app_engine, row  # noqa: E402
from app.main import app  # noqa: E402

PASSWORDS = {"owner": "Owner@123", "admin": "Admin@123", "staff": "Staff@123"}


@pytest.fixture(scope="session", autouse=True)
def database():
    seed.create_database(TEST_DB)
    seed.seed(get_settings().seed_today, quiet=True)


@pytest.fixture(scope="session")
def client(database) -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="session")
def superuser(database):
    """Sees everything. For checking what was really written."""
    conn = seed.connect()
    conn.autocommit = True
    yield conn
    conn.close()


@pytest.fixture(scope="session")
def store_ids(superuser) -> dict[str, int]:
    return {kind: sid for kind, sid in superuser.execute("SELECT store_type, id FROM stores")}


class Api:
    """A logged-in user with a selected store."""

    def __init__(self, client: TestClient, email: str, store: int | str = "all"):
        self.client = client
        password = PASSWORDS[email.split("@")[0].split(".")[0]]
        token = client.post("/api/auth/login", json={"email": email, "password": password}).json()
        self.headers = {"Authorization": f"Bearer {token['access_token']}", "X-Store-Id": str(store)}

    def get(self, path: str, **params):
        return self.client.get(f"/api{path}", headers=self.headers, params=params)

    def post(self, path: str, body: dict, **headers):
        return self.client.post(f"/api{path}", headers=self.headers | headers, json=body)

    def put(self, path: str, body: dict):
        return self.client.put(f"/api{path}", headers=self.headers, json=body)

    def delete(self, path: str):
        return self.client.delete(f"/api{path}", headers=self.headers)

    def bill(self, items: dict[int, int], mode: str = "cash", key: str | None = None, **extra):
        body = {
            "payment_mode": mode,
            "items": [{"product_id": p, "quantity": q} for p, q in items.items()],
            **extra,
        }
        return self.post("/sales/orders", body, **{"Idempotency-Key": key or uuid.uuid4().hex})


@pytest.fixture
def login(client):
    clear_user_cache()
    return lambda email, store="all": Api(client, email, store)


@pytest.fixture
def context():
    """Context of a user without HTTP, for calling internals directly."""
    clear_user_cache()

    def build(email: str, store: int | str = "all"):
        with app_engine().connect() as conn:
            user = row(conn, "SELECT * FROM auth_user_by_email(:email)", email=email)
        return build_context(user["id"], user["org_id"], user["role"], str(store))

    return build

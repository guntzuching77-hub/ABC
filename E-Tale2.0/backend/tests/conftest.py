import os
import tempfile

# Tes selalu memakai database terpisah (nama berakhiran _test) dan secret khusus tes.
BASE = os.getenv("DATABASE_URL", "postgresql+psycopg://etale:etale@localhost:5432/etale")
TEST_URL = os.getenv("TEST_DATABASE_URL") or BASE.rsplit("/", 1)[0] + "/etale_test"
assert TEST_URL.endswith("_test"), "Database tes harus berakhiran _test"
os.environ.update(DATABASE_URL=TEST_URL, APP_ENV="local", SECRET_KEY="k" * 48, COOKIE_SECURE="false",
                  SMTP_HOST="", SKIP_MFA="false", OUTBOX_FILE="/tmp/etale-test-outbox.log",
                  MEDIA_DIR=tempfile.mkdtemp(prefix="etale-test-media-"), S3_BUCKET="")

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text

from app.db import SessionLocal, engine
from app.main import app
from app.models import EducationLevel
from scripts.seed import seed

PASSWORD = "password-uji-123"


@pytest.fixture(scope="session", autouse=True)
def database():
    admin = create_engine(TEST_URL.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
    name = TEST_URL.rsplit("/", 1)[1]  # beberapa database sekaligus bila tes dijalankan paralel
    with admin.connect() as c:
        if not c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}):
            c.execute(text(f'CREATE DATABASE "{name}"'))
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini")), "head")


@pytest.fixture
def users(database):
    with engine.begin() as c:
        c.execute(text("TRUNCATE users, schools, foundations CASCADE"))
    with SessionLocal() as db:
        return seed(db, PASSWORD)


def level(code: str) -> str:
    with SessionLocal() as db:
        return str(db.scalar(select(EducationLevel.id).where(EducationLevel.code == code)))


class Client(TestClient):
    """Berperilaku seperti browser E-TALE: selalu mengirim token CSRF."""

    def act(self, path, json=None):
        token = self.get("/auth/csrf").json()["csrf_token"]
        return self.post(path, json=json, headers={"x-csrf-token": token})

    def login(self, identifier, password=PASSWORD):
        return self.act("/auth/login", {"identifier": identifier, "password": password})


@pytest.fixture
def client(users):
    with Client(app) as c:
        yield c


@pytest.fixture
def other(users):
    with Client(app) as c:
        yield c

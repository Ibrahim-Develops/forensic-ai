"""Shared test setup.

The tests use a real PostgreSQL database called "<your database>_test", which is emptied
at the start of every run. Case data of the real system is never touched. Only the image
model is replaced by a fast stand-in here; tests/test_gpu.py checks the real one.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app import bundled_postgres  # noqa: E402
from app.config import Settings  # noqa: E402

REAL = Settings()
if not REAL.jwt_secret:
    pytest.exit("Run setup.bat first: there is no .env file yet.", returncode=2)

# These values must be set before anything imports app.database
TEST_DB = f"{REAL.pg_database}_test"
TEST_DATA = Path(tempfile.mkdtemp(prefix="forensic-test-"))
if REAL.uses_bundled_postgres:
    bundled_postgres.start(REAL)
    bundled_postgres.create_database(REAL, TEST_DB)
    os.environ["PG_DATABASE"] = TEST_DB
else:
    if "TEST_DATABASE_URL" not in os.environ:
        pytest.exit("Set TEST_DATABASE_URL to an empty PostgreSQL database for the tests.", returncode=2)
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
ADMIN_PASSWORD = "First-admin-1"
os.environ.update(DATA_DIR=str(TEST_DATA), JWT_SECRET="test-secret-" * 4, BCRYPT_COST="10",
                  ADMIN_EMAIL="admin@example.com", ADMIN_PASSWORD=ADMIN_PASSWORD)

import itertools  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import backup  # noqa: E402

DESCRIPTION = ("man around 30, oval face, short curly black hair, thick eyebrows, broad nose, light beard")


def pytest_addoption(parser):
    parser.addoption("--gpu", action="store_true", help="also run the tests that draw with the real model")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--gpu"):
        skip = pytest.mark.skip(reason="draws with the real model, run with --gpu")
        for item in items:
            if "gpu" in item.keywords:
                item.add_marker(skip)


def pytest_configure(config):
    config.addinivalue_line("markers", "gpu: needs the real image model and several minutes")


@pytest.fixture(scope="session")
def api():
    """The running application on an empty database."""
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    backup.todays_backup_exists = lambda settings: True  # backups have their own test
    with TestClient(app) as client:
        yield client
    engine.dispose()
    shutil.rmtree(TEST_DATA, ignore_errors=True)


class Account:
    """A signed-in user with short helpers for the requests the tests repeat."""

    def __init__(self, api: TestClient, email: str, password: str, name: str = ""):
        self.api, self.email, self.password, self.name = api, email, password, name
        self.sign_in()

    def sign_in(self):
        answer = self.api.post("/api/auth/login", json={"email": self.email, "password": self.password})
        assert answer.status_code == 200, answer.text
        self.token = answer.json()["access_token"]
        self.user = answer.json()["user"]
        return answer.json()

    def call(self, method: str, path: str, expect: int | None = None, **kw):
        answer = self.api.request(method, f"/api{path}", headers={"Authorization": f"Bearer {self.token}"}, **kw)
        if expect is not None:
            assert answer.status_code == expect, f"{method} {path}: {answer.status_code} {answer.text}"
        return answer

    def get(self, path, expect=200, **kw):
        return self.call("GET", path, expect, **kw)

    def post(self, path, json=None, expect=200):
        return self.call("POST", path, expect, json=json if json is not None else {})

    def new_case(self, **kw) -> dict:
        body = {"case_no": f"T-{next(_numbers):04d}", "title": "Test case", "case_date": "2026-11-20", **kw}
        return self.post("/cases", body, expect=201).json()

    def describe(self, case_id: int, words: str = DESCRIPTION) -> dict:
        return self.post(f"/cases/{case_id}/descriptions", {"source": "free_text", "text": words}, 201).json()


_numbers = itertools.count(1)


def change_first_password(account_email: str, temporary: str, api: TestClient, name: str) -> Account:
    account = Account(api, account_email, temporary, name)
    new = f"Own-password-{next(_numbers)}"
    answer = account.call("POST", "/auth/change-password", 200,
                          json={"current_password": temporary, "new_password": new})
    account.token, account.password = answer.json()["access_token"], new
    return account


@pytest.fixture(scope="session")
def admin(api) -> Account:
    return change_first_password("admin@example.com", ADMIN_PASSWORD, api, "System Administrator")


@pytest.fixture(scope="session")
def new_investigator(api, admin):
    def make(name: str = "Test Investigator") -> Account:
        email = f"investigator{next(_numbers)}@example.com"
        made = admin.post("/admin/users", {"name": name, "email": email}, 201).json()
        return change_first_password(email, made["temporary_password"], api, name)
    return make


@pytest.fixture(scope="session")
def investigator(new_investigator) -> Account:
    return new_investigator("Ayesha Khan")


@pytest.fixture(scope="session")
def other_investigator(new_investigator) -> Account:
    return new_investigator("Bilal Ahmed")


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


# --------------------------------------------------------------------------
# A stand-in for the image model
# --------------------------------------------------------------------------
class FakeEngine:
    """Draws a pattern that depends only on the request, like the real model with a fixed seed."""

    device_name = "Stand-in for tests"
    is_loaded = True

    def __init__(self):
        self.drawn = []
        self.fail_on = None  # number of the drawing that must fail

    def has(self, model, guide):
        return True

    def load(self, model, guide):
        pass

    def unload(self):
        pass

    def draw(self, d, on_step):
        import hashlib
        import random

        from PIL import Image
        self.drawn.append(d)
        if self.fail_on == len(self.drawn):
            raise RuntimeError("simulated crash of the graphics driver")
        for step in range(3):
            on_step(step, 3)
        key = hashlib.sha256(f"{d.prompt}|{d.negative}|{d.seed}|{d.size}|{d.steps}".encode()).digest()
        image = Image.new("L", (16, 16))
        image.putdata([random.Random(key).randrange(256)] * 8 + [b % 256 for b in key * 8][:248])
        return image.resize((d.size, d.size))


@pytest.fixture
def fake_engine():
    return FakeEngine()


@pytest.fixture
def run_worker(api, fake_engine):
    """Take jobs from the queue until it is empty, exactly as the GPU worker does."""
    from app.services import queue
    from app.worker.run import Worker

    def run(limit: int = 50) -> FakeEngine:
        worker = Worker(fake_engine)
        for _ in range(limit):
            with SessionLocal() as session:
                job = queue.claim_next(session)
                if job is None:
                    break
                worker.process(session, job)
        return fake_engine
    return run


@pytest.fixture
def generated(investigator, run_worker):
    """A new case with four finished sketch versions."""
    case = investigator.new_case()
    attributes = investigator.describe(case["case_id"])
    job = investigator.post(f"/cases/{case['case_id']}/generate",
                            {"attribute_id": attributes["attribute_id"]}, 202).json()
    run_worker()
    sketches = investigator.get(f"/cases/{case['case_id']}/sketches").json()
    assert len(sketches) == 4
    return {"case": case, "case_id": case["case_id"], "attributes": attributes, "job": job, "sketches": sketches}

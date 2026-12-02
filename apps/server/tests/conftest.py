"""Test fixtures: a fresh Postgres+PostGIS database per test session, migrated with Alembic.

Set TT_TEST_ADMIN_URL to a database the tests may use to create/drop the test database
(default: local server on port 55432, user tt).
"""
import os
import uuid
from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

ADMIN_URL = os.environ.get("TT_TEST_ADMIN_URL", "postgresql+psycopg://tt@127.0.0.1:55432/postgres")
TEST_DB = f"tt_test_{uuid.uuid4().hex[:8]}"
TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + f"/{TEST_DB}"
os.environ["TT_DATABASE_URL"] = TEST_URL
os.environ.pop("TT_SITE_ID", None)

from tt_server.auth.security import hash_secret, new_token  # noqa: E402
from tt_server.config import get_settings  # noqa: E402
from tt_server.db import reset_engine  # noqa: E402
from tt_server.models.platform import DeviceEnrolment, OperatorAccount, RoleAssignment, Site, User  # noqa: E402

HERE = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session")
def database():
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    get_settings.cache_clear()
    reset_engine()
    cfg = Config(os.path.join(HERE, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(HERE, "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.upgrade(cfg, "head")
    yield cfg
    reset_engine()
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE "{TEST_DB}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def db(database):
    eng = create_engine(TEST_URL)
    with Session(eng, expire_on_commit=False) as s:
        yield s
    eng.dispose()


@pytest.fixture
def client(database):
    from tt_server.api.app import create_app

    return TestClient(create_app())


class Factory:
    """Builds sites, users, roles and devices for tests."""

    def __init__(self, db: Session):
        self.db = db

    def site(self, name="Test site") -> Site:
        s = Site(name=name, utm_epsg=32643)
        self.db.add(s)
        self.db.commit()
        return s

    def account(self, name="Trek Co") -> OperatorAccount:
        a = OperatorAccount(name=name)
        self.db.add(a)
        self.db.commit()
        return a

    def user(self, username=None, kind="staff", password="correct horse", pin=None) -> tuple[User, str]:
        secret = pyotp.random_base32()
        u = User(username=username or f"u{uuid.uuid4().hex[:8]}", kind=kind, display_name="Test user",
                 password_hash=hash_secret(password), totp_secret=secret,
                 pin_hash=hash_secret(pin) if pin else None)
        self.db.add(u)
        self.db.commit()
        return u, secret

    def grant(self, user: User, role: str, scope: str, site: Site | None = None, account=None, until=None):
        ra = RoleAssignment(user_id=user.id, role=role, scope_type=scope, scope_id=site.id if site else None,
                            operator_account_id=account.id if account else None, valid_until=until)
        self.db.add(ra)
        self.db.commit()
        return ra

    def device(self, site: Site, kind="checkpoint") -> tuple[DeviceEnrolment, str]:
        token, h = new_token()
        d = DeviceEnrolment(site_id=site.id, kind=kind, label="Test phone", token_hash=h)
        self.db.add(d)
        self.db.commit()
        return d, token


@pytest.fixture
def make(db) -> Factory:
    return Factory(db)


def totp_now(secret: str) -> str:
    return pyotp.TOTP(secret).now()


def past(minutes: int) -> datetime:
    return datetime.now(UTC) - timedelta(minutes=minutes)

"""Test fixtures: a fresh Postgres+PostGIS database per test session, migrated with Alembic.

Set TT_TEST_ADMIN_URL to a database the tests may use to create/drop the test database
(default: local server on port 55432, user tt).
"""
import os
import tempfile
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
# Most tests skip the trek-start clock check (T-EDGE-8); test_operations turns it on.
os.environ["TT_REQUIRE_CLOCK_CHECK"] = "false"
# The whole suite runs from one client address; failed-login tests would otherwise trip the per-address limit.
os.environ.setdefault("TT_LOGIN_IP_MAX_FAILURES", "100000")
os.environ.setdefault("TT_DATA_DIR", tempfile.mkdtemp(prefix="tt-test-"))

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


_TOTP_USES: dict[str, int] = {}


def totp_now(secret: str) -> str:
    """A valid code the server hasn't seen yet. A code works once (VAPT F4), so each call for the same secret takes
    the next of the three steps the server accepts (now, next, previous)."""
    import time

    t = pyotp.TOTP(secret)
    n = _TOTP_USES.get(secret, 0)
    _TOTP_USES[secret] = n + 1
    return t.generate_otp(int(time.time() // t.interval) + (0, 1, -1)[n % 3])


def past(minutes: int) -> datetime:
    return datetime.now(UTC) - timedelta(minutes=minutes)


def login_as(client, make, role: str, site=None, scope="site", account=None):
    """Create a user with one role and log the test client in as them."""
    from fastapi.testclient import TestClient  # noqa: F401

    u, secret = make.user()
    make.grant(u, role, scope, site, account=account)
    r = client.post("/app/v1/session/login", json={"username": u.username, "password": "correct horse",
                                                   "totp": totp_now(secret)})
    assert r.status_code == 200, r.text
    return u


# A sample trail: about 3.2 km running east (generic test coordinates).
ROUTE = {"type": "LineString", "coordinates": [[75.700, 13.200], [75.715, 13.2005], [75.730, 13.200]]}


def square(lon, lat, d=0.0004):
    return {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                                                [lon - d, lat + d], [lon - d, lat - d]]]}


def point(lon, lat):
    return {"type": "Point", "coordinates": [lon, lat]}


def build_published_site(client, site_id, *, zone_length=1000):
    """Draft → route → auto zones → entry/exit/checkpoints/areas → publish. Returns the published config."""
    import uuid as _u

    base = f"/app/v1/sites/{site_id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    rid = str(_u.uuid4())
    assert client.put(f"{base}/drafts/{draft}/routes/{rid}", json={"name": "Route A", "geometry": ROUTE,
                                                                  "corridor_width_m": 30}).status_code == 200
    split = client.post(f"{base}/drafts/{draft}/zones/auto-split", json={"route_id": rid, "zone_length_m": zone_length})
    assert split.status_code == 201, split.text
    ids = {}
    for kind, lon in (("entry", 75.700), ("exit", 75.730)):
        ids[kind] = str(_u.uuid4())
        client.put(f"{base}/drafts/{draft}/routes/{rid}/points/{ids[kind]}",
                   json={"kind": kind, "label": kind.title(), "geometry": point(lon, 13.200)})
    for seq, (lon, off) in enumerate(((75.710, 40), (75.720, 80)), start=1):
        ids[f"cp{seq}"] = str(_u.uuid4())
        client.put(f"{base}/drafts/{draft}/routes/{rid}/checkpoints/{ids[f'cp{seq}']}",
                   json={"seq": seq, "label": f"Checkpoint {seq}", "geometry": point(lon, 13.2003),
                         "expected_offset_min": off, "tolerance_min": 15})
    ids["restricted"] = str(_u.uuid4())
    client.put(f"{base}/drafts/{draft}/areas/{ids['restricted']}",
               json={"kind": "restricted", "label": "Cliff edge", "geometry": square(75.716, 13.203)})
    ids["viewpoint"] = str(_u.uuid4())
    client.put(f"{base}/drafts/{draft}/areas/{ids['viewpoint']}",
               json={"kind": "allowed", "label": "Viewpoint", "geometry": square(75.724, 13.2015), "max_dwell_min": 20})
    pub = client.post(f"{base}/drafts/{draft}/publish")
    assert pub.status_code == 200, pub.text
    cfg = client.get(base).json()
    cfg["_ids"] = ids
    return cfg

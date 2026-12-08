"""reset-data --keep-logins: the demo logins still work, everything that happened on the station is gone.

Runs in its own database (emptying tables in the shared test database would break the other tests)."""
import os
import subprocess
import sys
import uuid

from sqlalchemy import create_engine, text

from tt_server import reset
from tt_server.models.base import Base

ADMIN_URL = os.environ.get("TT_TEST_ADMIN_URL", "postgresql+psycopg://tt@127.0.0.1:55432/postgres")
HERE = os.path.dirname(os.path.dirname(__file__))

CHECK = """
import json, sys
from fastapi.testclient import TestClient
from sqlalchemy import select
from tt_server.api.app import app
from tt_server.db import get_session
from tt_server.models.platform import Site
c = TestClient(app)
r = c.post("/app/v1/session/login", json={"username": "demo-operator", "password": "demo-password-1"})
site = next(get_session()).scalars(select(Site.id)).first()
p = c.get(f"/app/v1/sites/{site}/patrols")
t = c.get(f"/app/v1/sites/{site}/overview")
print(json.dumps({"login": r.status_code, "patrols": p.json() if p.status_code == 200 else p.status_code,
                  "zones": t.status_code}))
"""


def test_every_table_is_either_kept_or_cleared():
    tables = set(Base.metadata.tables)
    assert reset.KEEP <= tables, reset.KEEP - tables  # no typo in the keep list
    # No kept table may point at a cleared one, or clearing would leave the setup half-linked.
    for name in reset.KEEP:
        for fk in Base.metadata.tables[name].foreign_keys:
            assert fk.column.table.fullname in reset.KEEP, f"{name} points at {fk.column.table.fullname}"


def test_demo_logins_survive_and_the_rest_is_cleared(tmp_path):
    name = f"tt_reset_{uuid.uuid4().hex[:8]}"
    url = ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    env = {**os.environ, "TT_DATABASE_URL": url, "TT_DATA_DIR": str(tmp_path), "TT_REQUIRE_CLOCK_CHECK": "false"}
    env.pop("TT_WEB_DIST", None)
    run = lambda *args: subprocess.run([sys.executable, *args], env=env, cwd=HERE, check=True,  # noqa: E731
                                       capture_output=True, text=True).stdout
    try:
        run("-m", "alembic", "upgrade", "head")
        run("-m", "tt_server.demo")
        (tmp_path / "evidence").mkdir(exist_ok=True)
        (tmp_path / "evidence" / "a.png").write_bytes(b"x")
        (tmp_path / "recordings" / "live" / "s").mkdir(parents=True)
        (tmp_path / "recordings" / "live" / "s" / "p.mp4").write_bytes(b"x")
        (tmp_path / "models").mkdir()
        (tmp_path / "models" / "m.onnx").write_bytes(b"x")
        db = create_engine(url)
        with db.connect() as c:
            before = {t: c.execute(text(f"select count(*) from {t}")).scalar_one()
                      for t in ("booking.trek", "safety.alert", "identity.trekker", "platform.user", "site_config.zone")}
        assert before["booking.trek"] and before["safety.alert"] and before["identity.trekker"]

        out = run("-m", "tt_server.cli", "clear-activity", "--yes")
        assert "Logins and site setup kept" in out

        with db.connect() as c:
            for t in reset.activity_tables():
                assert c.execute(text(f"select count(*) from {t}")).scalar_one() == 0, t
            assert c.execute(text("select count(*) from platform.user")).scalar_one() == before["platform.user"]
            assert c.execute(text("select count(*) from site_config.zone")).scalar_one() == before["site_config.zone"]
        db.dispose()
        assert not (tmp_path / "evidence").exists() and not (tmp_path / "recordings").exists()
        assert (tmp_path / "models" / "m.onnx").exists()

        import json
        got = json.loads(run("-c", CHECK).strip().splitlines()[-1])
        assert got["login"] == 200 and got["patrols"] == [] and got["zones"] == 200
    finally:
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()

"""Field ↔ cloud sync (R1 step 9, T-SYNC). Two real databases: this test session's (the field station) and a second
one standing in for the cloud, talking over the real /sync/v1 API."""
import hashlib
import json
import pathlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from tt_server.audit import verify_chain
from tt_server.auth.security import new_token
from tt_server.config import get_settings
from tt_server.db import get_session
from tt_server.models.operations import Blob, Evidence, Incident, Outbox, ParkedRecord
from tt_server.models.people import PositionFix, Registration, ScanEvent
from tt_server.models.platform import DeviceEnrolment
from tt_server.sync import agent, core

from .conftest import ADMIN_URL
from .test_incidents import _critical_alert
from .test_rules import add_fix

CLOUD_DB = f"tt_cloud_{uuid.uuid4().hex[:8]}"
CLOUD_URL = ADMIN_URL.rsplit("/", 1)[0] + f"/{CLOUD_DB}"


@pytest.fixture(scope="module")
def cloud_engine(database):
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{CLOUD_DB}"'))
    old = database.get_main_option("sqlalchemy.url")
    database.set_main_option("sqlalchemy.url", CLOUD_URL)
    try:
        command.upgrade(database, "head")
    finally:
        database.set_main_option("sqlalchemy.url", old)
    eng = create_engine(CLOUD_URL)
    yield eng
    eng.dispose()
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE "{CLOUD_DB}" WITH (FORCE)'))
    admin.dispose()


class as_node:
    """Writes made inside are stamped with this node's name (each side of a real deployment has its own)."""

    def __init__(self, name):
        self.name = name

    def __enter__(self):
        self.old = get_settings().node_id
        get_settings().node_id = self.name

    def __exit__(self, *a):
        get_settings().node_id = self.old


class CloudLink:
    """The agent's transport, pointed at a cloud app on the second database. `up=False` is the link being down."""

    def __init__(self, engine):
        from tt_server.api.app import create_app

        app = create_app()

        def cloud_session():
            with Session(engine, expire_on_commit=False) as s:
                yield s

        app.dependency_overrides[get_session] = cloud_session
        self.client, self.token, self.up = TestClient(app), None, True

    def request(self, method, path, *, body=None, data=None, headers=None):
        if not self.up:
            raise OSError("Network is unreachable")
        h = {"Authorization": f"Bearer {self.token}", **(headers or {})}
        with as_node("cloud"):
            r = self.client.request(method, path, json=body, content=data, headers=h)
        return r.status_code, dict(r.headers), (r.json() if r.content and method != "HEAD" else {})


def _enrol(cloud: Session, field: Session, site) -> str:
    """The site exists in the cloud first (it was set up there) and the field station is enrolled for it."""
    site_rec = core.envelope(field.scalars(select(Outbox).where(Outbox.entity == "platform.site",
                                                                Outbox.record_id == site.id)).first())
    core.apply(cloud, "provisioning", [site_rec])
    token, h = new_token()
    cloud.add(DeviceEnrolment(site_id=site.id, kind="field_station", label="Field station", token_hash=h))
    cloud.commit()
    return token


def _count(s: Session, model, site_id):
    return s.scalar(select(func.count()).select_from(model).where(model.site_id == site_id))


def test_outbox_captures_every_write_in_the_same_transaction(make, db):
    site = make.site("Capture site")
    rows = db.scalars(select(Outbox).where(Outbox.record_id == site.id)).all()
    assert [(r.entity, r.op, r.site_id) for r in rows] == [("platform.site", "upsert", site.id)]
    assert rows[0].payload["name"] == "Capture site" and rows[0].hlc.endswith("/local")
    # A rolled-back change leaves no outbox row.
    site.name = "Renamed"
    db.flush()
    db.rollback()
    assert len(db.scalars(select(Outbox).where(Outbox.record_id == site.id)).all()) == 1


def test_field_offline_for_a_day_loses_nothing_and_conflicts_follow_the_rules(client, make, db, cloud_engine, tmp_path):
    start_seq = db.scalar(select(func.max(Outbox.seq))) or 0
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    escalated = client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate").json()
    cloud = Session(cloud_engine, expire_on_commit=False)
    link = CloudLink(cloud_engine)
    link.token = _enrol(cloud, db, site)
    st = core.node_state(db, "cloud", site.id)
    st.pushed_seq = start_seq  # earlier tests' rows in this shared database belong to other sites
    db.commit()

    first = agent.sync_once(db, link)
    assert "error" not in first and first["pushed"] > 20 and first["rejected"] == 0, first
    assert _count(cloud, ScanEvent, site.id) == _count(db, ScanEvent, site.id) > 0

    # The link goes down for 24 hours while the trek carries on: 24 hourly GPS fixes and an evidence frame.
    link.up = False
    for h in range(24):
        add_fix(db, site, gid, 100 + h * 60, 75.705 + h * 0.0001, 13.2001)
    data = b"frame-bytes-" * 1000
    sha = hashlib.sha256(data).hexdigest()
    path = pathlib.Path(tmp_path) / f"{sha}.png"
    path.write_bytes(data)
    db.add(Evidence(site_id=site.id, kind="frame", object_uri=f"file://{path}", sha256=sha,
                    captured_at=datetime.now(UTC)))
    db.commit()
    down = agent.sync_once(db, link)
    assert "unreachable" in down["error"]
    status = core.status(db)
    assert status["queued"] >= 25 and status["files_waiting"] >= 1 and status["last_error"]

    # Meanwhile in the cloud: the booking company cancels the booking, and someone edits the incident at the same
    # version the field station is also changing.
    reg_id = cloud.scalar(select(Registration.id).where(Registration.site_id == site.id))
    with as_node("cloud"):
        reg = cloud.get(Registration, reg_id)
        reg.status, reg.cancellation = "cancelled", "operator"
        inc = cloud.get(Incident, uuid.UUID(escalated["id"]))
        inc.status, inc.version = "closed", inc.version + 1
        cloud.commit()
    field_inc = db.get(Incident, uuid.UUID(escalated["id"]))
    field_inc.status, field_inc.version = "resolved", field_inc.version + 1
    db.commit()

    link.up = True
    back = agent.sync_once(db, link)
    assert "error" not in back and back["files"] == 1 and back["rejected"] == 0, back
    for model in (ScanEvent, PositionFix, Registration):
        assert _count(cloud, model, site.id) == _count(db, model, site.id), model.__name__
    fixes = lambda s: sorted(str(x) for x in s.scalars(select(PositionFix.id).where(PositionFix.site_id == site.id)))  # noqa: E731
    assert fixes(cloud) == fixes(db)
    # Geometry came across exactly.
    q = text("SELECT ST_AsText(geom) FROM tracking.position_fix WHERE site_id = :s ORDER BY fixed_at")
    assert [r[0] for r in cloud.execute(q, {"s": site.id})] == [r[0] for r in db.execute(q, {"s": site.id})]

    # Registration status only moves forward: the cloud cancellation does not undo the field check-in…
    db.expire_all()
    assert db.get(Registration, reg_id).status in {"checked_in", "on_trail"}
    item = db.scalars(select(ParkedRecord).where(ParkedRecord.record_id == reg_id)).first()
    assert item.code == "reconciliation" and "Cancelled elsewhere" in item.detail
    # …and two different changes at the same incident version are flagged for review on both sides.
    cloud.expire_all()
    assert db.get(Incident, field_inc.id).needs_review and cloud.get(Incident, field_inc.id).needs_review

    # The evidence file reached the cloud by hash and is marked uploaded on the field station.
    blob = cloud.get(Blob, sha)
    assert blob.complete_at and pathlib.Path(blob.path).read_bytes() == data
    assert db.scalar(select(Evidence.uploaded_at).where(Evidence.sha256 == sha))
    # Each node's audit chain is intact after merging.
    assert verify_chain(db)
    with as_node("cloud"):
        assert verify_chain(cloud)
    # Marking the file uploaded is itself a change; the next round sends it and the queue is empty.
    assert "error" not in agent.sync_once(db, link)
    assert core.status(db)["queued"] == 0 and core.status(db)["state"] in {"online", "not_set_up"}
    cloud.close()


def test_push_is_idempotent_and_scoped_to_the_nodes_site(make, db, cloud_engine):
    site, other = make.site("Scope A"), make.site("Scope B")
    cloud = Session(cloud_engine, expire_on_commit=False)
    link = CloudLink(cloud_engine)
    link.token = _enrol(cloud, db, site)
    recs = [core.envelope(o) for o in db.scalars(select(Outbox).where(Outbox.record_id.in_([site.id, other.id])))]
    for _ in range(2):
        code, _, body = link.request("POST", "/sync/v1/push", body={"records": recs})
        assert code == 200
        assert [r["code"] for r in body["rejected"]] == ["site_scope"]
    tampered = {**recs[0], "payload": {**recs[0]["payload"], "name": "changed"}}
    code, _, body = link.request("POST", "/sync/v1/push", body={"records": [tampered]})
    assert body["rejected"][0]["code"] == "checksum"
    old = {**recs[0], "schema_version": -5}
    assert link.request("POST", "/sync/v1/push", body={"records": [old]})[2]["rejected"][0]["code"] == "update_required"
    assert link.request("POST", "/sync/v1/hello", body={"schema_version": -5})[0] == 426
    link.token = "wrong"
    assert link.request("POST", "/sync/v1/hello", body={})[0] == 401
    cloud.close()


def test_blob_upload_resumes_and_checks_the_hash(make, db, cloud_engine):
    site = make.site("Blob site")
    cloud = Session(cloud_engine, expire_on_commit=False)
    link = CloudLink(cloud_engine)
    link.token = _enrol(cloud, db, site)
    data = bytes(range(256)) * 40
    sha = hashlib.sha256(data).hexdigest()
    u = f"/sync/v1/blobs/{sha}?size={len(data)}"
    assert link.request("HEAD", u)[0] == 404
    patch = lambda off, chunk: link.request("PATCH", u, data=chunk, headers={"Upload-Offset": str(off)})  # noqa: E731
    assert patch(0, data[:4000])[2] == {"offset": 4000, "complete": False}
    assert patch(0, data[:10])[0] == 409  # wrong offset: told where to resume
    assert link.request("HEAD", u)[1]["upload-offset"] == "4000"
    assert patch(4000, data[4000:])[2]["complete"] is True
    bad = hashlib.sha256(b"x").hexdigest()
    r = link.request("PATCH", f"/sync/v1/blobs/{bad}?size=3", data=b"abc", headers={"Upload-Offset": "0"})
    assert r[0] == 422 and r[2]["code"] == "checksum"
    cloud.close()


def test_sync_status_endpoint(client, make, db):
    from .conftest import login_as

    site = make.site("Status site")
    login_as(client, make, "operator", site)
    s = client.get(f"/app/v1/sites/{site.id}/sync").json()
    assert s["role"] == "field" and s["state"] == "not_set_up" and "queued" in s
    json.dumps(s, default=str)


def test_hlc_orders_after_received_timestamps():
    from tt_server.sync import hlc

    future = (datetime.now(UTC) + timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%S.") + "000Z/0003/cloud"
    hlc.receive(future)
    assert hlc.now("field") > future[:-6]

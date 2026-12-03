"""R3 exit test: a 3-day trek runs end to end with two camp kits offline and merges cleanly at the base.

Three real databases: this test session's (the base station) and one per camp kit. The camp kits are set up from
the base before the trek (T-MD-6), then run with no link at all for three days: guides log in with their PIN and
take roll calls there, each kit runs the rules for the groups at its camp, and the base doesn't raise false alarms
for groups it can't see. When the links come back, everything merges by id.
"""
import uuid
from contextlib import contextmanager

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from tt_server.audit import verify_chain
from tt_server.auth.security import new_token
from tt_server.config import get_settings
from tt_server.db import get_session
from tt_server.models.operations import Alert, ControlPoint, ParkedRecord
from tt_server.models.people import ScanEvent, Trekker, TrekStage
from tt_server.models.platform import DeviceEnrolment, User
from tt_server.rules.engine import evaluate
from tt_server.sync import agent

from .conftest import ADMIN_URL, login_as
from .test_r3 import _camp_points, t, three_day_trek

NAMES = {name: f"tt_{name}_{uuid.uuid4().hex[:8]}" for name in ("camp1", "camp2")}


@pytest.fixture(scope="module")
def camp_engines(database):
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    engines = {}
    old = database.get_main_option("sqlalchemy.url")
    try:
        for key, name in NAMES.items():
            with admin.connect() as c:
                c.execute(text(f'CREATE DATABASE "{name}"'))
            url = ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
            database.set_main_option("sqlalchemy.url", url)
            command.upgrade(database, "head")
            engines[key] = create_engine(url)
    finally:
        database.set_main_option("sqlalchemy.url", old)
    yield engines
    for key, eng in engines.items():
        eng.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE "{NAMES[key]}" WITH (FORCE)'))
    admin.dispose()


@contextmanager
def as_node(name: str, cp: str = "", role: str | None = None):
    s = get_settings()
    old = (s.node_id, s.control_point_id, s.role)
    s.node_id, s.control_point_id, s.role = name, cp, role or s.role
    try:
        yield
    finally:
        s.node_id, s.control_point_id, s.role = old


class BaseLink:
    """A camp kit's sync transport to the base station (this test's database)."""

    def __init__(self, base_client_app, token):
        self.client, self.token, self.up = TestClient(base_client_app), token, True

    def request(self, method, path, *, body=None, data=None, headers=None):
        if not self.up:
            raise OSError("No route to the base")
        with as_node("local", "", "field"):
            r = self.client.request(method, path, json=body, content=data,
                                    headers={"Authorization": f"Bearer {self.token}", **(headers or {})})
        return r.status_code, dict(r.headers), (r.json() if r.content and method != "HEAD" else {})


def camp_app(engine):
    from tt_server.api.app import create_app

    app = create_app()

    def s():
        with Session(engine, expire_on_commit=False) as x:
            yield x

    app.dependency_overrides[get_session] = s
    return TestClient(app)


def test_three_day_trek_with_offline_camp_kits_merges_cleanly(client, make, db, camp_engines):
    from tt_server.api.app import create_app

    # ---- Before the trek, at the base: trek, itinerary, a group of 3 + guide checked in, two camp kits enrolled.
    site, cfg, trek, gid, trekkers, creds = three_day_trek(client, make, db)
    ids = _camp_points(client, make, site, cfg)
    guide, _ = make.user(username=f"guide-{uuid.uuid4().hex[:6]}", pin="246813")
    make.grant(guide, "guide", "site", site)
    login_as(client, make, "site_lead", site)
    tokens = {c: client.post(f"/app/v1/sites/{site.id}/control-points/{ids[name]}/enrol").json()
              for c, name in (("camp1", "Camp 1"), ("camp2", "Camp 2"))}
    node = {c: tokens[c]["settings"]["TT_NODE_ID"] for c in tokens}
    cp = {"camp1": ids["Camp 1"], "camp2": ids["Camp 2"]}
    base_app = create_app()
    links = {c: BaseLink(base_app, tokens[c]["sync_token"]) for c in tokens}
    camps = {c: Session(camp_engines[c], expire_on_commit=False) for c in camp_engines}
    apps = {c: camp_app(camp_engines[c]) for c in camp_engines}

    # Each kit takes the full trek dataset from the base, then is set up with a phone of its own.
    for c in camps:
        with as_node(node[c], cp[c], "camp"):
            res = agent.sync_once(camps[c], links[c])
            assert "error" not in res, res
            parked = camps[c].scalars(select(ParkedRecord)).all()
            assert not parked, [(p.entity, p.code, p.detail) for p in parked[:5]] + [res, len(parked)]
            assert camps[c].scalar(select(func.count()).select_from(Trekker).where(Trekker.site_id == site.id)) == 4
            assert camps[c].scalar(select(func.count()).select_from(TrekStage)) == 3
            assert camps[c].scalar(select(User.id).where(User.username == guide.username))
            token, h = new_token()
            camps[c].add(DeviceEnrolment(site_id=site.id, kind="checkpoint", label="Camp phone", token_hash=h))
            camps[c].commit()
            r = apps[c].post("/app/v1/session/pin", json={"device_token": token, "username": guide.username,
                                                          "pin": "246813"})
            assert r.status_code == 200, r.text  # the guide logs in at a camp that has never been online
        links[c].up = False

    def scans(c, camp, kind, when, who=None):
        body = {"scans": [{"id": str(uuid.uuid4()), "credential_token": x["token"], "kind": kind,
                           "point_id": cfg["pt"][camp], "scanned_at": when.isoformat()}
                          for x in (creds if who is None else who)]}
        with as_node(node[c], cp[c], "camp"):
            r = apps[c].post(f"/app/v1/sites/{site.id}/checkpoint/batch", json=body)
        assert r.status_code == 200 and r.json()["rejected"] == [], r.text

    def a6(s):
        return sorted(a.title for a in s.scalars(select(Alert).where(Alert.site_id == site.id, Alert.rule == "A6"))
                      .all())

    # ---- Day 1: the group reaches Camp 1. Camp 1's kit owns it; the base, which hears nothing, stays quiet.
    scans("camp1", "Camp 1", "camp_in", t(1, 9))
    with as_node(node["camp1"], cp["camp1"], "camp"):
        evaluate(camps["camp1"], site.id, t(1, 11))
    assert a6(camps["camp1"]) == []
    evaluate(db, site.id, t(1, 11))
    assert a6(db) == []  # no false "late at Camp 1" from the base

    # ---- Day 2: leaves Camp 1; at Camp 2 one person is missing from the roll call for 40 minutes.
    scans("camp1", "Camp 1", "camp_out", t(2, 2, 30))
    scans("camp2", "Camp 2", "camp_in", t(2, 9), who=creds[:3])
    with as_node(node["camp2"], cp["camp2"], "camp"):
        evaluate(camps["camp2"], site.id, t(2, 10, 20))
    assert a6(camps["camp2"]) == ["1 of 4 in G-1 missed the roll call at Camp 2"]
    scans("camp2", "Camp 2", "camp_in", t(2, 10, 40), who=creds[3:])

    # ---- Day 3: leaves Camp 2 and checks out at the exit, by the base's own Checkpoint phone.
    scans("camp2", "Camp 2", "camp_out", t(3, 2, 30))
    login_as(client, make, "guide", site)
    out = client.post(f"/app/v1/sites/{site.id}/checkin/checkout/batch", json={"scans": [
        {"id": str(uuid.uuid4()), "credential_token": x["token"], "point_id": cfg["pt"]["Exit"],
         "scanned_at": t(3, 9).isoformat()} for x in creds]})
    assert out.status_code == 200 and out.json()["rejected"] == [], out.text

    # ---- The links come back. Camp 1, then Camp 2, then Camp 1 again (to receive Camp 2's records via the base).
    for c in ("camp1", "camp2", "camp1"):
        links[c].up = True
        with as_node(node[c], cp[c], "camp"):
            res = agent.sync_once(camps[c], links[c])
        parked = db.scalars(select(ParkedRecord).where(ParkedRecord.resolved_at.is_(None))).all()
        assert "error" not in res and res["rejected"] == 0, (res, [(p.entity, p.code, p.detail) for p in parked])

    gscans = select(func.count()).select_from(ScanEvent).join(Trekker, Trekker.id == ScanEvent.trekker_id) \
        .where(Trekker.site_id == site.id)
    # Every scan from three places is at the base once: 4 check-ins, 4×2 at each camp, 4 check-outs.
    db.expire_all()
    assert db.scalar(gscans) == 24
    assert camps["camp1"].scalar(gscans) == 24  # Camp 2's roll calls reached Camp 1 through the base
    # Days-old camp changes did not undo the check-out at the exit.
    assert {m.status for m in db.scalars(select(Trekker).where(Trekker.site_id == site.id)).all()} == {"checked_out"}
    camps["camp1"].expire_all()
    assert {m.status for m in camps["camp1"].scalars(select(Trekker).where(Trekker.site_id == site.id)).all()} \
        == {"checked_out"}
    # Camp 2's alert is at the base; nothing was set aside; the camps count as heard from.
    assert "1 of 4 in G-1 missed the roll call at Camp 2" in a6(db)
    assert db.scalar(select(func.count()).select_from(ParkedRecord).where(ParkedRecord.resolved_at.is_(None),
                                                                          ParkedRecord.code != "reconciliation")) == 0
    for c in camps:
        assert camps[c].scalar(select(func.count()).select_from(ParkedRecord).where(
            ParkedRecord.resolved_at.is_(None), ParkedRecord.code != "reconciliation")) == 0
    heard = {x.label: x.last_heard_via for x in db.scalars(select(ControlPoint).where(
        ControlPoint.site_id == site.id)).all()}
    assert heard["Camp 1"] == "sync" and heard["Camp 2"] == "sync"
    # Every node's audit chain verifies after the merge, on every node.
    assert verify_chain(db)
    for c in camps:
        with as_node(node[c], cp[c], "camp"):
            assert verify_chain(camps[c])
    # And the trek can close: everyone is accounted for.
    login_as(client, make, "operator", site)
    done = client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/close")
    assert done.status_code == 200, done.text
    for s in camps.values():
        s.close()

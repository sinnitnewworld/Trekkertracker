"""QA security review (Dec 2026): cross-site ids, login and step-up throttling, booking API rate limit."""
import uuid

from tt_server.config import get_settings
from tt_server.models.operations import LinkMessage

from .conftest import build_published_site, login_as, point, totp_now
from .test_booking_checkin import partner_key
from .test_r4 import PNG


def test_ids_from_another_site_cannot_be_taken_over(client, make, db):
    a, b = make.site("Site A"), make.site("Site B")
    login_as(client, make, "site_lead", a)
    cfg_a = build_published_site(client, a.id)
    route_a = cfg_a["routes"][0]
    point_a, cp_a = route_a["points"][0]["id"], route_a["checkpoints"][0]["id"]

    login_as(client, make, "site_lead", b)
    build_published_site(client, b.id)
    base = f"/app/v1/sites/{b.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    draft_route = client.get(f"{base}/drafts/{draft}").json()["routes"][0]["id"]
    # Site B's lead reuses site A's point and checkpoint ids: refused, and site A's config is unchanged.
    r = client.put(f"{base}/drafts/{draft}/routes/{draft_route}/points/{point_a}",
                   json={"kind": "entry", "label": "Hijacked", "geometry": point(75.0, 13.0)})
    assert r.status_code in (404, 409), r.text
    r = client.put(f"{base}/drafts/{draft}/routes/{draft_route}/checkpoints/{cp_a}",
                   json={"seq": 1, "label": "Hijacked", "geometry": point(75.0, 13.0), "expected_offset_min": 1,
                         "tolerance_min": 1})
    assert r.status_code in (404, 409), r.text

    # Zone reference pictures: a zone of site A through site B's URL is not found.
    zone_a = cfg_a["zones"][0]["id"]
    assert client.post(f"/app/v1/sites/{b.id}/zones/{zone_a}/references", content=PNG).status_code == 404


def test_link_messages_belong_to_the_stations_own_site(client, make, db, monkeypatch):
    a, b = make.site("Site A"), make.site("Site B")
    m = LinkMessage(msg_id=uuid.uuid4().hex[:16], direction="out", channel="satellite", priority=5, kind="status",
                    from_node="camp-x", body={}, text="TT1 S camp-x")
    db.add(m)
    db.commit()
    monkeypatch.setenv("TT_SITE_ID", str(a.id))
    get_settings.cache_clear()
    try:
        login_as(client, make, "operator", b)
        assert client.post(f"/app/v1/sites/{b.id}/links/messages/{m.id}/sent").status_code == 404
        assert client.get(f"/app/v1/sites/{b.id}/links/messages").json() == []
    finally:
        monkeypatch.delenv("TT_SITE_ID")
        get_settings.cache_clear()


def test_without_a_fixed_site_link_messages_show_only_at_their_camps_site(client, make, db):
    """A server not tied to one site (the cloud) keeps every site's satellite texts; each site sees its own."""
    from tt_server.models.operations import ControlPoint
    a, b = make.site("Site A"), make.site("Site B")
    camp = ControlPoint(site_id=a.id, kind="camp", label="Camp A")
    db.add(camp)
    db.flush()
    node = f"camp-{str(camp.id)[-6:]}"
    m = LinkMessage(msg_id=uuid.uuid4().hex[:16], direction="out", channel="satellite", priority=5, kind="status",
                    from_node=node, body={}, text=f"TT1 S {node}")
    db.add(m)
    db.commit()
    assert get_settings().site_id is None
    try:
        login_as(client, make, "operator", b)
        assert client.get(f"/app/v1/sites/{b.id}/links/messages").json() == []
        assert client.post(f"/app/v1/sites/{b.id}/links/messages/{m.id}/sent").status_code == 404
        login_as(client, make, "operator", a)
        assert [x["id"] for x in client.get(f"/app/v1/sites/{a.id}/links/messages").json()] == [str(m.id)]
        assert client.post(f"/app/v1/sites/{a.id}/links/messages/{m.id}/sent").status_code == 200
    finally:  # the sync schema is not emptied between tests
        db.execute(LinkMessage.__table__.delete())
        db.commit()


def test_wrong_logins_and_codes_are_throttled(client, make, db):
    u, secret = make.user()
    make.grant(u, "operator", "site", make.site())
    n = get_settings().login_max_failures
    for _ in range(n):
        r = client.post("/app/v1/session/login", json={"username": u.username, "password": "wrong", "totp": "000000"})
        assert r.status_code == 401
    # Even the right password and code now wait, so guessing can't continue.
    r = client.post("/app/v1/session/login", json={"username": u.username, "password": "correct horse",
                                                   "totp": totp_now(secret)})
    assert r.status_code == 429 and r.json()["code"] == "too_many_attempts"
    # ...but only from the address that guessed: the real user on another machine still gets in (VAPT 2026-12).
    from fastapi.testclient import TestClient

    other = TestClient(client.app, client=("192.0.2.7", 50000))
    assert other.post("/app/v1/session/login", json={"username": u.username, "password": "correct horse",
                                                     "totp": totp_now(secret)}).status_code == 200

    v, secret_v = make.user()
    make.grant(v, "site_lead", "site", make.site())
    assert client.post("/app/v1/session/login", json={"username": v.username, "password": "correct horse",
                                                      "totp": totp_now(secret_v)}).status_code == 200
    for _ in range(n):
        assert client.post("/app/v1/session/stepup", json={"totp": "000000"}).status_code == 401
    assert client.post("/app/v1/session/stepup", json={"totp": totp_now(secret_v)}).status_code == 429


def test_booking_api_is_rate_limited_per_key(client, make, db, monkeypatch):
    site = make.site()
    _, h = partner_key(make, db, site)
    monkeypatch.setenv("TT_API_KEY_PER_MINUTE", "3")
    get_settings.cache_clear()
    try:
        codes = [client.get("/api/v1/sites", headers=h).status_code for _ in range(5)]
        assert codes[:3] == [200, 200, 200] and codes[3] == 429
        r = client.get("/api/v1/sites", headers=h)
        assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
        # Another partner's key has its own allowance.
        _, other = partner_key(make, db, site, name="Hill Walkers")
        assert client.get("/api/v1/sites", headers=other).status_code == 200
    finally:
        monkeypatch.delenv("TT_API_KEY_PER_MINUTE")
        get_settings.cache_clear()


def test_xml_with_entities_or_bad_numbers_is_refused(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    bomb = ('<?xml version="1.0"?><!DOCTYPE g [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
            '<gpx><trk><trkseg><trkpt lat="13" lon="75"><name>&b;</name></trkpt></trkseg></trk></gpx>')
    for fmt, data in (("gpx", bomb), ("gpx", '<gpx><trk><trkseg><trkpt lat="x" lon="75"/><trkpt lat="13" lon="75"/>'
                                             '</trkseg></trk></gpx>'),
                      ("kml", "<kml><LineString><coordinates>a,b c,d</coordinates></LineString></kml>")):
        r = client.post(f"{base}/drafts/{draft}/routes/import", json={"name": "x", "format": fmt, "data": data})
        assert r.status_code == 422, r.text


def test_oversized_bodies_are_stopped_while_reading(client, make, db):
    # Partner API (internet-facing): 1 MB, checked from Content-Length and while streaming.
    site = make.site()
    _, auth = partner_key(make, db, site)
    big = b'{"x": "' + b"a" * (1 << 20) + b'"}'
    r = client.post("/api/v1/registrations", content=big, headers={**auth, "Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["code"] == "too_large"

    def chunks():
        for _ in range(20):
            yield b"a" * (100 << 10)
    r = client.post("/api/v1/registrations", content=chunks(), headers=auth)
    assert r.status_code == 413
    # Screens: 16 MB.
    login_as(client, make, "site_lead", site)
    r = client.post(f"/app/v1/sites/{site.id}/config/drafts", content=b"a" * ((16 << 20) + 1))
    assert r.status_code == 413


def test_security_headers_on_every_response(client):
    h = client.get("/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"] and h["referrer-policy"] == "no-referrer"
    # Full policy (T-SEC-9): no scripts from other sites, no inline scripts, no eval.
    csp = h["content-security-policy"]
    assert "script-src 'self';" in csp and "default-src 'self'" in csp and "unsafe-eval" not in csp
    # The API explorer loads its scripts from a CDN, so it keeps the smaller policy.
    assert "script-src" not in client.get("/docs").headers["content-security-policy"]


def test_csv_cells_never_run_as_spreadsheet_formulas():
    from tt_server.api.reports import _csv
    from tt_server.hardening import safe_cell
    assert [safe_cell(v) for v in ("=HYPERLINK(\"x\")", "+1", "-2", "@SUM(A1)", "\tx", "G-1", "", -3, 1.5, None)] == [
        "'=HYPERLINK(\"x\")", "'+1", "'-2", "'@SUM(A1)", "'\tx", "G-1", "", -3, 1.5, None]
    body = _csv([{"group": "=cmd|' /C calc'!A0", "trekkers": 5, "late_min": -4}], "t").body.decode()
    assert body.splitlines()[1].startswith("'=cmd") and body.splitlines()[1].endswith(",5,-4")


def test_the_station_can_hide_the_api_explorer(monkeypatch):
    from fastapi.testclient import TestClient

    from tt_server.api.app import create_app
    from tt_server.config import get_settings

    monkeypatch.setenv("TT_API_DOCS", "false")
    get_settings.cache_clear()
    try:
        c = TestClient(create_app())
        assert [c.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [404, 404, 404]
    finally:
        monkeypatch.delenv("TT_API_DOCS")
        get_settings.cache_clear()

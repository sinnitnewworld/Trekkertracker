"""Wearable gateway (T-DEV-1..4, E-DEV-2): generic-json readings, binding, unbound readings kept 24 h."""
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from tt_server.api.devices import purge_unbound
from tt_server.models.people import PositionFix, UnboundReading

from .conftest import login_as
from .test_booking_checkin import _checkin, book, partner_key, setup


def test_wearable_readings_bind_dedup_and_unbound(client, make, db):
    site, cfg, _ = setup(client, make, db)
    gw = client.post(f"/app/v1/sites/{site.id}/devices", json={"kind": "gateway", "label": "LoRa gateway"})
    assert gw.status_code == 201, gw.text
    gh = {"Authorization": f"Bearer {gw.json()['token']}"}
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=2).json()
    login_as(client, make, "guide", site)
    _, gid, trekkers, _ = _checkin(client, site, cfg, reg["registration_id"], 2)

    now = datetime.now(UTC)
    reading = lambda ext, dt=0: {"external_id": ext, "t": (now - timedelta(seconds=dt)).isoformat(),  # noqa: E731
                                 "lat": 13.2, "lon": 75.7, "accuracy_m": 8, "battery_pct": 64}
    # Before binding: kept as unbound, never a trekker position.
    r = client.post("/api/v1/devices/generic-json/readings", json={"readings": [reading("TAG-1", 60)]}, headers=gh)
    assert r.json() == {"accepted": 0, "unbound": 1, "rejected": []}

    b = client.post(f"/app/v1/sites/{site.id}/wearables/bind", json={"external_id": "TAG-1",
                                                                        "trekker_id": trekkers[0]["id"]})
    assert b.status_code == 201, b.text
    again = client.post(f"/app/v1/sites/{site.id}/wearables/bind", json={"external_id": "TAG-1",
                                                                            "trekker_id": trekkers[1]["id"]})
    assert again.status_code == 409

    body = {"readings": [reading("TAG-1"), reading("TAG-1"), {"external_id": "TAG-1", "t": "yesterday"},
                         {**reading("TAG-1"), "t": (now - timedelta(days=5)).isoformat()}]}
    r = client.post("/api/v1/devices/generic-json/readings", json=body, headers=gh).json()
    assert r["accepted"] == 2 and len(r["rejected"]) == 2
    fixes = db.scalar(select(func.count()).select_from(PositionFix).where(
        PositionFix.trekker_id == uuid.UUID(trekkers[0]["id"]), PositionFix.source == "wearable"))
    assert fixes == 1  # same (external_id, t) twice is one position

    login_as(client, make, "operator", site)
    w = client.get(f"/app/v1/sites/{site.id}/wearables").json()
    assert w["bound"][0]["battery_pct"] == 64 and w["bound"][0]["bound_to"]
    assert w["unbound"][0]["external_id"] == "TAG-1"

    # Unbound readings are deleted after 24 h.
    assert purge_unbound(db, now + timedelta(hours=25)) == 1
    db.commit()
    assert db.scalar(select(func.count()).select_from(UnboundReading)) == 0

    # Bad tokens, unknown adapters, other sites.
    assert client.post("/api/v1/devices/generic-json/readings", json=body, headers={"Authorization": "Bearer x"}
                       ).status_code == 401
    assert client.post("/api/v1/devices/acme/readings", json=body, headers=gh).status_code == 404
    assert client.get("/api/v1/devices/generic-json/health", headers=gh).json()["status"] == "ok"
    login_as(client, make, "guide", make.site("Other"))
    assert client.post(f"/app/v1/sites/{site.id}/wearables/bind",
                       json={"external_id": "TAG-2", "group_id": gid}).status_code == 403


def test_binding_in_the_checkin_batch_and_unbinding_at_checkout(client, make, db):
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=1).json()
    login_as(client, make, "guide", site)
    r, gid, trekkers, creds = _checkin(client, site, cfg, reg["registration_id"], 1)
    bid = str(uuid.uuid4())
    body = {"device_bindings": [{"id": bid, "external_id": "TAG-9", "group_id": gid}]}
    r = client.post(f"/app/v1/sites/{site.id}/checkin/batch", json=body)
    assert bid in r.json()["accepted"], r.text
    assert bid in client.post(f"/app/v1/sites/{site.id}/checkin/batch", json=body).json()["accepted"]  # retry
    clash = {"device_bindings": [{"id": str(uuid.uuid4()), "external_id": "TAG-9", "group_id": gid}]}
    assert client.post(f"/app/v1/sites/{site.id}/checkin/batch", json=clash).json()["rejected"][0]["code"] == \
        "already_bound"
    exit_id = next(p["id"] for p in cfg["routes"][0]["points"] if p["kind"] == "exit")
    client.post(f"/app/v1/sites/{site.id}/checkin/checkout/batch", json={"scans": [
        {"id": str(uuid.uuid4()), "credential_token": creds[0]["token"], "point_id": exit_id,
         "scanned_at": datetime.now(UTC).isoformat()}]})
    login_as(client, make, "operator", site)
    assert client.get(f"/app/v1/sites/{site.id}/wearables").json()["bound"] == []

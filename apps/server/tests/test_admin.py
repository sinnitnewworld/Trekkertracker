"""Admin screens' API (doc 06): sites, people, roles, companies and API keys; the site lead's devices, agencies and
duty roster. Everything needs a fresh code to change and is audited."""
import uuid
from datetime import UTC, datetime, timedelta

import pyotp
from sqlalchemy import select

from tt_server.models.operations import AuditEvent

from .conftest import login_as


def test_platform_admin_sets_up_a_site_its_people_and_a_company(client, make, db):
    login_as(client, make, "platform_admin", scope="platform")
    site = client.post("/app/v1/admin/sites", json={"name": "Hill fort trail", "utm_epsg": 32643})
    assert site.status_code == 201, site.text
    sid = site.json()["id"]
    assert len(site.json()["missing"]) == 2

    # The site can't go live without retention and a permission to fly (T-PRV-2, T-SITE-12).
    r = client.post(f"/app/v1/admin/sites/{sid}/activate")
    assert r.status_code == 409 and "keep evidence" in r.json()["detail"]
    bad = {"routine_evidence_days": 90, "incident_evidence_days": 30, "raw_video_days": 7, "position_fix_days": 30}
    assert client.put(f"/app/v1/admin/sites/{sid}/retention", json=bad).status_code == 422
    ok = {**bad, "incident_evidence_days": 365}
    assert client.put(f"/app/v1/admin/sites/{sid}/retention", json=ok).status_code == 200
    until = (datetime.now(UTC) + timedelta(days=200)).isoformat()
    r = client.patch(f"/app/v1/admin/sites/{sid}", json={"area_permission_ref": "DGCA/2026/118",
                                                         "area_permission_valid_until": until, "power": "Solar + UPS"})
    assert r.json()["missing"] == []
    assert client.post(f"/app/v1/admin/sites/{sid}/activate").json()["activated_at"]

    # A staff member: credentials shown once, then they can log in with them.
    r = client.post("/app/v1/admin/users", json={"username": "asha.k", "display_name": "Asha (site lead)"})
    assert r.status_code == 201, r.text
    u = r.json()
    creds = u["credentials"]
    assert creds["otpauth"].startswith("otpauth://totp/") and "password" in creds
    assert client.post("/app/v1/admin/users", json={"username": "asha.k", "display_name": "Again"}).status_code == 409
    assert client.post(f"/app/v1/admin/users/{u['id']}/roles",
                       json={"role": "site_lead", "scope_type": "platform"}).status_code == 422
    r = client.post(f"/app/v1/admin/users/{u['id']}/roles", json={"role": "site_lead", "scope_type": "site",
                                                                  "site_id": sid})
    assert r.status_code == 201 and r.json()["roles"][0]["site"] == "Hill fort trail"
    pin = client.post(f"/app/v1/admin/users/{u['id']}/pin").json()["pin"]
    assert len(pin) == 6 and pin.isdigit()

    other = client.__class__(client.app)
    assert other.post("/app/v1/session/login", json={"username": "asha.k", "password": creds["password"],
                                                     "totp": pyotp.TOTP(creds["totp_secret"]).now()}).status_code == 200
    assert other.get("/app/v1/session/sites").json()[0]["name"] == "Hill fort trail"
    # Disabling ends their session and removes their roles.
    assert client.post(f"/app/v1/admin/users/{u['id']}/disable").json()["roles"] == []
    assert other.get("/app/v1/session/me").status_code == 401

    # A company: linked to the site, a key shown once that works, then revoked.
    c = client.post("/app/v1/admin/companies", json={"name": "Peak Treks"}).json()
    c = client.post(f"/app/v1/admin/companies/{c['id']}/sites", json={"site_id": sid}).json()
    assert c["sites"][0]["name"] == "Hill fort trail"
    r = client.post(f"/app/v1/admin/companies/{c['id']}/api-keys").json()
    key = r["api_key"]
    assert key.startswith("tt_") and r["api_keys"][0]["prefix"].endswith("…")
    h = {"Authorization": f"Bearer {key}"}
    assert client.get("/api/v1/sites", headers=h).status_code == 200
    client.delete(f"/app/v1/admin/api-keys/{r['api_keys'][0]['id']}")
    assert client.get("/api/v1/sites", headers=h).status_code == 401

    actions = {a for a in db.scalars(select(AuditEvent.action)).all()}
    assert {"site.create", "site.retention", "site.activate", "user.create", "role.assign", "user.disable",
            "api_key.issue", "api_key.revoke"} <= actions


def test_only_the_platform_admin_manages_people(client, make, db):
    site = make.site()
    login_as(client, make, "site_lead", site)
    assert client.get("/app/v1/admin/users").status_code == 403
    assert client.post("/app/v1/admin/sites", json={"name": "Mine"}).status_code == 403


def test_site_lead_manages_devices_agencies_and_the_duty_roster(client, make, db):
    site = make.site()
    lead = login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}"
    d = client.post(f"{base}/devices", json={"kind": "checkpoint", "label": "Gate phone"})
    assert d.status_code == 201 and len(d.json()["token"]) > 20
    token = d.json()["token"]
    # One-scan setup (D75): the link carries the code after '#', so it never reaches the server's logs.
    assert d.json()["setup_link"].endswith(f"/checkpoint.html#device={token}")
    assert d.json()["qr_image"].startswith("data:image/svg+xml")
    o = client.post(f"{base}/devices", json={"kind": "checkpoint", "label": "Gate phone 2"},
                    headers={"Origin": "https://192.168.0.105"})
    assert o.json()["setup_link"].startswith("https://192.168.0.105/checkpoint.html#device=")
    g = client.post(f"{base}/devices", json={"kind": "gateway", "label": "Tracker gateway"})
    assert "setup_link" not in g.json() and "qr_image" not in g.json()
    assert client.get(f"{base}/devices").json()[0]["label"] == "Gate phone"
    client.post(f"{base}/devices/{d.json()['id']}/revoke")
    guide, _ = make.user(pin="482913")
    make.grant(guide, "guide", "site", site)
    r = client.post("/app/v1/session/pin", json={"device_token": token, "username": guide.username, "pin": "482913"})
    assert r.status_code == 401  # a revoked phone logs no one in

    aid = str(uuid.uuid4())
    assert client.put(f"{base}/agencies/{aid}", json={"name": "Range office", "role": "forest",
                                                      "radio_channel": "Ch 4"}).status_code == 200
    assert client.put(f"{base}/agencies/{aid}", json={"name": "x", "role": "army"}).status_code == 422
    assert client.get(f"{base}/agencies").json()[0]["radio_channel"] == "Ch 4"

    roster = client.get(f"{base}/roster").json()
    assert {s["id"] for s in roster["staff"]} >= {str(lead.id), str(guide.id)}
    on = client.post(f"{base}/roster", json={"user_id": str(lead.id), "duty": "backup", "phone": "+91 98450 00000"})
    assert on.status_code == 201 and on.json()[0]["duty"] == "backup"
    stranger, _ = make.user()
    assert client.post(f"{base}/roster", json={"user_id": str(stranger.id), "duty": "backup"}).status_code == 422
    assert client.post(f"{base}/roster/{on.json()[0]['id']}/end").json() == []

    # Another site's lead can't touch these.
    other = make.site("Other")
    login_as(client, make, "site_lead", other)
    assert client.post(f"/app/v1/sites/{other.id}/devices/{d.json()['id']}/revoke").status_code == 404
    assert client.get(f"{base}/devices").status_code == 403

"""Demo site for user acceptance testing and browser tests. Never run against a real site's database.

    uv run python -m tt_server.demo --out demo.json

Creates a site with a published map, a trek starting an hour ago, two bookings, staff logins with known codes,
one group already on the trail and the rules run once, so the dashboard has a late group and an off-trail alert.
Logins and the device code are written to --out (and printed).
"""
import argparse
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy import func

from .aerial.profiles import profile_for
from .api.app import create_app
from .auth.security import hash_secret, new_token, token_hash
from .db import get_session
from .models.operations import Drone, Pilot
from .models.people import PositionFix
from .models.platform import (ApiKey, DeviceEnrolment, DutyRoster, OperatorAccount, OperatorSite, RoleAssignment, Site,
                              SiteAgency, User)
from .rules.engine import evaluate

PASSWORD = "demo-password-1"
PIN = "482913"
# A sample trail about 3.2 km long running east (generic coordinates, not a real trek).
ROUTE = {"type": "LineString", "coordinates": [[75.700, 13.200], [75.715, 13.2005], [75.730, 13.200]]}


def _pt(lon, lat):
    return {"type": "Point", "coordinates": [lon, lat]}


def _sq(lon, lat, d=0.0004):
    return {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                                                [lon - d, lat + d], [lon - d, lat - d]]]}


def seed(suffix: str = "") -> dict:
    db = next(get_session())
    site = Site(name=f"Demo site{suffix}", utm_epsg=32643)
    db.add(site)
    db.flush()
    out = {"site_id": str(site.id), "password": PASSWORD, "pin": PIN, "users": {}}
    users = {}
    for role in ("site_lead", "operator", "guide", "pilot"):
        secret = pyotp.random_base32()
        u = User(username=f"demo-{role.replace('_', '-')}{suffix}", kind="staff", display_name=role.replace("_", " ").title(),
                 password_hash=hash_secret(PASSWORD), totp_secret=secret, pin_hash=hash_secret(PIN))
        db.add(u)
        db.flush()
        db.add(RoleAssignment(user_id=u.id, role=role, scope_type="site", scope_id=site.id))
        users[role] = u
        out["users"][role] = {"username": u.username, "totp_secret": secret}
    now = datetime.now(UTC)
    db.add(DutyRoster(site_id=site.id, user_id=users["operator"].id, duty="ground_team", phone="+910000000001",
                      starts_at=now))
    db.add(DutyRoster(site_id=site.id, user_id=users["site_lead"].id, duty="backup", phone="+910000000002",
                      starts_at=now))
    # The demo laptop's clock is taken as correct (a real site checks it against GPS, T-EDGE-8).
    site.settings = {"clock_checked_at": now.isoformat(), "clock_source": "manual", "clock_offset_s": 0,
                     "power": "Laptop on battery with a 20,000 mAh power bank (demo)",
                     # Demo values: a real site records its actual permission and the relay apps that passed V2.
                     "area_permission": {"ref": "DEMO-AREA-PERMISSION", "valid_until": (now + timedelta(days=365))
                                         .isoformat()},
                     "base": {"lat": 13.200, "lon": 75.700}, "approved_relay_apps": []}
    db.add(Drone(site_id=site.id, label="Atom 2", model="Potensic Atom 2", capability_profile=profile_for(
        "Potensic Atom 2")))
    db.add(Drone(site_id=site.id, label="Avata 360", model="DJI Avata 360", capability_profile=profile_for(
        "DJI Avata 360"), registration_ref="DEMO-UIN", permission_valid_until=now + timedelta(days=365)))
    db.add(Pilot(user_id=users["pilot"].id, rpc_ref="DEMO-RPC", valid_until=now + timedelta(days=365)))
    db.add(SiteAgency(site_id=site.id, name="Forest range office", role="forest", radio_channel="Ch 4"))
    token, h = new_token()
    db.add(DeviceEnrolment(site_id=site.id, kind="checkpoint", label="Demo phone", token_hash=h))
    out["device_token"] = token
    accounts = {}
    for name in ("Trek Co", "Hill Walkers"):
        a = OperatorAccount(name=f"{name}{suffix}")
        db.add(a)
        db.flush()
        db.add(OperatorSite(operator_account_id=a.id, site_id=site.id))
        prefix = secrets.token_hex(4)
        key = f"tt_{prefix}_{secrets.token_urlsafe(24)}"
        db.add(ApiKey(operator_account_id=a.id, prefix=prefix, key_hash=token_hash(key)))
        accounts[name] = key
        if name == "Trek Co":
            trek_co = a
    # A trekking company's manager and the site authority's viewer, for the company and authority pages.
    for role, scope_type, scope_id, account_id in (("company_manager", "company", None, trek_co.id),
                                                   ("authority_viewer", "site", site.id, None)):
        secret = pyotp.random_base32()
        u = User(username=f"demo-{role.replace('_', '-')}{suffix}", kind="company" if scope_type == "company" else "authority",
                 display_name=role.replace("_", " ").title(), password_hash=hash_secret(PASSWORD), totp_secret=secret)
        db.add(u)
        db.flush()
        db.add(RoleAssignment(user_id=u.id, role=role, scope_type=scope_type, scope_id=scope_id,
                              operator_account_id=account_id))
        out["users"][role] = {"username": u.username, "totp_secret": secret}
    db.commit()

    c = TestClient(create_app())
    lead = out["users"]["site_lead"]
    r = c.post("/app/v1/session/login", json={"username": lead["username"], "password": PASSWORD,
                                              "totp": pyotp.TOTP(lead["totp_secret"]).now()})
    r.raise_for_status()
    base = f"/app/v1/sites/{site.id}/config"
    draft = c.post(f"{base}/drafts").json()["draft_id"]
    rid = str(uuid.uuid4())
    c.put(f"{base}/drafts/{draft}/routes/{rid}", json={"name": "Ridge trail", "geometry": ROUTE,
                                                       "corridor_width_m": 30}).raise_for_status()
    c.post(f"{base}/drafts/{draft}/zones/auto-split", json={"route_id": rid, "zone_length_m": 1000}).raise_for_status()
    for kind, label, lon in (("entry", "Forest gate", 75.700), ("exit", "Village road", 75.730)):
        c.put(f"{base}/drafts/{draft}/routes/{rid}/points/{uuid.uuid4()}",
              json={"kind": kind, "label": label, "geometry": _pt(lon, 13.200)}).raise_for_status()
    for seq, (label, lon, off) in enumerate((("Stream crossing", 75.710, 40), ("Ridge top", 75.720, 80)), start=1):
        c.put(f"{base}/drafts/{draft}/routes/{rid}/checkpoints/{uuid.uuid4()}",
              json={"seq": seq, "label": label, "geometry": _pt(lon, 13.2003), "expected_offset_min": off,
                    "tolerance_min": 15}).raise_for_status()
    c.put(f"{base}/drafts/{draft}/areas/{uuid.uuid4()}",
          json={"kind": "restricted", "label": "Cliff edge", "geometry": _sq(75.716, 13.203)}).raise_for_status()
    c.post(f"{base}/drafts/{draft}/publish").raise_for_status()
    cfg = c.get(base).json()
    route = cfg["routes"][0]

    local = datetime.now(ZoneInfo(site.timezone)) - timedelta(minutes=62)
    start = max(local, local.replace(hour=0, minute=5))
    c.post(f"/app/v1/sites/{site.id}/treks", json={
        "route_id": route["stable_id"], "start_date": start.date().isoformat(),
        "start_time": start.strftime("%H:%M"), "expected_duration_min": 240}).raise_for_status()
    regs = {}
    for name, ref, count in (("Trek Co", "BK-101", 3), ("Hill Walkers", "BK-102", 4)):
        r = c.post("/api/v1/registrations", headers={"Authorization": f"Bearer {accounts[name]}",
                                                     "Idempotency-Key": str(uuid.uuid4())},
                   json={"booking_ref": f"{ref}{suffix}", "site_id": str(site.id), "route_id": str(route["stable_id"]),
                         "trek_date": start.date().isoformat(), "start_time": start.strftime("%H:%M"),
                         "participant_count": count, "minors_present": False})
        r.raise_for_status()
        regs[ref] = r.json()["registration_id"]

    # BK-101 is already on the trail with a guide; the leader's phone last reported 300 m north of the trail.
    gid = str(uuid.uuid4())
    people = [{"id": str(uuid.uuid4()), "group_id": gid} for _ in range(3)]
    people.append({"id": str(uuid.uuid4()), "group_id": gid, "role": "guide"})
    creds = [{"id": str(uuid.uuid4()), "trekker_id": p["id"], "kind": "qr", "token": secrets.token_urlsafe(16)}
             for p in people]
    entry = next(p["id"] for p in route["points"] if p["kind"] == "entry")
    started = datetime.now(UTC) - timedelta(minutes=60)
    c.post(f"/app/v1/sites/{site.id}/checkin/batch", json={
        "groups": [{"id": gid, "registration_id": regs["BK-101"], "size": 3}], "trekkers": people,
        "credentials": creds,
        "scans": [{"id": str(uuid.uuid4()), "trekker_id": p["id"], "point_id": entry,
                   "scanned_at": started.isoformat()} for p in people]}).raise_for_status()
    out["wristbands"] = [x["token"] for x in creds]
    for minutes_ago in (25, 15, 5):
        db.add(PositionFix(site_id=site.id, group_id=uuid.UUID(gid), source="tracker_app", accuracy_m=8,
                           fixed_at=datetime.now(UTC) - timedelta(minutes=minutes_ago),
                           geom=func.ST_SetSRID(func.ST_MakePoint(75.706, 13.2035), 4326)))
    db.commit()
    evaluate(db, site.id, datetime.now(UTC))
    db.commit()
    db.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="write logins and codes to this JSON file")
    ap.add_argument("--suffix", default="", help="added to names so the demo can be seeded more than once")
    a = ap.parse_args()
    out = seed(a.suffix)
    text = json.dumps(out, indent=2)
    if a.out:
        with open(a.out, "w") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()

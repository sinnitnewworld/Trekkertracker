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
# A 3-day valley circuit south of it, with two overnight camps (R3).
VALLEY = {"type": "LineString", "coordinates": [[75.700, 13.180], [75.715, 13.1805], [75.730, 13.180]]}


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
    # Our head office: sets up sites, people and companies (Admin page).
    secret = pyotp.random_base32()
    admin = User(username=f"demo-platform-admin{suffix}", kind="staff", display_name="Platform Admin",
                 password_hash=hash_secret(PASSWORD), totp_secret=secret)
    db.add(admin)
    db.flush()
    db.add(RoleAssignment(user_id=admin.id, role="platform_admin", scope_type="platform"))
    out["users"]["platform_admin"] = {"username": admin.username, "totp_secret": secret}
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
    # Demo values: a real site's retention is a contract decision (T-PRV-2).
    site.retention_policy = {"routine_evidence_days": 30, "incident_evidence_days": 365, "raw_video_days": 7,
                             "position_fix_days": 30, "min_evidence_days": 7}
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

    # https: an installed station sets its session cookie "Secure", which a client only sends back over https.
    c = TestClient(create_app(), base_url="https://testserver")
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
    vid = str(uuid.uuid4())
    c.put(f"{base}/drafts/{draft}/routes/{vid}", json={"name": "Valley circuit", "geometry": VALLEY,
                                                       "corridor_width_m": 30}).raise_for_status()
    c.post(f"{base}/drafts/{draft}/zones/auto-split", json={"route_id": vid, "zone_length_m": 1000}).raise_for_status()
    for kind, label, lon in (("entry", "Valley gate", 75.700), ("camp", "Camp 1", 75.710), ("camp", "Camp 2", 75.722),
                             ("exit", "Valley exit", 75.730)):
        body = {"kind": kind, "label": label, "geometry": _pt(lon, 13.1803)}
        if kind == "camp":
            body["area"] = _sq(lon, 13.1803, 0.0008)
        c.put(f"{base}/drafts/{draft}/routes/{vid}/points/{uuid.uuid4()}", json=body).raise_for_status()
    c.put(f"{base}/drafts/{draft}/areas/{uuid.uuid4()}",
          json={"kind": "restricted", "label": "Cliff edge", "geometry": _sq(75.716, 13.203)}).raise_for_status()
    c.post(f"{base}/drafts/{draft}/publish").raise_for_status()
    cfg = c.get(base).json()
    route = next(r for r in cfg["routes"] if r["name"] == "Ridge trail")

    local = datetime.now(ZoneInfo(site.timezone)) - timedelta(minutes=62)
    start = max(local, local.replace(hour=0, minute=5))
    c.post(f"/app/v1/sites/{site.id}/treks", json={
        "route_id": route["stable_id"], "start_date": start.date().isoformat(),
        "start_time": start.strftime("%H:%M"), "expected_duration_min": 240}).raise_for_status()
    out["ridge_trek"] = {"date": start.date().isoformat(), "time": start.strftime("%H:%M")}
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
    _multiday(c, db, site, cfg, accounts, suffix)
    out["users"]["support_engineer"] = _r4(db, site, suffix, users["operator"].id)
    evaluate(db, site.id, datetime.now(UTC))
    db.commit()
    # Made-up terrain so the detailed map works with no internet; labelled "sample" on every screen (D72).
    from . import maps  # noqa: PLC0415
    maps.build_sample(db, site.id)
    # And for one catalogue trail, so planning from the trail list shows a map (D73). Also made up.
    from . import catalogue  # noqa: PLC0415
    maps.build_sample(db, maps.trail_key("kudremukh"), bbox=catalogue.bbox(catalogue.trail("kudremukh")))
    db.close()
    return out


def _multiday(c: TestClient, db, site: Site, cfg: dict, accounts: dict, suffix: str) -> None:
    """A 3-day trek that started yesterday: the group slept at Camp 1 and is walking to Camp 2. Two camp kits:
    Camp 1 reports by radio; Camp 2 sent a satellite text three hours ago and has been quiet since."""
    from .models.operations import ControlPoint  # noqa: PLC0415

    route = next(r for r in cfg["routes"] if r["name"] == "Valley circuit")
    pt = {p["label"]: p["id"] for p in route["points"]}
    now = datetime.now(UTC)
    tz = ZoneInfo(site.timezone)
    day1 = (now - timedelta(hours=30)).astimezone(tz)
    trek = c.post(f"/app/v1/sites/{site.id}/treks", json={
        "route_id": route["stable_id"], "start_date": day1.date().isoformat(), "start_time": "07:00",
        "expected_duration_min": 3 * 24 * 60, "end_date": (now + timedelta(hours=30)).astimezone(tz).date().isoformat()})
    trek.raise_for_status()
    legs = [("Valley gate", "Camp 1", -30, -23), ("Camp 1", "Camp 2", -2, 4), ("Camp 2", "Valley exit", 20, 28)]
    c.put(f"/app/v1/sites/{site.id}/treks/{trek.json()['trek_id']}/stages", json={"stages": [
        {"seq": i, "day": i, "from_point_id": pt[a], "to_point_id": pt[b],
         "depart_from": (now + timedelta(hours=d)).isoformat(), "depart_to": (now + timedelta(hours=d + 1)).isoformat(),
         "arrive_from": (now + timedelta(hours=r - 2)).isoformat(), "arrive_to": (now + timedelta(hours=r)).isoformat()}
        for i, (a, b, d, r) in enumerate(legs, start=1)]}).raise_for_status()
    reg = c.post("/api/v1/registrations", headers={"Authorization": f"Bearer {accounts['Hill Walkers']}",
                                                   "Idempotency-Key": str(uuid.uuid4())},
                 json={"booking_ref": f"BK-201{suffix}", "site_id": str(site.id), "route_id": str(route["stable_id"]),
                       "trek_date": day1.date().isoformat(), "start_time": "07:00",
                       "participant_count": 4, "minors_present": False})
    reg.raise_for_status()
    gid = str(uuid.uuid4())
    people = [{"id": str(uuid.uuid4()), "group_id": gid} for _ in range(4)]
    people.append({"id": str(uuid.uuid4()), "group_id": gid, "role": "guide"})
    creds = [{"id": str(uuid.uuid4()), "trekker_id": p["id"], "kind": "qr", "token": secrets.token_urlsafe(16)}
             for p in people]

    def scans(kind, point, hours):
        return [{"id": str(uuid.uuid4()), "credential_token": x["token"], "kind": kind, "point_id": pt[point],
                 "scanned_at": (now + timedelta(hours=hours)).isoformat()} for x in creds]
    c.post(f"/app/v1/sites/{site.id}/checkin/batch", json={
        "groups": [{"id": gid, "registration_id": reg.json()["registration_id"], "size": 4}], "trekkers": people,
        "credentials": creds,
        "scans": [{"id": str(uuid.uuid4()), "trekker_id": p["id"], "point_id": pt["Valley gate"],
                   "scanned_at": (now - timedelta(hours=29, minutes=40)).isoformat()} for p in people]}
           ).raise_for_status()
    c.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json={"scans": scans("camp_in", "Camp 1", -24)}
           ).raise_for_status()
    c.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json={"scans": scans("camp_out", "Camp 1", -1.5)}
           ).raise_for_status()
    db.add(PositionFix(site_id=site.id, group_id=uuid.UUID(gid), source="tracker_app", accuracy_m=10,
                       fixed_at=now - timedelta(minutes=4), geom=func.ST_SetSRID(func.ST_MakePoint(75.714, 13.1805),
                                                                                  4326)))
    db.commit()

    # The valley circuit's zones are the ones south of the ridge trail.
    zones = sorted((z for z in cfg["zones"] if z["geometry"]["coordinates"][0][0][1] < 13.19),
                   key=lambda z: z["geometry"]["coordinates"][0][0][0])
    half = max(1, len(zones) // 2)
    ids = {"base": str(uuid.uuid4()), "Camp 1": str(uuid.uuid4()), "Camp 2": str(uuid.uuid4())}
    for name, zs, point in (("base", [], None), ("Camp 1", zones[:half], pt["Camp 1"]),
                            ("Camp 2", zones[half:], pt["Camp 2"])):
        c.put(f"/app/v1/sites/{site.id}/control-points/{ids[name]}", json={
            "kind": "base" if name == "base" else "camp", "label": "Base station" if name == "base" else name,
            "point_id": point, "zone_ids": [z["id"] for z in zs], "report_interval_s": 3600}).raise_for_status()
    for name in ("Camp 1", "Camp 2"):
        c.post(f"/app/v1/sites/{site.id}/control-points/{ids[name]}/enrol").raise_for_status()
    node2 = f"camp-{ids['Camp 2'][-6:]}"
    sent = now - timedelta(hours=3)
    c.post(f"/app/v1/sites/{site.id}/links/inbound",
           json={"text": f"TT1 S {node2} {sent.strftime('%d%H%MZ')} G0 P0 C0 A0 I0"}).raise_for_status()
    db.expire_all()
    cp1, cp2 = db.get(ControlPoint, uuid.UUID(ids["Camp 1"])), db.get(ControlPoint, uuid.UUID(ids["Camp 2"]))
    cp1.last_heard_at, cp1.last_heard_via = now - timedelta(minutes=12), "lora"
    cp2.last_heard_at = sent
    db.commit()


def _r4(db, site: Site, suffix: str, operator_id: uuid.UUID) -> dict:
    """R4 screens: a drone alert to give feedback on, a cached sample forecast, and a support engineer's request."""
    from sqlalchemy import select, text

    from .models.operations import AlertAction
    from .models.platform import BreakGlassGrant
    from .models.site_config import ConfigVersion, Zone
    from .rules.alerts import Candidate, upsert

    now = datetime.now(UTC)
    zones = db.scalars(select(Zone).join(ConfigVersion, ConfigVersion.id == Zone.config_version_id).where(
        Zone.site_id == site.id, ConfigVersion.status == "published",
        text("ST_Y(ST_Centroid(site_config.zone.geom)) > 13.19")).order_by(Zone.label)).all()
    z = zones[min(1, len(zones) - 1)]
    cand = Candidate("A10", "warning", f"obstruction:{z.id}", f"Trail may be blocked (fallen tree), {z.label} "
                     "(confidence 0.71)", zone_id=z.id, lon=75.712, lat=13.2003, confidence=0.71)
    alert, _ = upsert(db, site.id, cand, now - timedelta(minutes=4))
    # The operator has already acknowledged it and sent the ground team; feedback on the detection is still open.
    alert.status = "acknowledged"
    db.flush()
    db.add(AlertAction(alert_id=alert.id, action="ack", user_id=operator_id, at=now - timedelta(minutes=3)))
    # A sample forecast, as the station would cache it from a provider (marked as demo data on the pilot page).
    hours = [{"t": (now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=i)).isoformat().replace("+00:00", "Z"),
              "temp_c": 22 - i * 0.5, "wind_ms": 3.5 + i * 0.5, "rain": "none" if i < 4 else "light",
              "rain_chance": 10 + i * 10} for i in range(1, 9)]
    site.settings = {**site.settings, "weather": {"rain": "none", "wind_ms": 3.2, "gust_ms": 5.1, "temp_c": 22.4,
                                                  "hours": hours, "source": "demo", "at": (now - timedelta(minutes=12))
                                                  .isoformat(), "credit": "Sample forecast (demo data, not real)"}}
    secret = pyotp.random_base32()
    u = User(username=f"demo-support-engineer{suffix}", kind="staff", display_name="Support Engineer",
             password_hash=hash_secret(PASSWORD), totp_secret=secret)
    db.add(u)
    db.flush()
    db.add(RoleAssignment(user_id=u.id, role="support_engineer", scope_type="site", scope_id=site.id))
    db.add(BreakGlassGrant(user_id=u.id, site_id=site.id, reason="Checking why Camp 2 shows no update since this "
                           "morning (ticket 4512)", hours=2, starts_at=now - timedelta(minutes=8),
                           ends_at=now - timedelta(minutes=8), status="pending"))
    db.commit()
    return {"username": u.username, "totp_secret": secret}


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

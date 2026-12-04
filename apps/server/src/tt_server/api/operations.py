"""Control-room operations (R1 step 8): attention paging, shift handover, no-fly flag, clock check,
readiness check and paper pack (T-EDGE-5–8, T-EDGE-10, T-SYNC-7, T-PWR-1)."""
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, maps
from ..auth.principal import Principal
from ..config import get_settings
from ..db import get_session
from ..models.operations import Alert, AttentionPage, Drone, Incident, NoFlyFlag, Notification, Shift
from ..models.people import Registration, Trek
from ..models.platform import DeviceEnrolment, DutyRoster, Site, SiteAgency, User
from ..models.site_config import ConfigVersion, OfflinePack
from ..outbox import emit
from ..aerial.profiles import needs_registration, profile_for
from ..perception.detector import ModelError, resolve_model
from ..perception.zones import zone_statuses
from ..safety import attention, delivery, paper_pack
from .deps import current_principal, problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["operations"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------ attention (T-EDGE-5)


@router.get("/attention")
def attention_state(site_id: uuid.UUID, db: Session = Depends(get_session),
                    _: Principal = Depends(require("dashboard.view"))):
    """Per open alert: `sound`, `banner` or `paged`. The dashboard plays the sound and shows the banner."""
    return attention.state(db, site_id)


@router.get("/attention/mine")
def my_pages(site_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(current_principal)):
    """Pages for the logged-in staff member (the backup's phone polls this over the LAN)."""
    rows = db.execute(select(AttentionPage, Alert).join(Alert, Alert.id == AttentionPage.alert_id).where(
        AttentionPage.staff_user_id == p.user_id, AttentionPage.channel == "lan_push",
        AttentionPage.acked_at.is_(None), Alert.site_id == site_id)).all()
    site = db.get(Site, site_id)
    return [{"id": pg.id, "alert_id": a.id, "text": f"Unacknowledged alert at {site.name}", "sent_at": pg.sent_at}
            for pg, a in rows]


# ------------------------------------------------------------------ no-fly flag (T-EDGE-7, D34)


class NoFlyIn(Strict):
    reason: Literal["no_fly", "weather", "night"]
    note: str | None = Field(None, max_length=500)
    until: datetime | None = None


def active_no_fly(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> NoFlyFlag | None:
    now = now or datetime.now(UTC)
    return db.scalars(select(NoFlyFlag).where(
        NoFlyFlag.site_id == site_id, NoFlyFlag.starts_at <= now,
        (NoFlyFlag.ends_at.is_(None)) | (NoFlyFlag.ends_at > now)).order_by(NoFlyFlag.starts_at.desc())).first()


def _flag_out(f: NoFlyFlag | None) -> dict | None:
    if f is None:
        return None
    return {"id": f.id, "reason": f.reason, "note": f.note, "since": f.starts_at, "until": f.ends_at}


@router.get("/no-fly")
def get_no_fly(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(require("dashboard.view"))):
    return {"active": _flag_out(active_no_fly(db, site_id))}


@router.post("/no-fly", status_code=201)
def set_no_fly(site_id: uuid.UUID, body: NoFlyIn, db: Session = Depends(get_session),
               p: Principal = Depends(require("noflight.set"))):
    now = datetime.now(UTC)
    if body.until is not None and body.until <= now:
        raise problem(422, "validation_failed", "The end time must be in the future")
    cur = active_no_fly(db, site_id, now)
    if cur is not None:
        cur.ends_at = now
    f = NoFlyFlag(site_id=site_id, reason=body.reason, note=body.note, set_by=p.user_id, starts_at=now,
                  ends_at=body.until)
    db.add(f)
    db.flush()
    emit(db, f)
    audit.record(db, action="noflight.set", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="no_fly_flag", entity_id=str(f.id), payload={"reason": body.reason})
    db.commit()
    return {"active": _flag_out(f)}


@router.post("/no-fly/end")
def end_no_fly(site_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(require("noflight.set"))):
    f = active_no_fly(db, site_id)
    if f is None:
        raise problem(409, "conflict", "No-fly isn't set")
    f.ends_at = datetime.now(UTC)
    emit(db, f)
    audit.record(db, action="noflight.end", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="no_fly_flag", entity_id=str(f.id))
    db.commit()
    return {"active": None}


# ------------------------------------------------------------------ shift handover (T-EDGE-6, D33)


def handover_summary(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    alerts = db.scalars(select(Alert).where(Alert.site_id == site_id, Alert.status.in_(["open", "acknowledged"]))
                        .order_by(Alert.first_seen)).all()
    incidents = db.scalars(select(Incident).where(Incident.site_id == site_id,
                                                  Incident.status.notin_(["resolved", "false_alarm"]))).all()
    queued = db.scalars(select(Notification).join(Incident, Incident.id == Notification.incident_id).where(
        Incident.site_id == site_id, Notification.status != "sent", Notification.channel == "sms")).all()
    quiet = db.scalars(select(DeviceEnrolment).where(
        DeviceEnrolment.site_id == site_id, DeviceEnrolment.revoked_at.is_(None),
        DeviceEnrolment.kind == "checkpoint",
        (DeviceEnrolment.last_seen_at.is_(None)) | (DeviceEnrolment.last_seen_at < now - timedelta(minutes=30)))).all()
    stale = [z for z in zone_statuses(db, site_id, now) if z["status"] in ("stale", "warning")]
    flag = active_no_fly(db, site_id, now)
    summary = {
        "open_alerts": [{"id": str(a.id), "title": a.title, "severity": a.severity, "status": a.status} for a in alerts],
        "open_incidents": [{"id": str(i.id), "code": i.code, "status": i.status} for i in incidents],
        "stale_zones": [{"id": str(z["zone_id"]), "label": z["label"], "status": z["status"], "reason": z.get("reason")}
                        for z in stale],
        "devices_not_heard": [{"id": str(d.id), "label": d.label,
                               "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None} for d in quiet],
        "messages_not_sent": [{"id": str(n.id), "status": n.status, "attempts": n.attempts} for n in queued],
        "no_fly": _flag_out(flag) and {k: str(v) for k, v in _flag_out(flag).items()},
    }
    summary["hash"] = hashlib.sha256(json.dumps(summary, sort_keys=True, default=str).encode()).hexdigest()
    return summary


@router.get("/shift")
def get_shift(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(require("dashboard.view"))):
    cur = db.scalars(select(Shift).where(Shift.site_id == site_id).order_by(Shift.started_at.desc())).first()
    who = db.get(User, cur.operator_user_id) if cur else None
    return {"current": {"operator": who.display_name, "user_id": who.id, "since": cur.started_at} if cur else None,
            "handover": handover_summary(db, site_id)}


class TakeShiftIn(Strict):
    summary_hash: str = Field(min_length=64, max_length=64)


@router.post("/shift/take", status_code=201)
def take_shift(site_id: uuid.UUID, body: TakeShiftIn, db: Session = Depends(get_session),
               p: Principal = Depends(require("shift.take"))):
    """The incoming operator confirms they've seen the handover. If anything changed since, they review again."""
    now_summary = handover_summary(db, site_id)
    if body.summary_hash != now_summary["hash"]:
        raise problem(409, "handover_changed", "Something changed since you opened the handover. Review it again.")
    s = Shift(site_id=site_id, operator_user_id=p.user_id, summary_hash=body.summary_hash)
    db.add(s)
    db.flush()
    audit.record(db, action="shift.take", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="shift", entity_id=str(s.id), payload={"summary_hash": body.summary_hash})
    db.commit()
    return {"shift_id": s.id, "since": s.started_at}


# ------------------------------------------------------------------ clock check (T-EDGE-8, D35)


class ClockIn(Strict):
    source: Literal["gps", "cloud", "manual"]
    reference_time: datetime = Field(description="Time from the GPS device or cloud, or the time the operator read")


def clock_ok(site: Site, now: datetime | None = None) -> bool:
    if not get_settings().require_clock_check:
        return True
    at = (site.settings or {}).get("clock_checked_at")
    now = now or datetime.now(UTC)
    return bool(at) and now - datetime.fromisoformat(at) < timedelta(hours=24)


@router.post("/clock/check")
def clock_check(site_id: uuid.UUID, body: ClockIn, db: Session = Depends(get_session),
                p: Principal = Depends(require("dashboard.view"))):
    now = datetime.now(UTC)
    offset = (now - body.reference_time).total_seconds()
    if abs(offset) > 60 and body.source != "manual":
        raise problem(409, "clock_offset", f"The field station clock is {abs(offset):.0f} s "
                      f"{'ahead' if offset > 0 else 'behind'}. Fix the clock before treks start.")
    site = db.get(Site, site_id)
    site.settings = {**(site.settings or {}), "clock_checked_at": now.isoformat(), "clock_source": body.source,
                     "clock_offset_s": round(offset, 1)}
    audit.record(db, action="clock.check", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 payload={"source": body.source, "offset_s": round(offset, 1)})
    db.commit()
    return {"offset_s": round(offset, 1), "source": body.source, "checked_at": now}


# ------------------------------------------------------------------ readiness (T-SYNC-7, T-PWR-1, T-TD-8)


@router.get("/treks/{trek_id}/readiness")
def readiness(site_id: uuid.UUID, trek_id: uuid.UUID, db: Session = Depends(get_session),
              _: Principal = Depends(require("dashboard.view"))):
    trek = db.get(Trek, trek_id)
    if trek is None or trek.site_id != site_id:
        raise problem(404, "not_found", "Trek not found")
    site = db.get(Site, site_id)
    now = datetime.now(UTC)
    items = []

    def add(key, label, state, detail=None):
        items.append({"key": key, "label": label, "state": state, "detail": detail})

    cv = db.get(ConfigVersion, trek.config_version_id)
    add("map", "Map published", "ok" if cv and cv.status in ("published", "superseded") else "fail",
        f"Version {cv.number}" + (" (a newer version exists; this trek stays on it)" if cv.status == "superseded" else "")
        if cv else "No map version")
    n = db.scalar(select(func.count()).select_from(Registration).where(Registration.trek_id == trek.id,
                                                                     Registration.status != "cancelled")) or 0
    add("bookings", "Bookings on this station", "ok" if n else "warn",
        f"{n} bookings" if n else "None yet. Walk-in and provisional check-in still work.")
    roster = db.scalars(select(DutyRoster).where(DutyRoster.site_id == site_id, DutyRoster.ends_at.is_(None))).all()
    duties = {r.duty for r in roster}
    if not roster:
        add("roster", "Duty roster", "fail", "No one on duty: nobody can be paged or sent an SMS")
    else:
        names = ", ".join(sorted(d.replace("_", " ") for d in duties))
        add("roster", "Duty roster", "ok" if "backup" in duties else "warn",
            names if "backup" in duties else f"{names}. No backup to page for unacknowledged alerts.")
    ag = db.scalar(select(func.count()).select_from(SiteAgency).where(SiteAgency.site_id == site_id)) or 0
    add("agencies", "Outside agencies listed", "ok" if ag else "warn", f"{ag} listed" if ag else "None to hand over to")
    rp = site.retention_policy or {}
    missing_ret = [k for k in ("routine_evidence_days", "incident_evidence_days", "raw_video_days", "position_fix_days")
                   if k not in rp]
    add("retention", "How long data is kept", "fail" if missing_ret else "ok",
        "Not set for this site. The platform admin sets it (Admin → Sites) before the site goes live."
        if missing_ret else f"Evidence {rp['routine_evidence_days']} days, incidents {rp['incident_evidence_days']} days, "
        f"positions {rp['position_fix_days']} days")
    add("clock", "Clock checked", "ok" if clock_ok(site, now) else "fail",
        f"Offset {site.settings.get('clock_offset_s')} s ({site.settings.get('clock_source')})"
        if clock_ok(site, now) and (site.settings or {}).get("clock_checked_at") else "Check the clock before the trek starts")
    flag = active_no_fly(db, site_id, now)
    add("no_fly", "Drone flying allowed", "warn" if flag else "ok",
        f"No-fly set: {flag.reason.replace('_', ' ')}. GPS and scan checks continue." if flag else None)
    drones = db.scalars(select(Drone).where(Drone.site_id == site_id)).all()
    area = (site.settings or {}).get("area_permission") or {}
    area_ok = bool(area.get("ref")) and bool(area.get("valid_until")) and \
        datetime.fromisoformat(area["valid_until"]) > now
    valid = [d for d in drones if not needs_registration(d.capability_profile or profile_for(d.model))
             or (d.registration_ref and d.permission_valid_until and d.permission_valid_until > now)]
    if not area_ok:
        add("drones", "Drones ready to fly", "warn", "The site's permission to fly is missing or expired. GPS and scan "
            "checks only.")
    else:
        add("drones", "Drones ready to fly", "ok" if valid else "warn",
            ", ".join(d.label for d in valid) if valid else "No drone with a valid registration. GPS and scan checks only.")
    s = get_settings()
    from .status import status as system_status  # noqa: PLC0415

    beat = next((c for c in system_status(db, site_id, now)["checks"] if c["key"] == "worker"), None)
    if beat:
        add("worker", "Background checks running", "ok" if beat["state"] == "ok" else "fail",
            beat["detail"] if beat["state"] == "ok" else f"{beat['detail']}. Without them no missed-checkpoint or "
            "overdue alert fires.")
    if s.detector == "test-marker":
        add("model", "AI person counting", "warn", "Only the test detector is loaded (finds red marker boards, not "
            "people). Install the person model once, with internet: trekker-station model install dfine-s. "
            "Drone video can still be watched.")
    else:
        try:
            m = resolve_model(s.detector, s.model_registry, s.model_dir, s.release_build)
            add("model", "AI person counting", "ok", f"{m.id}, version {m.version}")
        except ModelError as e:  # E-AI-5: a missing or changed model file stops the trek being marked ready
            add("model", "AI person counting", "fail", f"{e}. Drone video won't be analysed. Install it again: "
                f"trekker-station model install {s.detector}")
    if not s.night_rule:
        add("night_rule", "Night rule", "fail", "Turned off on this station (demo or test setting). Turn it back on.")
    pack = db.scalars(select(OfflinePack).where(OfflinePack.site_id == site_id).order_by(OfflinePack.built_at.desc())).first()
    man = maps.manifest(site_id) if pack else None
    if man and man.get("sample"):
        add("offline_map", "Offline map pack", "warn", "Sample terrain only (demo data, not real). Make the real pack "
            "on the Map page while online.")
    elif man:
        add("offline_map", "Offline map pack", "ok", f"Made {man['created_at'][:10]}"
            + ("" if man.get("has_basemap") else ". Terrain only, no base map"))
    else:
        add("offline_map", "Offline map pack", "warn", "Not made: the map shows routes and zones but no base map or "
            "terrain. Make it on the Map page while online.")
    power = (site.settings or {}).get("power")
    add("power", "Power setup", "ok" if power else "warn", power or "Not recorded for this site (D58)")
    add("paper_pack", "Paper pack printed", "warn", "Print it from the Treks page before the trek starts")
    worst = "fail" if any(i["state"] == "fail" for i in items) else "warn" if any(i["state"] == "warn" for i in items) else "ok"
    return {"trek_id": trek.id, "overall": worst, "items": items}


@router.get("/treks/{trek_id}/paper-pack", response_class=HTMLResponse)
def get_paper_pack(site_id: uuid.UUID, trek_id: uuid.UUID, db: Session = Depends(get_session),
                   p: Principal = Depends(require("dashboard.view"))):
    trek = db.get(Trek, trek_id)
    if trek is None or trek.site_id != site_id:
        raise problem(404, "not_found", "Trek not found")
    audit.record(db, action="paper_pack.print", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trek", entity_id=str(trek.id))
    db.commit()
    return HTMLResponse(paper_pack.build(db, trek))


@router.get("/notifications/overdue")
def overdue_messages(site_id: uuid.UUID, db: Session = Depends(get_session),
                     _: Principal = Depends(require("incident.manage"))):
    return [{"id": n.id, "incident_id": n.incident_id, "status": n.status, "attempts": n.attempts,
             "last_error": n.last_error, "queued_at": n.queued_at} for n in delivery.overdue(db, site_id)]


@router.get("/zones")
def zones(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(require("dashboard.view"))):
    """Zone status with expected people (summed across all groups, D40) and the last drone check."""
    return zone_statuses(db, site_id)

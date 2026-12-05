"""Admin (Admin API doc 06, roles doc 11): what the command line did until now, for the screens.

Platform admin (`platform.admin`, fresh code): sites (create, retention, permission to fly, power), staff and
their roles, trekking companies, their sites and API keys.
Site lead (`site.settings`, fresh code): the site's devices (checkpoint phones, read-only copies), outside agencies
and the duty roster.

New passwords, authenticator secrets, PINs, API keys and device tokens are shown once and stored only as hashes
(T-SEC-5). Every change is audited. Staff accounts hold a display name and, for the duty roster, a phone number;
never anything about trekkers.
"""
import secrets
import uuid
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import quote

import segno
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..auth.roles import ROLE_SCOPES
from ..auth.security import hash_secret, new_token, new_totp_secret, token_hash, valid_pin
from ..db import get_session
from ..phone_setup import qr_data_uri, safe_origin, setup_link
from ..models.platform import (ApiKey, AuthSession, DeviceEnrolment, DutyRoster, OperatorAccount, OperatorSite,
                               RoleAssignment, Site, SiteAgency, User)
from .deps import problem, require, require_any

router = APIRouter(prefix="/app/v1", tags=["admin"])
ADMIN = require("platform.admin")
ADMIN_READ = require_any("platform.admin")
LEAD = require("site.settings")
LEAD_READ = require_any("site.settings")
RETENTION = ("routine_evidence_days", "incident_evidence_days", "raw_video_days", "position_fix_days")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _now() -> datetime:
    return datetime.now(UTC)


def _audit(db: Session, p: Principal, action: str, entity: str, entity_id, site_id=None, payload=None) -> None:
    audit.record(db, action=action, actor_kind="user", actor_id=str(p.user_id), site_id=site_id, entity=entity,
                 entity_id=str(entity_id), payload=payload)


# ------------------------------------------------------------------ sites


class SiteIn(Strict):
    name: str = Field(min_length=2, max_length=120)
    timezone: str = Field("Asia/Kolkata", max_length=40)
    utm_epsg: int = Field(32643, ge=32601, le=32760, description="UTM zone for metre maths, e.g. 32643 (43N)")


class Retention(Strict):
    routine_evidence_days: int = Field(ge=1, le=3650)
    incident_evidence_days: int = Field(ge=1, le=3650)
    raw_video_days: int = Field(ge=1, le=3650)
    position_fix_days: int = Field(ge=1, le=3650)
    min_evidence_days: int | None = Field(None, ge=1, le=3650, description="Shorter, for groups with minors (D60)")


class SitePatch(Strict):
    name: str | None = Field(None, min_length=2, max_length=120)
    area_permission_ref: str | None = Field(None, max_length=120)
    area_permission_valid_until: datetime | None = None
    power: str | None = Field(None, max_length=300)


def _site_out(s: Site) -> dict:
    st = s.settings or {}
    area = st.get("area_permission") or {}
    return {"id": s.id, "name": s.name, "timezone": s.timezone, "utm_epsg": s.utm_epsg,
            "retention": s.retention_policy, "area_permission": area or None, "power": st.get("power"),
            "activated_at": s.activated_at, "missing": _missing(s)}


def _missing(s: Site) -> list[str]:
    """What still stops the site going live (T-PRV-2, T-SITE-12, D58)."""
    out = []
    if not s.retention_policy or any(k not in s.retention_policy for k in RETENTION):
        out.append("How long to keep evidence and positions")
    area = (s.settings or {}).get("area_permission") or {}
    if not area.get("ref") or not area.get("valid_until") or datetime.fromisoformat(area["valid_until"]) <= _now():
        out.append("A valid permission to fly drones here")
    return out


@router.get("/admin/sites")
def list_sites(db: Session = Depends(get_session), _: Principal = Depends(ADMIN_READ)):
    return [_site_out(s) for s in db.scalars(select(Site).order_by(Site.name)).all()]


@router.post("/admin/sites", status_code=201)
def create_site(body: SiteIn, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    s = Site(name=body.name, timezone=body.timezone, utm_epsg=body.utm_epsg, settings={})
    db.add(s)
    db.flush()
    _audit(db, p, "site.create", "site", s.id, s.id)
    db.commit()
    return _site_out(s)


def _site(db: Session, site_id: uuid.UUID) -> Site:
    s = db.get(Site, site_id)
    if s is None:
        raise problem(404, "not_found", "Site not found")
    return s


@router.patch("/admin/sites/{site_id}")
def patch_site(site_id: uuid.UUID, body: SitePatch, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    s = _site(db, site_id)
    st = dict(s.settings or {})
    if body.name:
        s.name = body.name
    if body.area_permission_ref is not None or body.area_permission_valid_until is not None:
        area = dict(st.get("area_permission") or {})
        if body.area_permission_ref is not None:
            area["ref"] = body.area_permission_ref.strip()
        if body.area_permission_valid_until is not None:
            area["valid_until"] = body.area_permission_valid_until.isoformat()
        st["area_permission"] = area
    if body.power is not None:
        st["power"] = body.power.strip() or None
    s.settings = st
    _audit(db, p, "site.update", "site", s.id, s.id, body.model_dump(exclude_none=True, mode="json"))
    db.commit()
    return _site_out(s)


@router.put("/admin/sites/{site_id}/retention")
def put_retention(site_id: uuid.UUID, body: Retention, db: Session = Depends(get_session),
                  p: Principal = Depends(ADMIN)):
    """How long evidence, raw video and positions are kept (T-PRV-2: no product defaults; a contract decision)."""
    s = _site(db, site_id)
    if body.incident_evidence_days < body.routine_evidence_days:
        raise problem(422, "validation_failed", "Incident evidence must be kept at least as long as routine evidence")
    s.retention_policy = body.model_dump(exclude_none=True)
    _audit(db, p, "site.retention", "site", s.id, s.id, s.retention_policy)
    db.commit()
    return _site_out(s)


@router.post("/admin/sites/{site_id}/activate")
def activate(site_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    """Refused until retention and a valid permission to fly are recorded (T-SITE-12, T-PRV-2)."""
    s = _site(db, site_id)
    missing = _missing(s)
    if missing:
        raise problem(409, "not_ready", "The site can't go live yet", "Missing: " + "; ".join(missing))
    s.activated_at = s.activated_at or _now()
    _audit(db, p, "site.activate", "site", s.id, s.id)
    db.commit()
    return _site_out(s)


# ------------------------------------------------------------------ people


class UserIn(Strict):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9][a-z0-9._-]+$")
    display_name: str = Field(min_length=2, max_length=80)
    kind: Literal["staff", "company", "authority"] = "staff"
    operator_account_id: uuid.UUID | None = None


class RoleIn(Strict):
    role: str
    scope_type: Literal["platform", "site", "control_point", "company", "company_site"]
    site_id: uuid.UUID | None = None
    operator_account_id: uuid.UUID | None = None
    valid_until: datetime | None = None


def _otpauth(user: User, secret: str) -> str:
    return f"otpauth://totp/Trekker%20Tracker:{quote(user.username)}?secret={secret}&issuer=Trekker%20Tracker"


def _credentials(user: User) -> dict:
    """A new temporary password and authenticator secret, shown once."""
    password = "-".join(secrets.token_urlsafe(4) for _ in range(3))
    secret = new_totp_secret()
    user.password_hash, user.totp_secret = hash_secret(password), secret
    uri = _otpauth(user, secret)
    return {"username": user.username, "password": password, "totp_secret": secret, "otpauth": uri,
            "qr_image": segno.make(uri, error="m").svg_data_uri(scale=4, border=2)}


def _user_out(db: Session, u: User) -> dict:
    roles = db.scalars(select(RoleAssignment).where(RoleAssignment.user_id == u.id)).all()
    names = {s.id: s.name for s in db.scalars(select(Site)).all()}
    accts = {a.id: a.name for a in db.scalars(select(OperatorAccount)).all()}
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "kind": u.kind,
            "disabled": u.disabled_at is not None, "locked_local": u.locked_local_at is not None,
            "has_pin": bool(u.pin_hash),
            "roles": [{"id": r.id, "role": r.role, "scope_type": r.scope_type, "site_id": r.scope_id,
                       "site": names.get(r.scope_id), "company": accts.get(r.operator_account_id),
                       "valid_until": r.valid_until} for r in roles]}


@router.get("/admin/users")
def list_users(db: Session = Depends(get_session), _: Principal = Depends(ADMIN_READ)):
    return [_user_out(db, u) for u in db.scalars(select(User).order_by(User.display_name)).all()]


@router.post("/admin/users", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise problem(409, "conflict", "That username is taken")
    if body.kind == "company" and not body.operator_account_id:
        raise problem(422, "validation_failed", "A company user needs the company")
    u = User(username=body.username, display_name=body.display_name, kind=body.kind,
             operator_account_id=body.operator_account_id)
    creds = _credentials(u)
    db.add(u)
    db.flush()
    _audit(db, p, "user.create", "user", u.id)
    db.commit()
    return {**_user_out(db, u), "credentials": creds}


def _user(db: Session, user_id: uuid.UUID) -> User:
    u = db.get(User, user_id)
    if u is None:
        raise problem(404, "not_found", "User not found")
    return u


def _end_sessions(db: Session, user_id: uuid.UUID) -> None:
    for s in db.scalars(select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))):
        s.revoked_at = _now()


@router.post("/admin/users/{user_id}/reset")
def reset_login(user_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    """New temporary password and authenticator (lost phone, forgotten password). Ends their sessions."""
    u = _user(db, user_id)
    creds = _credentials(u)
    _end_sessions(db, u.id)
    _audit(db, p, "user.reset_login", "user", u.id)
    db.commit()
    return {**_user_out(db, u), "credentials": creds}


@router.post("/admin/users/{user_id}/pin")
def new_pin(user_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    """A new 6-digit PIN for shared Checkpoint phones (T-ROLE-5), shown once."""
    u = _user(db, user_id)
    pin = f"{secrets.randbelow(10**6):06d}"
    while not valid_pin(pin):
        pin = f"{secrets.randbelow(10**6):06d}"
    u.pin_hash = hash_secret(pin)
    _audit(db, p, "user.set_pin", "user", u.id)
    db.commit()
    return {**_user_out(db, u), "pin": pin}


@router.post("/admin/users/{user_id}/disable")
def disable(user_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    """Someone leaves: no more logins, sessions end now, roles removed (doc 11 "Leaving")."""
    u = _user(db, user_id)
    if u.id == p.user_id:
        raise problem(409, "conflict", "You can't disable yourself")
    u.disabled_at = u.disabled_at or _now()
    _end_sessions(db, u.id)
    for r in db.scalars(select(RoleAssignment).where(RoleAssignment.user_id == u.id)).all():
        db.delete(r)
    _audit(db, p, "user.disable", "user", u.id)
    db.commit()
    return _user_out(db, u)


@router.post("/admin/users/{user_id}/enable")
def enable(user_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    u = _user(db, user_id)
    u.disabled_at = None
    u.locked_local_at = None
    _audit(db, p, "user.enable", "user", u.id)
    db.commit()
    return _user_out(db, u)


@router.post("/admin/users/{user_id}/roles", status_code=201)
def add_role(user_id: uuid.UUID, body: RoleIn, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    u = _user(db, user_id)
    if body.role not in ROLE_SCOPES or body.role == "break_glass":
        raise problem(422, "validation_failed", "Unknown role")
    if body.scope_type not in ROLE_SCOPES[body.role]:
        raise problem(422, "validation_failed", f"{body.role.replace('_', ' ')} can't be given at that scope",
                      "Allowed: " + ", ".join(sorted(ROLE_SCOPES[body.role])))
    if body.scope_type in ("site", "company_site") and (body.site_id is None or db.get(Site, body.site_id) is None):
        raise problem(422, "validation_failed", "Choose the site")
    if body.scope_type in ("company", "company_site") and (
            body.operator_account_id is None or db.get(OperatorAccount, body.operator_account_id) is None):
        raise problem(422, "validation_failed", "Choose the company")
    r = RoleAssignment(user_id=u.id, role=body.role, scope_type=body.scope_type,
                       scope_id=body.site_id if body.scope_type in ("site", "company_site") else None,
                       operator_account_id=body.operator_account_id, valid_until=body.valid_until, granted_by=p.user_id)
    db.add(r)
    db.flush()
    _audit(db, p, "role.assign", "user", u.id, body.site_id, {"role": body.role, "scope": body.scope_type})
    db.commit()
    return _user_out(db, u)


@router.delete("/admin/roles/{role_id}")
def remove_role(role_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    r = db.get(RoleAssignment, role_id)
    if r is None:
        raise problem(404, "not_found", "Role not found")
    u = db.get(User, r.user_id)
    _audit(db, p, "role.remove", "user", r.user_id, r.scope_id, {"role": r.role, "scope": r.scope_type})
    db.delete(r)
    db.commit()
    return _user_out(db, u)


# ------------------------------------------------------------------ trekking companies and API keys


class CompanyIn(Strict):
    name: str = Field(min_length=2, max_length=120)


class LinkIn(Strict):
    site_id: uuid.UUID


def _company_out(db: Session, a: OperatorAccount) -> dict:
    sites = db.execute(select(Site.id, Site.name).join(OperatorSite, OperatorSite.site_id == Site.id)
                       .where(OperatorSite.operator_account_id == a.id).order_by(Site.name)).all()
    keys = db.scalars(select(ApiKey).where(ApiKey.operator_account_id == a.id).order_by(ApiKey.created_at)).all()
    return {"id": a.id, "name": a.name, "status": a.status, "sites": [{"id": i, "name": n} for i, n in sites],
            "api_keys": [{"id": k.id, "prefix": f"tt_{k.prefix}_…", "created_at": k.created_at,
                          "revoked_at": k.revoked_at} for k in keys]}


@router.get("/admin/companies")
def list_companies(db: Session = Depends(get_session), _: Principal = Depends(ADMIN_READ)):
    return [_company_out(db, a) for a in db.scalars(select(OperatorAccount).order_by(OperatorAccount.name)).all()]


@router.post("/admin/companies", status_code=201)
def create_company(body: CompanyIn, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    a = OperatorAccount(name=body.name)
    db.add(a)
    db.flush()
    _audit(db, p, "account.create", "operator_account", a.id)
    db.commit()
    return _company_out(db, a)


def _company(db: Session, account_id: uuid.UUID) -> OperatorAccount:
    a = db.get(OperatorAccount, account_id)
    if a is None:
        raise problem(404, "not_found", "Company not found")
    return a


@router.post("/admin/companies/{account_id}/sites")
def link_site(account_id: uuid.UUID, body: LinkIn, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    a = _company(db, account_id)
    _site(db, body.site_id)
    if db.scalar(select(OperatorSite.site_id).where(OperatorSite.operator_account_id == a.id,
                                                    OperatorSite.site_id == body.site_id)) is None:
        db.add(OperatorSite(operator_account_id=a.id, site_id=body.site_id))
        _audit(db, p, "account.link_site", "operator_account", a.id, body.site_id)
        db.commit()
    return _company_out(db, a)


@router.post("/admin/companies/{account_id}/api-keys", status_code=201)
def issue_key(account_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    """A new booking API key, shown once (D22). Revoke a leaked one and issue another (E-BK-5)."""
    a = _company(db, account_id)
    prefix = secrets.token_hex(4)
    key = f"tt_{prefix}_{secrets.token_urlsafe(32)}"
    db.add(ApiKey(operator_account_id=a.id, prefix=prefix, key_hash=token_hash(key),
                  scopes=["registrations:write", "registrations:read"]))
    _audit(db, p, "api_key.issue", "operator_account", a.id)
    db.commit()
    return {**_company_out(db, a), "api_key": key}


@router.delete("/admin/api-keys/{key_id}")
def revoke_key(key_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(ADMIN)):
    k = db.get(ApiKey, key_id)
    if k is None:
        raise problem(404, "not_found", "Key not found")
    k.revoked_at = k.revoked_at or _now()
    _audit(db, p, "api_key.revoke", "operator_account", k.operator_account_id)
    db.commit()
    return _company_out(db, db.get(OperatorAccount, k.operator_account_id))


# ------------------------------------------------------------------ site lead: devices, agencies, duty roster


class DeviceIn(Strict):
    kind: Literal["checkpoint", "replica", "gateway"]
    label: str = Field(min_length=2, max_length=80)


def _device_out(d: DeviceEnrolment) -> dict:
    return {"id": d.id, "kind": d.kind, "label": d.label, "created_at": d.created_at, "last_seen_at": d.last_seen_at,
            "revoked_at": d.revoked_at}


@router.get("/sites/{site_id}/devices")
def list_devices(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(LEAD_READ)):
    rows = db.scalars(select(DeviceEnrolment).where(DeviceEnrolment.site_id == site_id,
                                                    DeviceEnrolment.kind.in_(["checkpoint", "replica", "gateway"]))
                      .order_by(DeviceEnrolment.revoked_at.is_not(None), DeviceEnrolment.label)).all()
    return [_device_out(d) for d in rows]


@router.post("/sites/{site_id}/devices", status_code=201)
def enrol_device(site_id: uuid.UUID, body: DeviceIn, request: Request, db: Session = Depends(get_session),
                 p: Principal = Depends(LEAD)):
    """Sets up a Checkpoint phone (or a read-only copy). The token is shown once: as a code, and for a checkpoint
    phone also as a setup link and QR code the phone's camera opens (D75)."""
    token, h = new_token()
    d = DeviceEnrolment(site_id=site_id, kind=body.kind, label=body.label, token_hash=h)
    db.add(d)
    db.flush()
    _audit(db, p, "device.enrol", "device", d.id, site_id)
    db.commit()
    out = {**_device_out(d), "token": token}
    origin = safe_origin(request.headers.get("origin")) or safe_origin(str(request.base_url))
    if body.kind == "checkpoint" and origin:
        out["setup_link"] = setup_link(origin, token)
        out["qr_image"] = qr_data_uri(out["setup_link"])
    return out


@router.post("/sites/{site_id}/devices/{device_id}/revoke")
def revoke_device(site_id: uuid.UUID, device_id: uuid.UUID, db: Session = Depends(get_session),
                  p: Principal = Depends(LEAD)):
    """A lost or broken phone (E-ID-5): it can't sync or log anyone in any more."""
    d = db.get(DeviceEnrolment, device_id)
    if d is None or d.site_id != site_id:
        raise problem(404, "not_found", "Device not found")
    d.revoked_at = d.revoked_at or _now()
    for s in db.scalars(select(AuthSession).where(AuthSession.device_id == d.id, AuthSession.revoked_at.is_(None))):
        s.revoked_at = _now()
    _audit(db, p, "device.revoke", "device", d.id, site_id)
    db.commit()
    return _device_out(d)


class AgencyIn(Strict):
    name: str = Field(min_length=2, max_length=120)
    role: Literal["forest", "police", "fire", "medical", "rescue", "other"]
    radio_channel: str | None = Field(None, max_length=40)
    phone: str | None = Field(None, max_length=30, pattern=r"^\+?[0-9 ()-]{6,30}$")
    notes: str | None = Field(None, max_length=300)


def _agency_out(a: SiteAgency) -> dict:
    return {"id": a.id, "name": a.name, "role": a.role, "radio_channel": a.radio_channel, "phone": a.phone,
            "notes": a.notes}


@router.get("/sites/{site_id}/agencies")
def list_agencies(site_id: uuid.UUID, db: Session = Depends(get_session),
                  _: Principal = Depends(require_any("site.settings", "incident.manage"))):
    return [_agency_out(a) for a in db.scalars(select(SiteAgency).where(SiteAgency.site_id == site_id)
                                               .order_by(SiteAgency.name)).all()]


@router.put("/sites/{site_id}/agencies/{agency_id}")
def put_agency(site_id: uuid.UUID, agency_id: uuid.UUID, body: AgencyIn, db: Session = Depends(get_session),
               p: Principal = Depends(LEAD)):
    """Outside agencies to hand incidents over to (D59)."""
    a = db.get(SiteAgency, agency_id)
    if a is not None and a.site_id != site_id:
        raise problem(404, "not_found", "Agency not found")
    a = a or SiteAgency(id=agency_id, site_id=site_id)
    a.name, a.role, a.radio_channel, a.phone, a.notes = body.name, body.role, body.radio_channel, body.phone, body.notes
    db.add(a)
    _audit(db, p, "site.agency", "site_agency", a.id, site_id)
    db.commit()
    return _agency_out(a)


@router.delete("/sites/{site_id}/agencies/{agency_id}")
def delete_agency(site_id: uuid.UUID, agency_id: uuid.UUID, db: Session = Depends(get_session),
                  p: Principal = Depends(LEAD)):
    a = db.get(SiteAgency, agency_id)
    if a is None or a.site_id != site_id:
        raise problem(404, "not_found", "Agency not found")
    _audit(db, p, "site.agency.remove", "site_agency", a.id, site_id)
    db.delete(a)
    db.commit()
    return {"ok": True}


class RosterIn(Strict):
    user_id: uuid.UUID
    duty: Literal["ground_team", "backup", "pilot", "control_room"]
    phone: str | None = Field(None, max_length=30, pattern=r"^\+?[0-9 ()-]{6,30}$")


def _roster(db: Session, site_id: uuid.UUID) -> list[dict]:
    rows = db.execute(select(DutyRoster, User.display_name).join(User, User.id == DutyRoster.user_id)
                      .where(DutyRoster.site_id == site_id, DutyRoster.ends_at.is_(None))
                      .order_by(DutyRoster.duty, User.display_name)).all()
    return [{"id": r.id, "user_id": r.user_id, "name": n, "duty": r.duty, "phone": r.phone, "since": r.starts_at}
            for r, n in rows]


@router.get("/sites/{site_id}/roster")
def get_roster(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(LEAD_READ)):
    """Who is on duty now, and the site's staff who could be (people with a role here)."""
    staff = db.execute(select(User.id, User.display_name).join(RoleAssignment, RoleAssignment.user_id == User.id)
                       .where(RoleAssignment.scope_id == site_id, User.disabled_at.is_(None), User.kind == "staff")
                       .distinct().order_by(User.display_name)).all()
    return {"on_duty": _roster(db, site_id), "staff": [{"id": i, "name": n} for i, n in staff]}


@router.post("/sites/{site_id}/roster", status_code=201)
def add_duty(site_id: uuid.UUID, body: RosterIn, db: Session = Depends(get_session), p: Principal = Depends(LEAD)):
    """Puts someone on duty. The backup is who gets paged for unacknowledged alerts (D32); phones get SMS (D16)."""
    if db.scalar(select(RoleAssignment.id).where(RoleAssignment.user_id == body.user_id,
                                                 RoleAssignment.scope_id == site_id)) is None:
        raise problem(422, "validation_failed", "That person has no role at this site")
    db.add(DutyRoster(site_id=site_id, user_id=body.user_id, duty=body.duty, phone=body.phone, starts_at=_now()))
    _audit(db, p, "roster.add", "user", body.user_id, site_id, {"duty": body.duty})
    db.commit()
    return _roster(db, site_id)


@router.post("/sites/{site_id}/roster/{entry_id}/end")
def end_duty(site_id: uuid.UUID, entry_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(LEAD)):
    r = db.get(DutyRoster, entry_id)
    if r is None or r.site_id != site_id:
        raise problem(404, "not_found", "Not on the roster")
    r.ends_at = r.ends_at or _now()
    _audit(db, p, "roster.end", "user", r.user_id, site_id, {"duty": r.duty})
    db.commit()
    return _roster(db, site_id)

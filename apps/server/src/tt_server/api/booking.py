"""Booking (partner) API /api/v1 (docs/api/01-booking-api.md, OpenAPI file, D12, D22, D38, D60)."""
import hashlib
import json
import re
import threading
import time
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.security import token_hash
from ..config import get_settings
from ..db import get_session
from ..models.people import Registration, Trek, TrekGroup
from ..models.platform import ApiKey, IdempotencyRecord, OperatorSite, Site
from ..models.site_config import Route
from ..outbox import emit
from ..pii import screen
from .deps import problem
from .treks import create_trek, published_route

router = APIRouter(prefix="/api/v1", tags=["booking API"])

_REF = r"^[A-Za-z0-9._:-]{1,64}$"
_TIME = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class GroupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str | None = Field(None, max_length=32, pattern=r"^[A-Za-z0-9 ._-]+$")
    size: int = Field(ge=1, le=100)


class RegistrationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    booking_ref: str = Field(pattern=_REF)
    site_id: uuid.UUID
    route_id: uuid.UUID
    trek_date: date
    start_time: str = Field(pattern=_TIME)
    participant_count: int = Field(ge=1, le=500)
    minors_present: bool
    guardian_consent_confirmed: bool | None = None
    groups: list[GroupIn] | None = Field(None, max_length=100)


class Partner:
    def __init__(self, key: ApiKey):
        self.key = key
        self.account_id = key.operator_account_id


class _Buckets:
    """Token bucket per API key, in this process (T-REG-3). A partner flooding the API gets 429 and Retry-After."""

    def __init__(self) -> None:
        self.state: dict[str, tuple[float, float]] = {}
        self.lock = threading.Lock()

    def take(self, key: str, per_minute: int) -> float:
        """0 if allowed, else the seconds to wait."""
        now = time.monotonic()
        rate = per_minute / 60
        with self.lock:
            tokens, at = self.state.get(key, (float(per_minute), now))
            tokens = min(float(per_minute), tokens + (now - at) * rate)
            if tokens >= 1:
                self.state[key] = (tokens - 1, now)
                return 0.0
            self.state[key] = (tokens, now)
            return (1 - tokens) / rate


BUCKETS = _Buckets()


def partner(authorization: str = Header(""), db: Session = Depends(get_session)) -> Partner:
    token = authorization.removeprefix("Bearer ").strip()
    m = re.match(r"^tt_([a-z0-9]{8})_", token)
    if not m:
        raise problem(401, "unauthenticated", "Send your API key as: Authorization: Bearer <key>")
    key = db.scalars(select(ApiKey).where(ApiKey.prefix == m.group(1), ApiKey.revoked_at.is_(None))).first()
    if key is None or key.key_hash != token_hash(token):
        raise problem(401, "unauthenticated", "Unknown or revoked API key")
    wait = BUCKETS.take(key.prefix, get_settings().api_key_per_minute)
    if wait:
        raise problem(429, "rate_limited", "Too many requests for this API key",
                      f"Send at most {get_settings().api_key_per_minute} requests a minute.",
                      headers={"Retry-After": str(max(1, round(wait)))})
    return Partner(key)


def _allowed_account_site(db: Session, account_id: uuid.UUID, site_id: uuid.UUID) -> bool:
    return db.scalar(select(OperatorSite.site_id).where(OperatorSite.operator_account_id == account_id,
                                                        OperatorSite.site_id == site_id)) is not None


def _allowed_site(db: Session, p: Partner, site_id: uuid.UUID) -> bool:
    return db.scalars(select(OperatorSite).where(OperatorSite.operator_account_id == p.account_id,
                                                 OperatorSite.site_id == site_id)).first() is not None


def _problem_response(status: int, code: str, title: str, errors: list[dict] | None = None) -> JSONResponse:
    body = {"type": f"https://docs.trekkertracker.example/errors/{code}", "title": title, "status": status,
            "code": code}
    if errors:
        body["errors"] = errors
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


def _validation_errors(e: ValidationError) -> list[dict]:
    out = []
    for err in e.errors():
        field = ".".join(str(x) for x in err["loc"])
        code = "unknown_field" if err["type"] == "extra_forbidden" else (
            "required" if err["type"] == "missing" else "invalid_format")
        msg = "Field not allowed" if code == "unknown_field" else err["msg"]
        out.append({"field": field, "code": code, "message": msg})
    return out


def _with_idempotency(db: Session, caller: str, key: str | None, raw: bytes, run) -> JSONResponse:
    if not key or not (8 <= len(key) <= 128):
        return _problem_response(400, "bad_request", "Idempotency-Key header (8–128 characters) is required")
    h = hashlib.sha256(raw).hexdigest()
    rec = db.scalars(select(IdempotencyRecord).where(IdempotencyRecord.caller == caller,
                                                     IdempotencyRecord.key == key)).first()
    if rec:
        if rec.request_hash != h:
            return _problem_response(409, "idempotency_mismatch", "This Idempotency-Key was used with a different body")
        return JSONResponse(rec.body, status_code=rec.status_code,
                            media_type="application/problem+json" if rec.status_code >= 400 else "application/json")
    status, body = run()
    if status >= 400:
        body = {**body, "status": status}
    db.add(IdempotencyRecord(caller=caller, key=key, request_hash=h, status_code=status, body=body))
    db.commit()
    return JSONResponse(body, status_code=status,
                        media_type="application/problem+json" if status >= 400 else "application/json")


def _reg_out(db: Session, r: Registration) -> dict:
    t = db.get(Trek, r.trek_id)
    route = db.get(Route, t.route_id)
    groups = db.scalars(select(TrekGroup).where(TrekGroup.registration_id == r.id)).all()
    checked_in = db.scalar(_count_scans(r.id, "check_in")) or 0
    checked_out = db.scalar(_count_scans(r.id, "check_out")) or 0
    return json.loads(json.dumps({
        "registration_id": r.id, "booking_ref": r.booking_ref, "site_id": r.site_id, "route_id": route.stable_id,
        "trek_id": r.trek_id, "trek_date": t.start_date, "start_time": t.start_time.strftime("%H:%M"),
        "participant_count": r.participant_count, "minors_present": r.minors_present,
        "guardian_consent_confirmed": r.guardian_consent_confirmed,
        "groups": [{"label": g.partner_label, "size": g.expected_size} for g in groups],
        "status": r.status, "cancellation": r.cancellation, "checked_in_count": checked_in,
        "checked_out_count": checked_out, "created_at": r.created_at, "updated_at": r.updated_at,
    }, default=str))


def _count_scans(registration_id: uuid.UUID, kind: str):
    from ..models.people import ScanEvent, Trekker

    return (select(func.count(func.distinct(ScanEvent.trekker_id)))
            .join(Trekker, Trekker.id == ScanEvent.trekker_id)
            .join(TrekGroup, TrekGroup.id == Trekker.group_id)
            .where(TrekGroup.registration_id == registration_id, ScanEvent.kind == kind,
                   Trekker.role == "trekker"))


@router.get("/sites")
def list_sites(p: Partner = Depends(partner), db: Session = Depends(get_session)):
    sites = db.scalars(select(Site).join(OperatorSite, OperatorSite.site_id == Site.id)
                       .where(OperatorSite.operator_account_id == p.account_id)).all()
    return {"items": [{"site_id": s.id, "name": s.name, "timezone": s.timezone} for s in sites]}


@router.get("/sites/{site_id}/routes")
def list_routes(site_id: uuid.UUID, p: Partner = Depends(partner), db: Session = Depends(get_session)):
    if not _allowed_site(db, p, site_id):
        raise problem(403, "site_scope", "You can't book this site")
    from ..models.site_config import ConfigVersion

    routes = db.scalars(select(Route).join(ConfigVersion, ConfigVersion.id == Route.config_version_id)
                        .where(Route.site_id == site_id, ConfigVersion.status == "published")).all()
    return {"items": [{"route_id": r.stable_id, "name": r.name} for r in routes]}


@router.post("/registrations")
async def upsert_registration(request: Request, idempotency_key: str | None = Header(None),
                              p: Partner = Depends(partner), db: Session = Depends(get_session)):
    raw = await request.body()

    def run() -> tuple[int, dict]:
        try:
            body = RegistrationIn.model_validate_json(raw)
        except ValidationError as e:
            return 422, _problem_body("validation_failed", "Validation failed", _validation_errors(e))
        return apply_registration(db, p.account_id, body, "api")

    return _with_idempotency(db, f"partner:{p.account_id}", idempotency_key, raw, run)


def apply_registration(db: Session, account_id: uuid.UUID, body: RegistrationIn, source: str) -> tuple[int, dict]:
    """Creates or updates one booking: the same checks for the API and for CSV or permit-portal imports (D48)."""
    errors = []
    for field, value in [("booking_ref", body.booking_ref)] + [
            (f"groups[{i}].label", g.label) for i, g in enumerate(body.groups or []) if g.label]:
        reason = screen(value)
        if reason:
            errors.append({"field": field, "code": "pii_detected", "message": reason})
    if body.minors_present and body.guardian_consent_confirmed is not True:
        errors.append({"field": "guardian_consent_confirmed", "code": "consent_required",
                       "message": "Confirm parental consent was collected when minors are present"})
    if body.groups and sum(g.size for g in body.groups) != body.participant_count:
        errors.append({"field": "groups", "code": "sum_mismatch",
                       "message": "Group sizes must add up to participant_count"})
    if errors:
        screened = [e for e in errors if e["code"] == "pii_detected"]
        if screened:
            audit.record(db, action="booking.pii_rejected", actor_kind="partner", actor_id=str(account_id),
                         payload={"fields": [e["field"] for e in screened]})
        return 422, _problem_body("validation_failed", "Validation failed", errors)
    if not _allowed_account_site(db, account_id, body.site_id):
        return 403, _problem_body("site_scope", "You can't book this site")
    route = published_route(db, body.site_id, body.route_id)
    if route is None:
        return 422, _problem_body("unknown_route", "No published route with that route_id at this site")
    hh, mm = map(int, body.start_time.split(":"))
    from datetime import time as _time

    st = _time(hh, mm)
    trek = db.scalars(select(Trek).join(Route, Route.id == Trek.route_id)
                      .where(Trek.site_id == body.site_id, Route.stable_id == body.route_id,
                             Trek.start_date == body.trek_date, Trek.start_time == st)).first()
    site = db.get(Site, body.site_id)
    if trek is None:
        if not (site.settings or {}).get("allow_auto_create_trek"):
            return 422, _problem_body("unknown_trek", "No trek is scheduled for that route, date and time")
        trek = create_trek(db, body.site_id, route, body.trek_date, st,
                           int((site.settings or {}).get("default_trek_duration_min", 480)))
    reg = db.scalars(select(Registration).where(Registration.operator_account_id == account_id,
                                                Registration.booking_ref == body.booking_ref)).first()
    created = reg is None
    if reg is not None and reg.status != "booked" and reg.participant_count != body.participant_count:
        return 409, _problem_body("already_checked_in", "This booking has started; counts can't change now")
    if created:
        reg = Registration(site_id=body.site_id, operator_account_id=account_id, booking_ref=body.booking_ref,
                           trek_id=trek.id, participant_count=body.participant_count, source=source,
                           minors_present=body.minors_present,
                           guardian_consent_confirmed=bool(body.guardian_consent_confirmed))
        db.add(reg)
    else:
        reg.trek_id, reg.participant_count = trek.id, body.participant_count
        reg.minors_present = body.minors_present
        reg.guardian_consent_confirmed = bool(body.guardian_consent_confirmed)
        reg.updated_at = datetime.now(reg.updated_at.tzinfo)
    db.flush()
    if body.groups and reg.status == "booked":
        _replace_planned_groups(db, reg, trek, body.groups)
    emit(db, reg)
    return (201 if created else 200), _reg_out(db, reg)


def _replace_planned_groups(db: Session, reg: Registration, trek: Trek, groups: list[GroupIn]) -> None:
    from ..codes import next_group_code

    existing = db.scalars(select(TrekGroup).where(TrekGroup.registration_id == reg.id)).all()
    for g in existing:
        db.delete(g)
    db.flush()
    for g in groups:
        tg = TrekGroup(site_id=reg.site_id, trek_id=trek.id, registration_id=reg.id, code=next_group_code(db, trek.id),
                       partner_label=g.label, expected_size=g.size)
        db.add(tg)
        db.flush()
        emit(db, tg)


def _problem_body(code: str, title: str, errors: list[dict] | None = None) -> dict:
    body = {"type": f"https://docs.trekkertracker.example/errors/{code}", "title": title, "code": code}
    if errors:
        body["errors"] = errors
    return body


@router.get("/registrations/{booking_ref}")
def get_registration(booking_ref: str, p: Partner = Depends(partner), db: Session = Depends(get_session)):
    reg = db.scalars(select(Registration).where(Registration.operator_account_id == p.account_id,
                                                Registration.booking_ref == booking_ref)).first()
    if reg is None:
        raise problem(404, "not_found", "No booking with that reference")
    return _reg_out(db, reg)


@router.post("/registrations/{booking_ref}/cancel")
async def cancel_registration(booking_ref: str, request: Request, idempotency_key: str | None = Header(None),
                              p: Partner = Depends(partner), db: Session = Depends(get_session)):
    raw = await request.body() or booking_ref.encode()

    def run() -> tuple[int, dict]:
        reg = db.scalars(select(Registration).where(Registration.operator_account_id == p.account_id,
                                                    Registration.booking_ref == booking_ref)).first()
        if reg is None:
            return 404, _problem_body("not_found", "No booking with that reference")
        if reg.status == "booked":
            reg.status = "cancelled"
        else:
            reg.cancellation = "pending_reconciliation"  # E-BK-3: check-in stands
        emit(db, reg)
        return 200, _reg_out(db, reg)

    return _with_idempotency(db, f"partner:{p.account_id}", idempotency_key, raw, run)

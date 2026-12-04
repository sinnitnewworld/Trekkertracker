"""Check-in, checkpoint scans, check-out (App API §2.4–2.5, D28, D38, D43, D47, D48, T-ROLE-6).

Batches are idempotent by client-generated IDs, so the Checkpoint App can retry after being offline.
"""
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal, load_principal
from ..auth.security import new_token, token_hash, verify_secret
from ..codes import next_group_code, next_trekker_code
from ..db import get_session
from ..models.people import (Credential, Device, Registration, ScanEvent, Trek, TrekGroup, Trekker)
from ..models.platform import AuthSession, Site, User
from ..models.site_config import Checkpoint, RoutePoint
from ..outbox import emit
from ..sync.capture import update_where
from .deps import problem, require_any
from .operations import clock_ok

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["check-in"])
CHECKIN = require_any("checkin.all", "checkin.own_company")
STAFF_ROLES = {"guide", "porter", "cook", "handler"}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewRegistration(Strict):
    id: uuid.UUID
    trek_id: uuid.UUID
    participant_count: int = Field(ge=1, le=500)
    minors_present: bool
    guardian_consent_confirmed: bool = False
    operator_account_id: uuid.UUID | None = None


class GroupIn(Strict):
    id: uuid.UUID
    registration_id: uuid.UUID
    size: int = Field(ge=1, le=500)
    partner_label: str | None = Field(None, max_length=32)


class TrekkerIn(Strict):
    id: uuid.UUID
    group_id: uuid.UUID
    role: Literal["trekker", "guide", "porter", "cook", "handler"] = "trekker"


class CredentialIn(Strict):
    id: uuid.UUID
    trekker_id: uuid.UUID
    kind: Literal["qr", "nfc"]
    token: str = Field(min_length=16, max_length=64)


class CheckInScan(Strict):
    id: uuid.UUID
    trekker_id: uuid.UUID
    point_id: uuid.UUID
    credential_kind: Literal["qr", "nfc", "manual"] = "qr"
    scanned_at: datetime


class DeviceBindingIn(Strict):
    """A wearable carried by a trekker or the group (T-DEV-2). Codes only, nothing personal."""
    id: uuid.UUID
    adapter: str = Field("generic-json", max_length=40)
    external_id: str = Field(min_length=1, max_length=80)
    trekker_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None


class CheckinBatch(Strict):
    onsite_registrations: list[NewRegistration] = []
    provisional_registrations: list[NewRegistration] = []
    groups: list[GroupIn] = []
    trekkers: list[TrekkerIn] = []
    credentials: list[CredentialIn] = []
    scans: list[CheckInScan] = []
    device_bindings: list[DeviceBindingIn] = []
    override_token: str | None = None


class SupervisorIn(Strict):
    username: str
    pin: str


class ScanIn(Strict):
    id: uuid.UUID
    credential_token: str | None = None
    trekker_short_code: str | None = None
    kind: Literal["checkpoint", "camp_in", "camp_out"] = "checkpoint"
    checkpoint_id: uuid.UUID | None = None
    point_id: uuid.UUID | None = None
    credential_kind: Literal["qr", "nfc", "manual"] = "qr"
    scanned_at: datetime


class ScanBatch(Strict):
    scans: list[ScanIn]


class CheckoutIn(Strict):
    id: uuid.UUID
    credential_token: str | None = None
    trekker_short_code: str | None = None
    point_id: uuid.UUID
    credential_kind: Literal["qr", "nfc", "manual"] = "qr"
    scanned_at: datetime


class CheckoutBatch(Strict):
    scans: list[CheckoutIn]


def _company_ok(p: Principal, site_id: uuid.UUID, reg: Registration) -> bool:
    """Company guides act only on their own company's bookings (T-ROLE-6)."""
    if p.can("checkin.all", site_id):
        return True
    return reg.operator_account_id is not None and reg.operator_account_id in p.operator_account_ids()


# ------------------------------------------------------------------ supervisor override (D28)


@router.post("/session/supervisor-check")
def supervisor_check(site_id: uuid.UUID, body: SupervisorIn, db: Session = Depends(get_session),
                     _: Principal = Depends(CHECKIN)):
    sup = db.scalars(select(User).where(User.username == body.username)).first()
    if sup is None or not verify_secret(sup.pin_hash, body.pin) or not load_principal(db, sup).can(
            "checkin.override.approve", site_id):
        raise problem(403, "forbidden", "Supervisor PIN not accepted")
    token, h = new_token()
    db.add(AuthSession(user_id=sup.id, token_hash=h, method="override",
                       expires_at=datetime.now(UTC) + timedelta(minutes=10)))
    audit.record(db, action="checkin.override_token", actor_kind="user", actor_id=str(sup.id), site_id=site_id)
    db.commit()
    return {"override_token": token, "expires_in_s": 600}


def _override_ok(db: Session, site_id: uuid.UUID, token: str | None) -> uuid.UUID | None:
    if not token:
        return None
    s = db.scalars(select(AuthSession).where(AuthSession.token_hash == token_hash(token),
                                             AuthSession.method == "override")).first()
    if s is None or s.expires_at <= datetime.now(UTC) or s.revoked_at is not None:
        return None
    return s.user_id


# ------------------------------------------------------------------ check-in batch


@router.post("/checkin/batch")
def checkin_batch(site_id: uuid.UUID, body: CheckinBatch, db: Session = Depends(get_session),
                  p: Principal = Depends(CHECKIN)):
    accepted: list[str] = []
    rejected: list[dict] = []
    codes: dict[str, str] = {}

    def reject(id_: uuid.UUID, code: str):
        rejected.append({"id": str(id_), "code": code})

    # Registrations made on site: walk-ins (D48) and provisional (D38).
    for kind, items in (("onsite", body.onsite_registrations), ("provisional", body.provisional_registrations)):
        for r in items:
            if db.get(Registration, r.id):
                accepted.append(str(r.id))
                continue
            trek = db.get(Trek, r.trek_id)
            if trek is None or trek.site_id != site_id:
                reject(r.id, "unknown_trek")
                continue
            if r.minors_present and not r.guardian_consent_confirmed:
                reject(r.id, "consent_required")
                continue
            account = r.operator_account_id
            if not p.can("checkin.all", site_id):
                if account not in p.operator_account_ids():
                    reject(r.id, "not_your_group")
                    continue
            reg = Registration(id=r.id, site_id=site_id, operator_account_id=account, booking_ref=None,
                               trek_id=r.trek_id, participant_count=r.participant_count, source="onsite",
                               provisional=(kind == "provisional"), minors_present=r.minors_present,
                               guardian_consent_confirmed=r.guardian_consent_confirmed)
            db.add(reg)
            db.flush()
            emit(db, reg)
            accepted.append(str(r.id))

    for g in body.groups:
        existing = db.get(TrekGroup, g.id)
        if existing:
            codes[str(g.id)] = existing.code
            accepted.append(str(g.id))
            continue
        reg = db.get(Registration, g.registration_id)
        if reg is None or reg.site_id != site_id:
            reject(g.id, "unknown_registration")
            continue
        if not _company_ok(p, site_id, reg):
            reject(g.id, "not_your_group")
            continue
        tg = TrekGroup(id=g.id, site_id=site_id, trek_id=reg.trek_id, registration_id=reg.id,
                       code=next_group_code(db, reg.trek_id), partner_label=g.partner_label, expected_size=g.size)
        db.add(tg)
        db.flush()
        emit(db, tg)
        codes[str(g.id)] = tg.code
        accepted.append(str(g.id))

    override_by = _override_ok(db, site_id, body.override_token)
    for t in body.trekkers:
        if db.get(Trekker, t.id):
            accepted.append(str(t.id))
            continue
        grp = db.get(TrekGroup, t.group_id)
        if grp is None or grp.site_id != site_id:
            reject(t.id, "unknown_group")
            continue
        reg = db.get(Registration, grp.registration_id)
        if not _company_ok(p, site_id, reg):
            reject(t.id, "not_your_group")
            continue
        if t.role == "trekker":
            booked = reg.participant_count
            have = db.scalar(select(func.count()).select_from(Trekker).join(TrekGroup, TrekGroup.id == Trekker.group_id)
                             .where(TrekGroup.registration_id == reg.id, Trekker.role == "trekker")) or 0
            if have >= booked:
                if override_by is None:
                    reject(t.id, "override_required")
                    continue
                reg.override_extra_count += 1
                audit.record(db, action="checkin.override", actor_kind="user", actor_id=str(override_by),
                             site_id=site_id, entity="registration", entity_id=str(reg.id))
        tk = Trekker(id=t.id, site_id=site_id, group_id=grp.id, short_code=next_trekker_code(db, site_id), role=t.role)
        db.add(tk)
        db.flush()
        emit(db, tk)
        accepted.append(str(t.id))

    for c in body.credentials:
        if db.get(Credential, c.id):
            accepted.append(str(c.id))
            continue
        tk = db.get(Trekker, c.trekker_id)
        if tk is None or tk.site_id != site_id:
            reject(c.id, "unknown_trekker")
            continue
        if db.scalars(select(Credential).where(Credential.token == c.token)).first():
            reject(c.id, "token_in_use")
            continue
        db.add(Credential(id=c.id, trekker_id=tk.id, kind=c.kind, token=c.token))
        accepted.append(str(c.id))

    for s in body.scans:
        if db.get(ScanEvent, s.id):
            accepted.append(str(s.id))
            continue
        tk = db.get(Trekker, s.trekker_id)
        pt = db.get(RoutePoint, s.point_id)
        if tk is None or tk.site_id != site_id:
            reject(s.id, "unknown_trekker")
            continue
        if pt is None or pt.kind != "entry":
            reject(s.id, "not_an_entry_point")
            continue
        trek = db.get(Trek, db.get(TrekGroup, tk.group_id).trek_id)
        if trek.status == "planned" and not clock_ok(db.get(Site, site_id)):
            reject(s.id, "clock_unchecked")  # T-EDGE-8: a trek can't start on an unchecked clock
            continue
        if trek.status == "planned":
            trek.status = "running"
        ev = ScanEvent(id=s.id, site_id=site_id, trekker_id=tk.id, kind="check_in", point_id=pt.id,
                       credential_kind=s.credential_kind, scanned_at=s.scanned_at)
        db.add(ev)
        tk.status = "checked_in"
        reg = db.get(Registration, db.get(TrekGroup, tk.group_id).registration_id)
        if reg.status == "booked":
            reg.status = "checked_in"
        emit(db, ev)
        accepted.append(str(s.id))

    from fastapi import HTTPException  # noqa: PLC0415

    from .devices import bind_device  # noqa: PLC0415

    for b in body.device_bindings:
        try:
            with db.begin_nested():
                bind_device(db, p, site_id, b.adapter, b.external_id, b.trekker_id, b.group_id, b.id)
            accepted.append(str(b.id))
        except HTTPException as e:
            reject(b.id, e.detail.get("code", "error") if isinstance(e.detail, dict) else "error")

    db.commit()
    return {"accepted": accepted, "rejected": rejected, "assigned_group_codes": codes}


# ------------------------------------------------------------------ replacement wristband (E-ID-3)


class ReplaceIn(Strict):
    id: uuid.UUID
    short_code: str = Field(min_length=2, max_length=16)
    kind: Literal["qr", "nfc"] = "qr"
    token: str = Field(min_length=16, max_length=64)


@router.post("/credentials/replace")
def replace_credential(site_id: uuid.UUID, body: ReplaceIn, db: Session = Depends(get_session),
                       p: Principal = Depends(CHECKIN)):
    """A lost or damaged wristband: the guide finds the person by short code, gives a new band, the old one stops
    working. Safe to send again (offline outbox)."""
    if db.get(Credential, body.id):
        return {"replaced": True, "short_code": body.short_code}
    tk = db.scalars(select(Trekker).where(Trekker.site_id == site_id, Trekker.short_code == body.short_code)).first()
    if tk is None or tk.status == "checked_out":
        raise problem(404, "not_found", "No one on the trail with that code")
    if not _company_ok(p, site_id, db.get(Registration, db.get(TrekGroup, tk.group_id).registration_id)):
        raise problem(403, "forbidden", "Not your company's group")
    if db.scalars(select(Credential).where(Credential.token == body.token)).first():
        raise problem(409, "token_in_use", "That wristband is already in use")
    now = datetime.now(UTC)
    old = update_where(db, Credential, Credential.trekker_id == tk.id, Credential.revoked_at.is_(None), revoked_at=now)
    db.add(Credential(id=body.id, trekker_id=tk.id, kind=body.kind, token=body.token))
    audit.record(db, action="credential.replace", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trekker", entity_id=str(tk.id))
    db.commit()
    return {"replaced": True, "short_code": tk.short_code, "revoked": len(old)}


# ------------------------------------------------------------------ scans on the trail and at camps


def _resolve(db: Session, site_id: uuid.UUID, token: str | None, short_code: str | None) -> tuple[Trekker | None, str]:
    if token:
        cred = db.scalars(select(Credential).where(Credential.token == token)).first()
        if cred is None:
            return None, "unknown_credential"
        if cred.revoked_at is not None:
            return None, "credential_expired"
        tk = db.get(Trekker, cred.trekker_id)
    elif short_code:
        tk = db.scalars(select(Trekker).where(Trekker.site_id == site_id, Trekker.short_code == short_code)).first()
    else:
        return None, "no_identifier"
    if tk is None or tk.site_id != site_id:
        return None, "unknown_trekker"
    return tk, ""


@router.post("/checkpoint/batch")
def checkpoint_batch(site_id: uuid.UUID, body: ScanBatch, db: Session = Depends(get_session),
                     p: Principal = Depends(CHECKIN)):
    accepted, rejected, merged = [], [], []
    for s in body.scans:
        if db.get(ScanEvent, s.id):
            accepted.append(str(s.id))
            continue
        tk, err = _resolve(db, site_id, s.credential_token, s.trekker_short_code)
        if tk is None:
            rejected.append({"id": str(s.id), "code": err})
            continue
        reg = db.get(Registration, db.get(TrekGroup, tk.group_id).registration_id)
        if not _company_ok(p, site_id, reg):
            rejected.append({"id": str(s.id), "code": "not_your_group"})
            continue
        if s.kind == "checkpoint" and (s.checkpoint_id is None or db.get(Checkpoint, s.checkpoint_id) is None):
            rejected.append({"id": str(s.id), "code": "unknown_checkpoint"})
            continue
        if s.kind in {"camp_in", "camp_out"}:
            pt = db.get(RoutePoint, s.point_id) if s.point_id else None
            if pt is None or pt.kind != "camp":
                rejected.append({"id": str(s.id), "code": "not_a_camp"})
                continue
        # Merge duplicate scans of the same person at the same place within 60 s (T-ID-3).
        dup = db.scalars(select(ScanEvent).where(
            ScanEvent.trekker_id == tk.id, ScanEvent.kind == s.kind,
            ScanEvent.checkpoint_id == s.checkpoint_id if s.checkpoint_id else ScanEvent.point_id == s.point_id,
            ScanEvent.scanned_at.between(s.scanned_at - timedelta(seconds=60), s.scanned_at + timedelta(seconds=60))
        )).first()
        if dup:
            merged.append(str(s.id))
            continue
        ev = ScanEvent(id=s.id, site_id=site_id, trekker_id=tk.id, kind=s.kind, checkpoint_id=s.checkpoint_id,
                       point_id=s.point_id, credential_kind=s.credential_kind, scanned_at=s.scanned_at)
        db.add(ev)
        if tk.status == "checked_in":
            tk.status = "on_trail"
        if s.kind == "camp_in":
            tk.status = "at_camp"
        elif s.kind == "camp_out":
            tk.status = "on_trail"
        if reg.status == "checked_in":
            reg.status = "on_trail"
        emit(db, ev)
        accepted.append(str(s.id))
    db.commit()
    return {"accepted": accepted, "merged": merged, "rejected": rejected}


@router.post("/checkin/checkout/batch")
def checkout_batch(site_id: uuid.UUID, body: CheckoutBatch, db: Session = Depends(get_session),
                   p: Principal = Depends(CHECKIN)):
    accepted, rejected = [], []
    now = datetime.now(UTC)
    for s in body.scans:
        if db.get(ScanEvent, s.id):
            accepted.append(str(s.id))
            continue
        tk, err = _resolve(db, site_id, s.credential_token, s.trekker_short_code)
        if tk is None:
            rejected.append({"id": str(s.id), "code": err})
            continue
        pt = db.get(RoutePoint, s.point_id)
        if pt is None or pt.kind != "exit":
            rejected.append({"id": str(s.id), "code": "not_an_exit_point"})
            continue
        grp = db.get(TrekGroup, tk.group_id)
        reg = db.get(Registration, grp.registration_id)
        if not _company_ok(p, site_id, reg):
            rejected.append({"id": str(s.id), "code": "not_your_group"})
            continue
        ev = ScanEvent(id=s.id, site_id=site_id, trekker_id=tk.id, kind="check_out", point_id=pt.id,
                       credential_kind=s.credential_kind, scanned_at=s.scanned_at)
        db.add(ev)
        tk.status = "checked_out"
        update_where(db, Credential, Credential.trekker_id == tk.id, Credential.revoked_at.is_(None), revoked_at=now)
        update_where(db, Device, Device.bound_trekker_id == tk.id, Device.unbound_at.is_(None), unbound_at=now)
        emit(db, ev)
        db.flush()
        remaining = db.scalar(select(func.count()).select_from(Trekker).join(TrekGroup, TrekGroup.id == Trekker.group_id)
                              .where(TrekGroup.registration_id == reg.id, Trekker.status != "checked_out")) or 0
        if remaining == 0:
            reg.status = "checked_out"
            # Group wearables come back when the last person of the booking is out.
            groups = select(TrekGroup.id).where(TrekGroup.registration_id == reg.id)
            update_where(db, Device, Device.bound_group_id.in_(groups), Device.unbound_at.is_(None), unbound_at=now)
        accepted.append(str(s.id))
    db.commit()
    return {"accepted": accepted, "rejected": rejected}

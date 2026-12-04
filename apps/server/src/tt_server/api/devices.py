"""Wearable device gateway (TRD T-DEV-1..4, API doc 04 §4.1).

The wearable isn't chosen yet (O2), so readings arrive through an adapter. This file has the `generic-json` adapter
over HTTP; a vendor adapter is one more parse function. MQTT is not built (it needs the broker and the chosen
gateway, so it waits for O2).

Gateways authenticate with a token from Setup → Checkpoint phones and gateways (kind `gateway`). A reading from a
bound device becomes a position of that trekker or group; one from an unbound device is kept 24 h, then deleted.
"""
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..auth.principal import Principal
from ..auth.security import token_hash
from ..db import get_session
from ..models.people import Device, PositionFix, Trekker, TrekGroup, UnboundReading
from ..models.platform import DeviceEnrolment
from ..outbox import emit
from .deps import problem, require_any

gateway_router = APIRouter(prefix="/api/v1/devices", tags=["devices"])
app_router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["devices"])

UNBOUND_KEEP = timedelta(hours=24)
NS = uuid.UUID("6f0d1c55-5a8e-4f43-9d0e-4e2b9a7c1d11")


class Reading(BaseModel):
    model_config = ConfigDict(extra="ignore")
    external_id: str = Field(min_length=1, max_length=80)
    t: datetime
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0, le=10000)
    battery_pct: float | None = Field(None, ge=0, le=100)


def parse_generic_json(body: dict) -> tuple[list[Reading], list[dict]]:
    ok, bad = [], []
    items = body.get("readings") if isinstance(body, dict) else None
    if not isinstance(items, list):
        raise problem(422, "validation_failed", "Expected {\"readings\": [...]}")
    for i, raw in enumerate(items[:1000]):
        try:
            r = Reading.model_validate(raw)
            if r.t.tzinfo is None:
                raise ValueError("t needs a time zone, e.g. Z")
            ok.append(r)
        except (ValidationError, ValueError) as e:
            bad.append({"index": i, "code": "invalid_reading", "message": str(e).splitlines()[0][:200]})
    return ok, bad


ADAPTERS: dict[str, Callable[[dict], tuple[list[Reading], list[dict]]]] = {"generic-json": parse_generic_json}


def gateway(request: Request, db: Session = Depends(get_session)) -> DeviceEnrolment:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    e = db.scalars(select(DeviceEnrolment).where(DeviceEnrolment.token_hash == token_hash(token))).first() \
        if token else None
    if e is None or e.revoked_at is not None or e.kind != "gateway":
        raise problem(401, "unauthenticated", "Unknown or revoked gateway token")
    e.last_seen_at = datetime.now(UTC)
    return e


def _adapter(adapter_id: str):
    if adapter_id not in ADAPTERS:
        raise problem(404, "unknown_adapter", "No adapter with that id", f"Available: {', '.join(ADAPTERS)}")
    return ADAPTERS[adapter_id]


@gateway_router.get("/{adapter_id}/health")
def health(adapter_id: str, e: DeviceEnrolment = Depends(gateway), db: Session = Depends(get_session)):
    _adapter(adapter_id)
    db.commit()
    return {"status": "ok", "adapter": adapter_id, "site_id": e.site_id}


@gateway_router.post("/{adapter_id}/readings")
async def readings(adapter_id: str, request: Request, e: DeviceEnrolment = Depends(gateway),
                   db: Session = Depends(get_session)):
    parse = _adapter(adapter_id)
    raw = await request.body()
    if len(raw) > 1_000_000:
        raise problem(413, "too_large", "Send at most 1 MB per request")
    try:
        import json  # noqa: PLC0415

        body = json.loads(raw or b"{}")
    except ValueError:
        raise problem(422, "validation_failed", "Body is not JSON") from None
    items, rejected = parse(body)
    now = datetime.now(UTC)
    accepted = unbound = 0
    for r in items:
        if r.t > now + timedelta(minutes=5) or r.t < now - timedelta(days=2):
            rejected.append({"external_id": r.external_id, "code": "time_out_of_range",
                             "message": "Reading time is more than 5 min ahead or 2 days old"})
            continue
        dev = db.scalars(select(Device).where(Device.site_id == e.site_id, Device.adapter == adapter_id,
                                              Device.external_id == r.external_id)
                         .order_by(Device.bound_at.desc().nulls_last())).first()
        bound = dev is not None and dev.unbound_at is None and (dev.bound_trekker_id or dev.bound_group_id)
        if dev is not None and (dev.last_seen_at is None or r.t > dev.last_seen_at):
            dev.last_seen_at, dev.battery_pct = r.t, r.battery_pct if r.battery_pct is not None else dev.battery_pct
        if not bound:
            exists = db.scalar(select(UnboundReading.id).where(
                UnboundReading.site_id == e.site_id, UnboundReading.adapter == adapter_id,
                UnboundReading.external_id == r.external_id, UnboundReading.t == r.t))
            if exists is None:
                db.add(UnboundReading(site_id=e.site_id, adapter=adapter_id, external_id=r.external_id, t=r.t,
                                      lat=r.lat, lon=r.lon, battery_pct=r.battery_pct))
            unbound += 1
            continue
        fid = uuid.uuid5(NS, f"{e.site_id}|{adapter_id}|{r.external_id}|{r.t.isoformat()}")  # dedup (external_id, t)
        if db.get(PositionFix, fid) is None:
            pf = PositionFix(id=fid, site_id=e.site_id, trekker_id=dev.bound_trekker_id, group_id=dev.bound_group_id,
                             source="wearable", geom=func.ST_SetSRID(func.ST_MakePoint(r.lon, r.lat), 4326),
                             accuracy_m=r.accuracy_m, battery_pct=r.battery_pct, fixed_at=r.t)
            db.add(pf)
            db.flush()
            emit(db, pf)
        accepted += 1
    db.commit()
    return {"accepted": accepted, "unbound": unbound, "rejected": rejected}


def purge_unbound(db: Session, now: datetime | None = None) -> int:
    """T-DEV-2: unbound readings are kept 24 h. Run by the worker."""
    res = db.execute(delete(UnboundReading).where(UnboundReading.received_at < (now or datetime.now(UTC)) - UNBOUND_KEEP))
    return res.rowcount or 0


# ------------------------------------------------------------------ binding and the dashboard list


class BindIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    adapter: str = Field("generic-json", max_length=40)
    external_id: str = Field(min_length=1, max_length=80)
    trekker_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None


CHECKIN = require_any("checkin.all", "checkin.own_company")


def bind_device(db: Session, p: Principal, site_id: uuid.UUID, adapter: str, external_id: str,
                trekker_id: uuid.UUID | None, group_id: uuid.UUID | None, device_id: uuid.UUID | None = None) -> Device:
    """Binds a wearable to a trekker or a group (T-DEV-2). Raises a problem when it can't."""
    if device_id is not None and (d := db.get(Device, device_id)) is not None:
        return d  # the same binding sent again (offline outbox retry)
    if (trekker_id is None) == (group_id is None):
        raise problem(422, "validation_failed", "Give the trekker or the group, not both")
    _adapter(adapter)
    if trekker_id:
        tk = db.get(Trekker, trekker_id)
        if tk is None or tk.site_id != site_id or tk.status == "checked_out":
            raise problem(404, "not_found", "Trekker not found or already checked out")
        group = db.get(TrekGroup, tk.group_id)
    else:
        group = db.get(TrekGroup, group_id)
        if group is None or group.site_id != site_id:
            raise problem(404, "not_found", "Group not found")
    from ..models.people import Registration  # noqa: PLC0415
    from .checkin import _company_ok  # noqa: PLC0415

    if not _company_ok(p, site_id, db.get(Registration, group.registration_id)):
        raise problem(403, "forbidden", "Not your company's group")
    if db.scalar(select(Device.id).where(Device.site_id == site_id, Device.adapter == adapter,
                                         Device.external_id == external_id, Device.unbound_at.is_(None),
                                         Device.bound_at.is_not(None))) is not None:
        raise problem(409, "already_bound", "This device is bound to someone else. Check them out first.")
    d = Device(id=device_id or uuid.uuid4(), site_id=site_id, kind="wearable", adapter=adapter,
               external_id=external_id, bound_trekker_id=trekker_id, bound_group_id=None if trekker_id else group_id,
               bound_at=datetime.now(UTC))
    db.add(d)
    db.flush()
    emit(db, d)
    return d


@app_router.post("/wearables/bind", status_code=201)
def bind(site_id: uuid.UUID, body: BindIn, db: Session = Depends(get_session), p: Principal = Depends(CHECKIN)):
    """Binds a wearable later (scan its code or type its id). It is unbound at check-out (T-DEV-2)."""
    d = bind_device(db, p, site_id, body.adapter, body.external_id, body.trekker_id, body.group_id)
    db.commit()
    return _device_out(d)


@app_router.post("/wearables/{device_id}/unbind")
def unbind(site_id: uuid.UUID, device_id: uuid.UUID, db: Session = Depends(get_session),
           _: Principal = Depends(CHECKIN)):
    d = db.get(Device, device_id)
    if d is None or d.site_id != site_id:
        raise problem(404, "not_found", "Device not found")
    d.unbound_at = d.unbound_at or datetime.now(UTC)
    db.commit()
    return _device_out(d)


def _device_out(d: Device, label: str | None = None) -> dict:
    return {"id": d.id, "adapter": d.adapter, "external_id": d.external_id, "bound_to": label,
            "bound_at": d.bound_at, "unbound_at": d.unbound_at, "last_seen_at": d.last_seen_at,
            "battery_pct": d.battery_pct}


@app_router.get("/wearables")
def list_wearables(site_id: uuid.UUID, db: Session = Depends(get_session),
                   _: Principal = Depends(require_any("dashboard.view"))):
    """T-DEV-4: each bound device's last-seen time and battery. Silent devices are a warning, not an alert (E-DEV-1).
    Codes only: no names."""
    rows = db.execute(select(Device, Trekker.short_code, TrekGroup.code)
                      .outerjoin(Trekker, Trekker.id == Device.bound_trekker_id)
                      .outerjoin(TrekGroup, TrekGroup.id == func.coalesce(Device.bound_group_id, Trekker.group_id))
                      .where(Device.site_id == site_id, Device.kind == "wearable", Device.unbound_at.is_(None))
                      .order_by(Device.last_seen_at.asc().nulls_first())).all()
    unbound = db.execute(select(UnboundReading.adapter, UnboundReading.external_id, func.max(UnboundReading.t),
                                func.count()).where(UnboundReading.site_id == site_id)
                         .group_by(UnboundReading.adapter, UnboundReading.external_id)).all()
    return {"bound": [_device_out(d, tcode or gcode) for d, tcode, gcode in rows],
            "unbound": [{"adapter": a, "external_id": x, "last_reading_at": t, "readings": n}
                        for a, x, t, n in unbound]}

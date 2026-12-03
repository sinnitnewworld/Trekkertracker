"""Booking API, part 2: webhooks, billing and the daily report for booking companies (booking API §1.1)."""
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, webhooks
from ..db import get_session
from ..models.operations import Alert, BillingCount, Incident, WebhookSubscription
from ..models.people import Registration, Trek, TrekGroup
from ..models.platform import OperatorSite, Site
from .booking import Partner, _problem_body, _problem_response, _reg_out, _validation_errors, _with_idempotency, partner
from .deps import problem, require

router = APIRouter(prefix="/api/v1", tags=["booking API"])


class WebhookIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=500)
    events: list[str] = Field(default_factory=list, max_length=len(webhooks.EVENTS))


def _hook_out(w: WebhookSubscription) -> dict:
    return {"webhook_id": str(w.id), "url": w.url, "events": w.events or sorted(webhooks.DEFAULT_EVENTS),
            "created_at": w.created_at.isoformat()}


@router.get("/webhooks")
def list_webhooks(p: Partner = Depends(partner), db: Session = Depends(get_session)):
    rows = db.scalars(select(WebhookSubscription).where(WebhookSubscription.operator_account_id == p.account_id,
                                                        WebhookSubscription.disabled_at.is_(None))
                      .order_by(WebhookSubscription.created_at)).all()
    return {"items": [_hook_out(w) for w in rows]}


@router.post("/webhooks")
async def create_webhook(request: Request, idempotency_key: str | None = Header(None),
                         p: Partner = Depends(partner), db: Session = Depends(get_session)):
    raw = await request.body()

    def run() -> tuple[int, dict]:
        try:
            body = WebhookIn.model_validate_json(raw)
        except ValidationError as e:
            return 422, _problem_body("validation_failed", "Validation failed", _validation_errors(e))
        unknown = [ev for ev in body.events if ev not in webhooks.EVENTS]
        if unknown:
            return 422, _problem_body("validation_failed", "Validation failed",
                                      [{"field": "events", "code": "unknown_event", "message": f"Unknown: {unknown}"}])
        why = webhooks.check_url(body.url)
        if why:
            return 422, _problem_body("validation_failed", "Validation failed",
                                      [{"field": "url", "code": "bad_url", "message": why}])
        secret = "whsec_" + secrets.token_urlsafe(32)
        w = WebhookSubscription(operator_account_id=p.account_id, url=body.url, secret=secret, events=body.events)
        db.add(w)
        db.flush()
        audit.record(db, action="webhook.created", actor_kind="partner", actor_id=str(p.account_id),
                     entity="webhook_subscription", entity_id=str(w.id))
        return 201, {**_hook_out(w), "secret": secret}

    return _with_idempotency(db, f"partner:{p.account_id}", idempotency_key, raw, run)


@router.delete("/webhooks/{webhook_id}", status_code=204)
def delete_webhook(webhook_id: uuid.UUID, p: Partner = Depends(partner), db: Session = Depends(get_session)):
    w = db.get(WebhookSubscription, webhook_id)
    if w is None or w.operator_account_id != p.account_id or w.disabled_at is not None:
        raise problem(404, "not_found", "No such webhook")
    w.disabled_at = datetime.now(UTC)
    audit.record(db, action="webhook.deleted", actor_kind="partner", actor_id=str(p.account_id),
                 entity="webhook_subscription", entity_id=str(w.id))
    db.commit()
    return Response(status_code=204)


@router.get("/billing")
def billing(from_: str | None = Query(None, alias="from"), to: str | None = None, limit: int = 50,
            cursor: str | None = None, p: Partner = Depends(partner), db: Session = Depends(get_session)):
    """Billable trekkers per registration for finalised treks (T-REG-6). Staff are never counted (D43)."""
    try:
        start, end = date.fromisoformat(from_ or ""), date.fromisoformat(to or "")
    except ValueError:
        return _problem_response(422, "validation_failed", "from and to are required dates (YYYY-MM-DD)")
    if end < start or (end - start).days > 366:
        return _problem_response(422, "validation_failed", "Use a range of at most a year, from before to")
    limit = max(1, min(limit, 500))
    q = (select(BillingCount, Registration, Trek).join(Registration, Registration.id == BillingCount.registration_id)
         .join(Trek, Trek.id == Registration.trek_id)
         .where(Registration.operator_account_id == p.account_id, BillingCount.finalised_at.isnot(None),
                Trek.start_date >= start, Trek.start_date <= end).order_by(BillingCount.id))
    if cursor:
        q = q.where(BillingCount.id > uuid.UUID(cursor))
    rows = db.execute(q.limit(limit + 1)).all()
    total = db.scalar(select(func.coalesce(func.sum(BillingCount.billable_trekkers), 0))
                      .join(Registration, Registration.id == BillingCount.registration_id)
                      .join(Trek, Trek.id == Registration.trek_id)
                      .where(Registration.operator_account_id == p.account_id, BillingCount.finalised_at.isnot(None),
                             Trek.start_date >= start, Trek.start_date <= end))
    items = [{"booking_ref": r.booking_ref, "trek_id": str(t.id), "trek_date": t.start_date.isoformat(),
              "billable_trekkers": b.billable_trekkers, "extra_over_booking": b.extra_over_booking,
              "finalised_at": b.finalised_at.isoformat()} for b, r, t in rows[:limit]]
    return {"items": items, "total_trekkers": int(total),
            "next_cursor": str(rows[limit - 1][0].id) if len(rows) > limit else None}


def daily_report(db: Session, account_id: uuid.UUID, site_id: uuid.UUID, day: date) -> dict:
    """One company's day at one site: each booking's status and counts, and incidents that involved its groups."""
    regs = db.scalars(select(Registration).join(Trek, Trek.id == Registration.trek_id)
                      .where(Registration.operator_account_id == account_id, Registration.site_id == site_id,
                             Trek.start_date <= day, Trek.end_date >= day).order_by(Registration.booking_ref)).all()
    bookings = []
    for r in regs:
        out = _reg_out(db, r)
        gids = [str(g) for g in db.scalars(select(TrekGroup.id).where(TrekGroup.registration_id == r.id))]
        incidents = 0
        if gids:
            for a in db.scalars(select(Alert).join(Incident, Incident.alert_id == Alert.id)
                                .where(Alert.site_id == site_id)).all():
                incidents += any(str(g) in gids for g in (a.group_ids or []))
        bookings.append({k: out[k] for k in ("booking_ref", "status", "participant_count", "checked_in_count",
                                              "checked_out_count", "cancellation")} | {"incidents": incidents})
    still_out = sum(max(b["checked_in_count"] - b["checked_out_count"], 0) for b in bookings)
    return {"site_id": str(site_id), "date": day.isoformat(), "bookings": bookings,
            "totals": {"bookings": len(bookings), "booked_people": sum(b["participant_count"] for b in bookings),
                       "checked_in": sum(b["checked_in_count"] for b in bookings),
                       "checked_out": sum(b["checked_out_count"] for b in bookings),
                       "not_checked_out": still_out, "incidents": sum(b["incidents"] for b in bookings)},
            "note": "Counts reflect what the cloud has received from the site."}


@router.get("/reports/daily")
def get_daily_report(site_id: uuid.UUID, raw: str | None = Query(None, alias="date"),
                     p: Partner = Depends(partner), db: Session = Depends(get_session)):
    try:
        day = date.fromisoformat(raw) if raw else datetime.now(UTC).date() - timedelta(days=1)
    except ValueError:
        return _problem_response(422, "validation_failed", "date must be YYYY-MM-DD")
    if db.scalars(select(OperatorSite).where(OperatorSite.operator_account_id == p.account_id,
                                             OperatorSite.site_id == site_id)).first() is None:
        raise problem(403, "site_scope", "You don't book this site")
    return daily_report(db, p.account_id, site_id, day)


def send_daily_reports(db: Session, site_id: uuid.UUID, day: date) -> int:
    """Queues the `report.daily` webhook for each company booking at this site (opt-in event)."""
    site = db.get(Site, site_id)
    n = 0
    for (account_id,) in db.execute(select(OperatorSite.operator_account_id).where(OperatorSite.site_id == site_id)):
        rep = daily_report(db, account_id, site_id, day)
        if rep["bookings"]:
            n += webhooks.enqueue(db, account_id, "report.daily", f"report:{site_id}:{day}", {"report": rep,
                                  "site_name": site.name}, datetime.now(UTC))
    db.commit()
    return n


app_router = APIRouter(prefix="/app/v1", tags=["billing"])


@app_router.get("/sites/{site_id}/billing")
def site_billing(site_id: uuid.UUID, from_: str | None = Query(None, alias="from"), to: str | None = None,
                 db: Session = Depends(get_session), _=Depends(require("billing.view"))):
    """Billing counts for the site, by who pays (D49): companies, the site authority, on-site fees."""
    try:
        end = date.fromisoformat(to) if to else datetime.now(UTC).date()
        start = date.fromisoformat(from_) if from_ else end.replace(day=1)
    except ValueError:
        raise problem(422, "validation_failed", "from and to are dates (YYYY-MM-DD)")
    from ..models.platform import OperatorAccount

    rows = db.execute(select(BillingCount, Registration, Trek).join(
        Registration, Registration.id == BillingCount.registration_id).join(Trek, Trek.id == Registration.trek_id)
        .where(Registration.site_id == site_id, Trek.start_date >= start, Trek.start_date <= end)
        .order_by(Trek.start_date)).all()
    names = {a.id: a.name for a in db.scalars(select(OperatorAccount)).all()}
    by_payer: dict[str, dict] = {}
    lines = []
    for b, r, t in rows:
        key = names.get(r.operator_account_id, "") if b.payer == "company" else b.payer
        agg = by_payer.setdefault(f"{b.payer}:{key}", {"payer": b.payer, "account": key or None, "trekkers": 0,
                                                       "extra_over_booking": 0, "registrations": 0})
        agg["trekkers"] += b.billable_trekkers
        agg["extra_over_booking"] += b.extra_over_booking
        agg["registrations"] += 1
        lines.append({"trek_date": t.start_date.isoformat(), "booking_ref": r.booking_ref, "payer": b.payer,
                      "account": names.get(r.operator_account_id), "billable_trekkers": b.billable_trekkers,
                      "extra_over_booking": b.extra_over_booking,
                      "finalised_at": b.finalised_at.isoformat() if b.finalised_at else None})
    return {"from": start.isoformat(), "to": end.isoformat(), "totals": sorted(by_payer.values(), key=lambda x:
            (x["payer"], x["account"] or "")), "total_trekkers": sum(x["billable_trekkers"] for x in lines),
            "lines": lines}

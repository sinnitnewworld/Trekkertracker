"""Reports (T-UI-8, DF-19): per-trek and daily summaries as JSON, CSV, or a printable page (print to PDF from the
browser). Counts only: no personal data exists to put in them."""
import csv
import html
import io
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth.principal import Principal
from ..db import get_session
from ..hardening import safe_cell
from ..perception.zones import label_order
from ..models.operations import Alert, BillingCount, Incident, ZoneCheck
from ..models.people import Registration, ScanEvent, Trek, TrekGroup, Trekker
from ..models.platform import Site
from ..models.site_config import Route, Zone
from .deps import problem, require
from .views import _today

router = APIRouter(prefix="/app/v1/sites/{site_id}/reports", tags=["reports"])
HAZARD = ("A8", "A9", "A10")


def _window(db: Session, site_id: uuid.UUID, day: date) -> tuple[datetime, datetime]:
    tz = ZoneInfo(db.get(Site, site_id).timezone)
    start = datetime.combine(day, time(0), tz)
    return start, start + timedelta(days=1)


def _people(db: Session, kind: str, where) -> int:
    return db.scalar(select(func.count(func.distinct(ScanEvent.trekker_id)))
                     .join(Trekker, Trekker.id == ScanEvent.trekker_id)
                     .where(ScanEvent.kind == kind, Trekker.role == "trekker", *where)) or 0


def _zone_coverage(db: Session, site_id: uuid.UUID, start: datetime, end: datetime) -> list[dict]:
    rows = db.execute(select(Zone.label, func.count(ZoneCheck.id), func.avg(ZoneCheck.coverage_fraction))
                      .join(Zone, Zone.id == ZoneCheck.zone_id)
                      .where(ZoneCheck.site_id == site_id, ZoneCheck.checked_at >= start, ZoneCheck.checked_at < end)
                      .group_by(Zone.label)).all()
    rows = sorted(rows, key=lambda r: label_order(r[0]))
    return [{"zone": z, "drone_checks": n, "average_coverage_pct": round((c or 0) * 100)} for z, n, c in rows]


def day_counts(db: Session, site_id: uuid.UUID, day: date) -> dict:
    start, end = _window(db, site_id, day)
    when = (ScanEvent.site_id == site_id, ScanEvent.scanned_at >= start, ScanEvent.scanned_at < end)
    sev = dict(db.execute(select(Alert.severity, func.count()).where(
        Alert.site_id == site_id, Alert.first_seen >= start, Alert.first_seen < end).group_by(Alert.severity)).all())
    treks = db.scalars(select(Trek.id).where(Trek.site_id == site_id, Trek.start_date == day)).all()
    billed = db.scalar(select(func.coalesce(func.sum(BillingCount.billable_trekkers), 0))
                       .join(Registration, Registration.id == BillingCount.registration_id)
                       .where(Registration.trek_id.in_(treks))) if treks else 0
    return {"date": day.isoformat(), "treks": len(treks), "checked_in": _people(db, "check_in", when),
            "checked_out": _people(db, "check_out", when),
            "alerts": {"critical": sev.get("critical", 0), "warning": sev.get("warning", 0), "info": sev.get("info", 0)},
            "incidents": db.scalar(select(func.count()).select_from(Incident).where(
                Incident.site_id == site_id, Incident.opened_at >= start, Incident.opened_at < end)) or 0,
            "hazard_events": db.scalar(select(func.count()).select_from(Alert).where(
                Alert.site_id == site_id, Alert.rule.in_(HAZARD), Alert.first_seen >= start,
                Alert.first_seen < end)) or 0,
            "zone_coverage": _zone_coverage(db, site_id, start, end), "billable_trekkers": int(billed or 0)}


def trek_summary(db: Session, site_id: uuid.UUID, trek_id: uuid.UUID) -> dict:
    t = db.get(Trek, trek_id)
    if t is None or t.site_id != site_id:
        raise problem(404, "not_found", "Trek not found")
    route = db.get(Route, t.route_id)
    start, _ = _window(db, site_id, t.start_date)
    _, end = _window(db, site_id, t.end_date)
    groups = db.scalars(select(TrekGroup).where(TrekGroup.trek_id == trek_id).order_by(TrekGroup.code)).all()
    gids = {str(g.id) for g in groups}
    lines = []
    for g in groups:
        reg = db.get(Registration, g.registration_id)
        members = db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()
        bc = db.scalars(select(BillingCount).where(BillingCount.registration_id == reg.id)).first()
        lines.append({"group": g.code, "booking_ref": reg.booking_ref or "(on site)",
                      "booked": reg.participant_count, "trekkers": sum(m.role == "trekker" for m in members),
                      "staff": sum(m.role != "trekker" for m in members),
                      "checked_out": sum(m.status == "checked_out" for m in members),
                      "closed_by_hand": sum(m.status == "closed_manual" for m in members),
                      "billable": bc.billable_trekkers if bc else None})
    alerts = [a for a in db.scalars(select(Alert).where(Alert.site_id == site_id, Alert.first_seen >= start,
                                                        Alert.first_seen < end)).all()
              if not a.group_ids or {str(x) for x in a.group_ids} & gids]
    incidents = db.scalars(select(Incident).where(Incident.alert_id.in_([a.id for a in alerts]))).all() \
        if alerts else []
    return {"trek_id": str(t.id), "route": route.name, "date": t.start_date.isoformat(),
            "start_time": t.start_time.strftime("%H:%M"), "status": t.status, "groups": lines,
            "totals": {k: sum((x[k] or 0) for x in lines) for k in ("booked", "trekkers", "staff", "checked_out",
                                                                      "closed_by_hand", "billable")},
            "alerts": {"critical": sum(a.severity == "critical" for a in alerts),
                       "warning": sum(a.severity == "warning" for a in alerts), "total": len(alerts)},
            "incidents": [{"code": i.code, "status": i.status, "outcome": i.outcome} for i in incidents],
            "zone_coverage": _zone_coverage(db, site_id, start, end)}


def _csv(rows: list[dict], name: str) -> Response:
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({k: safe_cell(v) for k, v in r.items()} for r in rows)
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


def _table(rows: list[dict]) -> str:
    if not rows:
        return "<p>None.</p>"
    head = "".join(f"<th>{html.escape(str(k).replace('_', ' ').capitalize())}</th>" for k in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{html.escape('' if v is None else str(v))}</td>" for v in r.values())
                   + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _page(title: str, site: str, sections: list[tuple[str, str]]) -> HTMLResponse:
    css = ("body{font:14px/1.45 system-ui,sans-serif;margin:24px;color:#1b1f24}h1{font-size:20px;margin:0 0 4px}"
           "h2{font-size:15px;margin:20px 0 6px}table{border-collapse:collapse;width:100%}"
           "th,td{border:1px solid #c9ced6;padding:4px 8px;text-align:left}th{background:#f1f3f6}"
           ".muted{color:#5b6573}@media print{button{display:none}}")
    parts = "".join(f"<h2>{html.escape(h)}</h2>{b}" for h, b in sections)
    return HTMLResponse(f"<!doctype html><html lang=en><meta charset=utf-8><title>{html.escape(title)}</title>"
                        f"<style>{css}</style><h1>{html.escape(title)}</h1><p class=muted>{html.escape(site)} · "
                        f"printed {datetime.now().strftime('%d %b %Y %H:%M')}</p>"
                        f"<button onclick='print()'>Print or save as PDF</button>{parts}</html>")


@router.get("/trek/{trek_id}")
def trek_report(site_id: uuid.UUID, trek_id: uuid.UUID, fmt: str = Query("json", alias="format"),
                db: Session = Depends(get_session), _: Principal = Depends(require("report.view"))):
    r = trek_summary(db, site_id, trek_id)
    if fmt == "csv":
        return _csv(r["groups"], f"trek-{r['date']}-{r['route']}")
    if fmt == "html":
        site = db.get(Site, site_id).name
        return _page(f"Trek report: {r['route']}, {r['date']} {r['start_time']}", site, [
            ("Totals", _table([r["totals"]])), ("Groups", _table(r["groups"])),
            ("Alerts", _table([r["alerts"]])), ("Incidents", _table(r["incidents"])),
            ("Drone checks by zone", _table(r["zone_coverage"]))])
    return r


@router.get("/daily")
def daily_report(site_id: uuid.UUID, day: date | None = Query(None, alias="date"),
                 fmt: str = Query("json", alias="format"), db: Session = Depends(get_session),
                 _: Principal = Depends(require("report.view"))):
    day = day or _today(db, site_id)
    c = day_counts(db, site_id, day)
    treks = [trek_summary(db, site_id, t) for t in db.scalars(select(Trek.id).where(
        Trek.site_id == site_id, Trek.start_date <= day, Trek.end_date >= day).order_by(Trek.start_time)).all()]
    out = {**c, "trek_summaries": [{"route": t["route"], "start_time": t["start_time"], "status": t["status"],
                                    **t["totals"], "alerts": t["alerts"]["total"], "incidents": len(t["incidents"])}
                                   for t in treks]}
    if fmt == "csv":
        return _csv(out["trek_summaries"], f"daily-{day}")
    if fmt == "html":
        site = db.get(Site, site_id).name
        flat = {k: v for k, v in c.items() if not isinstance(v, (dict, list))}
        return _page(f"Daily report: {day.strftime('%d %b %Y')}", site, [
            ("Day", _table([flat])), ("Alerts", _table([c["alerts"]])), ("Treks", _table(out["trek_summaries"])),
            ("Drone checks by zone", _table(c["zone_coverage"]))])
    return out

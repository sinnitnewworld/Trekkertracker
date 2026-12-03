"""Booking imports (R4: F-REG-3 CSV upload, F-SITE-9 permit-portal imports, D48).

For partners not yet on the API: a CSV in our template, uploaded by the company (company page) or by the site lead
on the company's behalf. For permit portals (e.g. a forest department's booking site): the site lead saves which
portal column means what once, then uploads the portal's export as it is.

Every row goes through exactly the same checks as the booking API, personal-data screening included. Only the mapped
columns are read; anything else in the file (names, phone numbers, ID numbers that portals often export) is dropped
unread and never stored. A dry run checks the whole file and changes nothing.
"""
import csv
import io
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..db import get_session
from ..models.platform import OperatorAccount, OperatorSite, Site
from ..models.site_config import ConfigVersion, Route
from .booking import RegistrationIn, _validation_errors, apply_registration
from .deps import problem, require, require_any

router = APIRouter(prefix="/app/v1", tags=["booking imports"])

FIELDS = ["booking_ref", "route", "trek_date", "start_time", "participant_count", "minors_present",
          "guardian_consent_confirmed"]
TEMPLATE = ("booking_ref,route,trek_date,start_time,participant_count,minors_present,guardian_consent_confirmed\r\n"
            "BK-1001,Ridge trail,2026-12-20,07:30,6,no,\r\n"
            "BK-1002,Ridge trail,2026-12-20,07:30,4,yes,yes\r\n")
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000
YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0", ""}


class Mapping(BaseModel):
    """How a permit portal's export maps to a booking. `columns`: our field → the portal's column heading."""
    model_config = ConfigDict(extra="forbid")
    operator_account_id: uuid.UUID = Field(description="The account these bookings belong to, e.g. 'Walk-in (permit "
                                                       "portal)'")
    columns: dict[str, str]
    date_format: str = Field("%Y-%m-%d", max_length=20)
    defaults: dict[str, str] = Field(default_factory=dict, description="Values for fields the portal doesn't have, "
                                                                       "e.g. start_time")


def _routes(db: Session, site_id: uuid.UUID) -> dict[str, uuid.UUID]:
    rows = db.execute(select(Route.name, Route.stable_id).join(ConfigVersion, ConfigVersion.id == Route.config_version_id)
                      .where(Route.site_id == site_id, ConfigVersion.status == "published")).all()
    out = {}
    for name, sid in rows:
        out[name.strip().lower()] = sid
        out[str(sid)] = sid
    return out


def _bool(v: str, field: str, errors: list) -> bool | None:
    x = (v or "").strip().lower()
    if x in YES:
        return True
    if x in NO:
        return False if field == "minors_present" else None
    errors.append({"field": field, "code": "invalid", "message": "Use yes or no"})
    return None


def _read(text_: str, columns: dict[str, str], date_format: str, defaults: dict[str, str]) -> tuple[list, list[str]]:
    """Rows as (line, values or None, errors), and the file's columns that were ignored."""
    reader = csv.DictReader(io.StringIO(text_.lstrip("﻿")))
    heads = [h.strip() for h in (reader.fieldnames or [])]
    reader.fieldnames = heads
    wanted = {f: columns.get(f, f) for f in FIELDS}
    missing = [f for f in ("booking_ref", "route", "trek_date", "participant_count")
               if wanted[f] not in heads and f not in defaults]
    if missing:
        raise problem(422, "missing_columns", "The file is missing columns",
                      "Needed: " + ", ".join(wanted[f] for f in missing))
    ignored = [h for h in heads if h not in wanted.values()]
    rows = []
    for i, raw in enumerate(reader, start=2):
        if i - 1 > MAX_ROWS:
            raise problem(413, "too_many_rows", f"At most {MAX_ROWS} rows per file")
        if not any((v or "").strip() for v in raw.values()):
            continue
        get = {f: ((raw.get(wanted[f]) or "").strip() or defaults.get(f, "")) for f in FIELDS}
        errors: list = []
        try:
            day = datetime.strptime(get["trek_date"], date_format).date()
        except ValueError:
            errors.append({"field": "trek_date", "code": "invalid", "message": f"Date must look like "
                                                                             f"{datetime(2026, 12, 20).strftime(date_format)}"})
            day = None
        rows.append((i, {"booking_ref": get["booking_ref"], "route": get["route"], "trek_date": day,
                         "start_time": get["start_time"] or None, "participant_count": get["participant_count"],
                         "minors_present": _bool(get["minors_present"], "minors_present", errors),
                         "guardian_consent_confirmed": _bool(get["guardian_consent_confirmed"],
                                                             "guardian_consent_confirmed", errors)}, errors))
    return rows, ignored


def run_import(db: Session, site_id: uuid.UUID, account_id: uuid.UUID, text_: str, *, dry_run: bool,
               columns: dict | None = None, date_format: str = "%Y-%m-%d", defaults: dict | None = None,
               actor: str, kind: str) -> dict:
    rows, ignored = _read(text_, columns or {}, date_format, defaults or {})
    routes = _routes(db, site_id)
    results, counts = [], {"created": 0, "updated": 0, "failed": 0}
    for line, v, errors in rows:
        route = routes.get((v["route"] or "").lower())
        if route is None:
            errors.append({"field": "route", "code": "unknown_route", "message": f"No route called '{v['route']}'"})
        body = None
        if not errors:
            try:
                body = RegistrationIn(booking_ref=v["booking_ref"], site_id=site_id, route_id=route,
                                      trek_date=v["trek_date"], start_time=v["start_time"] or "",
                                      participant_count=v["participant_count"], minors_present=v["minors_present"],
                                      guardian_consent_confirmed=v["guardian_consent_confirmed"])
            except ValidationError as e:
                errors += _validation_errors(e)
        status, out = 422, {}
        if body is not None:
            sp = db.begin_nested()
            status, out = apply_registration(db, account_id, body, "import")
            if status >= 400 or dry_run:
                sp.rollback()
            else:
                sp.commit()
            errors += out.get("errors") or ([{"code": out.get("code"), "message": out.get("title")}]
                                            if status >= 400 else [])
        state = "failed" if errors else ("created" if status == 201 else "updated")
        counts[state] += 1
        results.append({"line": line, "booking_ref": v["booking_ref"], "result": state,
                        "errors": [{"field": e.get("field"), "message": e.get("message")} for e in errors]})
    if not dry_run:
        audit.record(db, action=f"booking.import.{kind}", actor_kind="user", actor_id=actor, site_id=site_id,
                     entity="operator_account", entity_id=str(account_id),
                     payload={**counts, "rows": len(rows), "ignored_columns": len(ignored)})
        db.commit()
    else:
        db.rollback()
    return {"dry_run": dry_run, **counts, "rows": len(rows), "ignored_columns": ignored, "results": results}


async def _text(request: Request) -> str:
    raw = await request.body()
    if len(raw) > MAX_BYTES:
        raise problem(413, "too_large", "The file is larger than 2 MB")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


@router.get("/sites/{site_id}/companies")
def companies(site_id: uuid.UUID, db: Session = Depends(get_session),
              _: Principal = Depends(require_any("site.settings"))):
    """Companies that book at this site (to choose whose bookings a file holds). Names only."""
    rows = db.execute(select(OperatorAccount.id, OperatorAccount.name).join(
        OperatorSite, OperatorSite.operator_account_id == OperatorAccount.id).where(OperatorSite.site_id == site_id)
        .order_by(OperatorAccount.name)).all()
    return [{"id": i, "name": n} for i, n in rows]


@router.get("/imports/bookings-template.csv", include_in_schema=False)
def template():
    return Response(TEMPLATE, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="bookings-template.csv"'})


@router.post("/sites/{site_id}/imports/bookings")
async def site_import(site_id: uuid.UUID, operator_account_id: uuid.UUID, request: Request, dry_run: bool = True,
                      db: Session = Depends(get_session), p: Principal = Depends(require("site.settings"))):
    """The site lead uploads a company's bookings in our CSV template, on the company's behalf."""
    if db.scalar(select(OperatorSite.site_id).where(OperatorSite.site_id == site_id,
                                                    OperatorSite.operator_account_id == operator_account_id)) is None:
        raise problem(404, "not_found", "That company doesn't book at this site")
    return run_import(db, site_id, operator_account_id, await _text(request), dry_run=dry_run, actor=str(p.user_id),
                      kind="csv")


@router.post("/company/imports/bookings")
async def company_import(site_id: uuid.UUID, request: Request, dry_run: bool = True,
                         db: Session = Depends(get_session), p: Principal = Depends(require("company.users"))):
    """A company uploads its own bookings in our CSV template (F-REG-3)."""
    accounts = p.operator_account_ids()
    if len(accounts) != 1:
        raise problem(403, "forbidden", "Your login isn't linked to one company")
    account_id = next(iter(accounts))
    if db.scalar(select(OperatorSite.site_id).where(OperatorSite.site_id == site_id,
                                                    OperatorSite.operator_account_id == account_id)) is None:
        raise problem(403, "site_scope", "Your company doesn't book at this site")
    return run_import(db, site_id, account_id, await _text(request), dry_run=dry_run, actor=str(p.user_id),
                      kind="csv")


@router.get("/sites/{site_id}/imports/permit-mapping")
def get_mapping(site_id: uuid.UUID, db: Session = Depends(get_session),
                _: Principal = Depends(require_any("site.settings"))):  # reading needs no fresh code
    m = (db.get(Site, site_id).settings or {}).get("permit_import")
    return {"mapping": m, "fields": FIELDS}


@router.put("/sites/{site_id}/imports/permit-mapping")
def put_mapping(site_id: uuid.UUID, body: Mapping, db: Session = Depends(get_session),
                p: Principal = Depends(require("site.settings"))):
    bad = [k for k in body.columns if k not in FIELDS]
    if bad:
        raise problem(422, "validation_failed", f"Unknown field: {', '.join(bad)}", "Fields: " + ", ".join(FIELDS))
    if db.get(OperatorAccount, body.operator_account_id) is None:
        raise problem(422, "validation_failed", "Unknown account")
    try:
        datetime(2026, 12, 20).strftime(body.date_format)
    except ValueError:
        raise problem(422, "validation_failed", "Date format is not valid") from None
    site = db.get(Site, site_id)
    site.settings = {**(site.settings or {}), "permit_import": body.model_dump(mode="json")}
    if db.scalar(select(OperatorSite.site_id).where(OperatorSite.site_id == site_id,
                                                    OperatorSite.operator_account_id == body.operator_account_id)) is None:
        db.add(OperatorSite(operator_account_id=body.operator_account_id, site_id=site_id))
    audit.record(db, action="site.permit_mapping", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="site", entity_id=str(site_id))
    db.commit()
    return {"mapping": site.settings["permit_import"], "fields": FIELDS}


@router.post("/sites/{site_id}/imports/permits")
async def permit_import(site_id: uuid.UUID, request: Request, dry_run: bool = True,
                        db: Session = Depends(get_session), p: Principal = Depends(require("site.settings"))):
    """Uploads a permit portal's export as it is, read through the site's saved mapping (D48)."""
    m = (db.get(Site, site_id).settings or {}).get("permit_import")
    if not m:
        raise problem(409, "no_mapping", "Set up the permit portal's columns first")
    return run_import(db, site_id, uuid.UUID(m["operator_account_id"]), await _text(request), dry_run=dry_run,
                      columns=m["columns"], date_format=m.get("date_format", "%Y-%m-%d"),
                      defaults=m.get("defaults") or {}, actor=str(p.user_id), kind="permit")

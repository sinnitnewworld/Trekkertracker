"""Site settings changed from the dashboard: open/closed trail (T-SITE-2), zone searches, and who pays for
bookings without a company (T-SITE-10)."""
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from .. import audit
from ..auth.principal import Principal
from ..db import get_session
from ..models.platform import Site
from ..models.site_config import Zone
from ..perception.zones import searches
from .deps import problem, require, require_any

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["site settings"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TrailMode(Strict):
    mode: Literal["closed", "open"]


class SearchIn(Strict):
    minutes: int = Field(60, ge=5, le=720)
    reason: str = Field(min_length=3, max_length=300)


class BillingPolicy(Strict):
    payer: Literal["site_authority", "onsite_fee", "none"]
    account_ref: str | None = Field(None, max_length=120)  # the account billed, e.g. the authority's reference


def _settings(site: Site) -> dict:
    site.settings = dict(site.settings or {})
    flag_modified(site, "settings")
    return site.settings


@router.get("/trail-mode")
def get_mode(site_id: uuid.UUID, db: Session = Depends(get_session),
             _: Principal = Depends(require_any("dashboard.view", "authority.view"))):
    site = db.get(Site, site_id)
    return {"mode": site.trail_mode, "searches": [
        {"zone_id": z, **s, "zone": (db.get(Zone, uuid.UUID(z)).label if db.get(Zone, uuid.UUID(z)) else None)}
        for z, s in searches(site).items()]}


@router.put("/trail-mode")
def set_mode(site_id: uuid.UUID, body: TrailMode, db: Session = Depends(get_session),
             p: Principal = Depends(require("site.settings"))):
    site = db.get(Site, site_id)
    old, site.trail_mode = site.trail_mode, body.mode
    audit.record(db, action="site.trail_mode", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 payload={"from": old, "to": body.mode})
    db.commit()
    return get_mode(site_id, db, p)


@router.post("/zones/{zone_id}/search", status_code=201)
def start_search(site_id: uuid.UUID, zone_id: uuid.UUID, body: SearchIn, db: Session = Depends(get_session),
                 p: Principal = Depends(require("alert.handle"))):
    """On an open trail, turns drone off-trail person alerts back on in one zone while people search it."""
    z = db.get(Zone, zone_id)
    if z is None or z.site_id != site_id:
        raise problem(404, "not_found", "Zone not found")
    site = db.get(Site, site_id)
    s = _settings(site)
    until = datetime.now(UTC) + timedelta(minutes=body.minutes)
    s["searches"] = {**searches(site), str(zone_id): {"until": until.isoformat(), "reason": body.reason,
                                                      "by": str(p.user_id)}}
    audit.record(db, action="zone.search.start", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="zone", entity_id=str(zone_id), payload={"minutes": body.minutes})
    db.commit()
    return {"zone_id": str(zone_id), "zone": z.label, "until": until.isoformat()}


@router.delete("/zones/{zone_id}/search", status_code=204)
def end_search(site_id: uuid.UUID, zone_id: uuid.UUID, db: Session = Depends(get_session),
               p: Principal = Depends(require("alert.handle"))):
    site = db.get(Site, site_id)
    s = _settings(site)
    s["searches"] = {z: v for z, v in searches(site).items() if z != str(zone_id)}
    audit.record(db, action="zone.search.end", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="zone", entity_id=str(zone_id))
    db.commit()


@router.get("/billing-policy")
def get_billing_policy(site_id: uuid.UUID, db: Session = Depends(get_session),
                       _: Principal = Depends(require_any("billing.view", "site.settings"))):
    return db.get(Site, site_id).billing_policy or {"payer": None, "account_ref": None}


@router.put("/billing-policy")
def set_billing_policy(site_id: uuid.UUID, body: BillingPolicy, db: Session = Depends(get_session),
                       p: Principal = Depends(require("site.settings"))):
    site = db.get(Site, site_id)
    site.billing_policy = body.model_dump()
    audit.record(db, action="site.billing_policy", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 payload=body.model_dump())
    db.commit()
    return site.billing_policy

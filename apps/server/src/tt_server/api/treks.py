"""Scheduling treks on a published route (App API §2.3)."""
import uuid
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth.principal import Principal
from ..db import get_session
from ..models.people import Trek
from ..models.site_config import ConfigVersion, Route
from ..outbox import emit
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}/treks", tags=["treks"])


class TrekIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route_id: uuid.UUID = Field(description="The route's stable_id")
    start_date: date
    start_time: time
    expected_duration_min: int = Field(gt=0, le=60 * 24 * 21)
    end_date: date | None = None


def published_route(db: Session, site_id: uuid.UUID, stable_id: uuid.UUID) -> Route | None:
    return db.scalars(select(Route).join(ConfigVersion, ConfigVersion.id == Route.config_version_id)
                      .where(Route.site_id == site_id, Route.stable_id == stable_id,
                             ConfigVersion.status == "published")).first()


def create_trek(db: Session, site_id: uuid.UUID, route: Route, start_date: date, start_time: time,
                duration_min: int, end_date: date | None = None) -> Trek:
    end = end_date or (datetime.combine(start_date, start_time) + timedelta(minutes=duration_min)).date()
    t = Trek(site_id=site_id, route_id=route.id, config_version_id=route.config_version_id, start_date=start_date,
             end_date=max(end, start_date), start_time=start_time, expected_duration_min=duration_min)
    db.add(t)
    db.flush()
    emit(db, t)
    return t


def trek_out(t: Trek, route: Route | None = None) -> dict:
    return {"trek_id": t.id, "route_id": route.stable_id if route else None, "start_date": t.start_date,
            "end_date": t.end_date, "start_time": t.start_time.strftime("%H:%M"),
            "expected_duration_min": t.expected_duration_min, "status": t.status}


@router.post("", status_code=201)
def schedule(site_id: uuid.UUID, body: TrekIn, db: Session = Depends(get_session),
             _: Principal = Depends(require("config.edit"))):
    route = published_route(db, site_id, body.route_id)
    if route is None:
        raise problem(422, "unknown_route", "No published route with that ID at this site")
    t = create_trek(db, site_id, route, body.start_date, body.start_time, body.expected_duration_min, body.end_date)
    db.commit()
    return trek_out(t, route)


@router.get("")
def list_treks(site_id: uuid.UUID, date_: date | None = Query(None, alias="date"), db: Session = Depends(get_session),
               _: Principal = Depends(require("dashboard.view"))):
    q = select(Trek, Route).join(Route, Route.id == Trek.route_id).where(Trek.site_id == site_id)
    if date_:
        q = q.where(Trek.start_date <= date_, Trek.end_date >= date_)
    return [trek_out(t, r) for t, r in db.execute(q.order_by(Trek.start_date, Trek.start_time)).all()]

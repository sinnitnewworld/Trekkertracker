"""Multi-day itineraries, stage shifts and camp kits (App API §2.4b, D54, D55, T-MD-1…6, T-MD-10)."""
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, multiday
from ..auth.principal import Principal
from ..auth.security import new_token
from ..db import get_session
from ..models.operations import Alert, ControlPoint, Incident
from ..models.people import GroupStage, Trek, TrekGroup, Trekker, TrekStage
from ..models.platform import DeviceEnrolment
from ..models.site_config import RoutePoint, Zone
from ..perception.zones import label_order
from ..sync.capture import delete_where
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["camps and stages"])


def _trek(db: Session, site_id: uuid.UUID, trek_id: uuid.UUID) -> Trek:
    t = db.get(Trek, trek_id)
    if t is None or t.site_id != site_id:
        raise problem(404, "not_found", "Trek not found")
    return t


class StageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seq: int = Field(ge=1, le=30)
    day: int = Field(ge=1, le=30)
    from_point_id: uuid.UUID
    to_point_id: uuid.UUID
    depart_from: datetime
    depart_to: datetime
    arrive_from: datetime
    arrive_to: datetime


class ItineraryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stages: list[StageIn] = Field(min_length=1, max_length=30)


def _stage_out(s, labels: dict) -> dict:
    return {"seq": s.seq, "day": s.day, "from_point_id": s.from_point_id, "from": labels.get(s.from_point_id),
            "to_point_id": s.to_point_id, "to": labels.get(s.to_point_id), "depart_from": s.depart_from,
            "depart_to": s.depart_to, "arrive_from": s.arrive_from, "arrive_to": s.arrive_to}


@router.get("/treks/{trek_id}/stages")
def get_stages(site_id: uuid.UUID, trek_id: uuid.UUID, group_id: uuid.UUID | None = None,
               db: Session = Depends(get_session), _: Principal = Depends(require("dashboard.view"))):
    """The trek's itinerary and, per group, its own (possibly shifted) stages with roll-call progress."""
    t = _trek(db, site_id, trek_id)
    points = db.scalars(select(RoutePoint).where(RoutePoint.route_id == t.route_id)).all()
    labels = {p.id: p.label for p in points}
    now = datetime.now(UTC)
    q = select(TrekGroup).where(TrekGroup.trek_id == t.id, TrekGroup.direction == "outbound")
    if group_id:
        q = q.where(TrekGroup.id == group_id)
    groups = []
    for g in db.scalars(q.order_by(TrekGroup.code)).all():
        groups.append({"group_id": g.id, "code": g.code, "stages": multiday.progress(db, g, now)})
    db.commit()  # stage copies made on first use
    return {"trek_id": t.id, "stages": [_stage_out(s, labels) for s in multiday.trek_stages(db, t.id)],
            "camps": [{"point_id": p.id, "label": p.label, "kind": p.kind} for p in points
                      if p.kind in ("entry", "camp", "exit")],
            "groups": groups}


@router.put("/treks/{trek_id}/stages")
def put_stages(site_id: uuid.UUID, trek_id: uuid.UUID, body: ItineraryIn, db: Session = Depends(get_session),
               p: Principal = Depends(require("config.edit"))):
    """Sets the itinerary: stage 1 starts at the entry, each stage starts where the last ended, and each ends at a
    camp or the exit. Replacing it is refused once any group has had a camp roll call."""
    t = _trek(db, site_id, trek_id)
    stages = sorted(body.stages, key=lambda s: s.seq)
    pts = {pt.id: pt for pt in db.scalars(select(RoutePoint).where(RoutePoint.route_id == t.route_id)).all()}
    errors = []
    if [s.seq for s in stages] != list(range(1, len(stages) + 1)):
        errors.append("Number the stages 1, 2, 3 … with no gaps")
    for i, s in enumerate(stages):
        a, b = pts.get(s.from_point_id), pts.get(s.to_point_id)
        if a is None or b is None:
            errors.append(f"Stage {s.seq}: both ends must be points on this trek's route")
            continue
        if i == 0 and a.kind != "entry":
            errors.append("Stage 1 must start at the entry")
        if i > 0 and s.from_point_id != stages[i - 1].to_point_id:
            errors.append(f"Stage {s.seq} must start where stage {s.seq - 1} ends")
        if b.kind not in ("camp", "exit"):
            errors.append(f"Stage {s.seq} must end at a camp or the exit")
        if i < len(stages) - 1 and b.kind != "camp":
            errors.append(f"Stage {s.seq} must end at a camp (only the last stage ends at the exit)")
        if not (s.depart_from <= s.depart_to <= s.arrive_to and s.arrive_from <= s.arrive_to
                and s.depart_from <= s.arrive_from):
            errors.append(f"Stage {s.seq}: the times are out of order")
        if i > 0 and s.depart_from < stages[i - 1].arrive_from:
            errors.append(f"Stage {s.seq} departs before stage {s.seq - 1} arrives")
    if errors:
        raise problem(422, "validation_failed", "The itinerary has problems", "; ".join(errors))
    started = db.scalar(select(func.count()).select_from(TrekGroup).where(
        TrekGroup.trek_id == t.id, TrekGroup.id.in_(select(Trekker.group_id).where(Trekker.status == "at_camp"))))
    if started:
        raise problem(409, "trek_started", "Groups are already at camps. Shift stages instead of replacing them.")
    group_ids = select(TrekGroup.id).where(TrekGroup.trek_id == t.id)
    delete_where(db, GroupStage, GroupStage.group_id.in_(group_ids))
    delete_where(db, TrekStage, TrekStage.trek_id == t.id)
    db.flush()
    for s in stages:
        db.add(TrekStage(trek_id=t.id, **s.model_dump()))
    t.end_date = max(t.end_date, stages[-1].arrive_to.date())
    audit.record(db, action="trek.itinerary_set", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trek", entity_id=str(t.id), payload={"stages": len(stages)})
    db.commit()
    labels = {k: v.label for k, v in pts.items()}
    return {"trek_id": t.id, "stages": [_stage_out(s, labels) for s in multiday.trek_stages(db, t.id)]}


class ShiftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_ids: list[uuid.UUID] | None = Field(None, description="Leave out for every group on the trek")
    minutes: int = Field(ge=-24 * 60, le=3 * 24 * 60)
    reason: str = Field(min_length=3, max_length=300)


@router.post("/treks/{trek_id}/stages/{seq}/shift")
def shift_stages(site_id: uuid.UUID, trek_id: uuid.UUID, seq: int, body: ShiftIn, db: Session = Depends(get_session),
                 p: Principal = Depends(require("stage.shift"))):
    """Weather hold or early stop: moves this stage and every later one for the chosen groups (T-MD-4)."""
    t = _trek(db, site_id, trek_id)
    if body.minutes == 0:
        raise problem(422, "validation_failed", "Choose how many minutes to move the stages")
    q = select(TrekGroup).where(TrekGroup.trek_id == t.id, TrekGroup.direction == "outbound")
    if body.group_ids:
        q = q.where(TrekGroup.id.in_(body.group_ids))
    groups = db.scalars(q).all()
    if not groups:
        raise problem(422, "validation_failed", "No groups on this trek to shift")
    now = datetime.now(UTC)
    moved = {g.code: multiday.shift(db, g, seq, body.minutes, body.reason, p.user_id, now) for g in groups}
    if not any(moved.values()):
        raise problem(404, "not_found", f"The trek has no stage {seq}")
    audit.record(db, action="stage.shifted", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trek", entity_id=str(t.id),
                 payload={"from_stage": seq, "minutes": body.minutes, "reason": body.reason, "groups": sorted(moved)})
    db.commit()
    return {"shifted": moved, "minutes": body.minutes}


# ---------------------------------------------------------------- control points (camp kits)

class ControlPointIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern="^(base|camp)$")
    label: str = Field(min_length=2, max_length=80)
    point_id: uuid.UUID | None = None
    zone_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    report_interval_s: int = Field(3600, ge=300, le=24 * 3600)


@router.put("/control-points/{cp_id}")
def put_control_point(site_id: uuid.UUID, cp_id: uuid.UUID, body: ControlPointIn, db: Session = Depends(get_session),
                      p: Principal = Depends(require("site.settings"))):
    """Creates or updates a control point. Each zone belongs to one control point only (T-MD-5)."""
    if body.kind == "camp":
        pt = db.get(RoutePoint, body.point_id) if body.point_id else None
        if pt is None or pt.kind != "camp":
            raise problem(422, "validation_failed", "A camp kit must be placed at a camp on the map")
    others = db.scalars(select(ControlPoint).where(ControlPoint.site_id == site_id, ControlPoint.id != cp_id)).all()
    wanted = {str(z) for z in body.zone_ids}
    for o in others:
        clash = wanted & {str(z) for z in (o.zone_ids or [])}
        if clash:
            names = db.scalars(select(Zone.label).where(Zone.id.in_([uuid.UUID(z) for z in clash]))).all()
            raise problem(409, "zone_taken", f"{', '.join(sorted(names))} already belongs to {o.label}",
                          "Each zone is covered by one control point. Remove it there first.")
    if body.kind == "base" and any(o.kind == "base" for o in others):
        raise problem(409, "base_exists", "This site already has a base station")
    cp = db.get(ControlPoint, cp_id)
    if cp is not None and cp.site_id != site_id:
        raise problem(404, "not_found", "Control point not found")
    if cp is None:
        cp = ControlPoint(id=cp_id, site_id=site_id)
        db.add(cp)
    cp.kind, cp.label, cp.point_id = body.kind, body.label, body.point_id
    cp.zone_ids, cp.report_interval_s = [str(z) for z in body.zone_ids], body.report_interval_s
    audit.record(db, action="control_point.saved", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="control_point", entity_id=str(cp_id), payload={"label": body.label, "zones": len(wanted)})
    db.commit()
    return _cp_out(db, cp, datetime.now(UTC))


@router.post("/control-points/{cp_id}/enrol", status_code=201)
def enrol_control_point(site_id: uuid.UUID, cp_id: uuid.UUID, db: Session = Depends(get_session),
                        p: Principal = Depends(require("site.settings"))):
    """Makes the sync token the camp kit uses to reach this base (shown once). A new token replaces the old."""
    cp = db.get(ControlPoint, cp_id)
    if cp is None or cp.site_id != site_id or cp.kind != "camp":
        raise problem(404, "not_found", "Camp kit not found")
    if cp.node_id:
        old = db.get(DeviceEnrolment, cp.node_id)
        if old is not None and old.revoked_at is None:
            old.revoked_at = datetime.now(UTC)
    token, h = new_token()
    e = DeviceEnrolment(site_id=site_id, kind="camp_kit", label=cp.label, token_hash=h)
    db.add(e)
    db.flush()
    cp.node_id = e.id
    audit.record(db, action="control_point.enrolled", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="control_point", entity_id=str(cp.id))
    db.commit()
    return {"control_point_id": cp.id, "sync_token": token,
            "settings": {"TT_ROLE": "camp", "TT_SITE_ID": str(site_id), "TT_CONTROL_POINT_ID": str(cp.id),
                         "TT_NODE_ID": f"camp-{str(cp.id)[-6:]}"},
            "note": "Set these on the camp kit with TT_CLOUD_URL pointing at this base station. The token is shown "
                    "only now."}


def _cp_out(db: Session, cp: ControlPoint, now: datetime) -> dict:
    pt = db.get(RoutePoint, cp.point_id) if cp.point_id else None
    zone_ids = [uuid.UUID(z) for z in (cp.zone_ids or [])]
    zones = sorted(db.scalars(select(Zone.label).where(Zone.id.in_(zone_ids))).all(), key=label_order) \
        if zone_ids else []
    owned = db.scalars(select(TrekGroup).where(TrekGroup.owner_control_point_id == cp.id)).all()
    present, walking = [], []
    for g in owned:
        members = db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()
        at = sum(1 for m in members if m.status == "at_camp")
        on = sum(1 for m in members if m.status in ("checked_in", "on_trail", "returning"))
        if at:
            present.append({"group_id": g.id, "code": g.code, "people": at})
        elif on:
            walking.append({"group_id": g.id, "code": g.code, "people": on})
    expected = []
    if cp.point_id:
        rows = db.execute(select(GroupStage, TrekGroup).join(TrekGroup, TrekGroup.id == GroupStage.group_id).where(
            GroupStage.to_point_id == cp.point_id, GroupStage.arrive_to >= now - timedelta(hours=12),
            GroupStage.arrive_from <= now + timedelta(hours=24))).all()
        here = {x["group_id"] for x in present}
        expected = [{"group_id": g.id, "code": g.code, "arrive_from": st.arrive_from, "arrive_to": st.arrive_to}
                    for st, g in rows if g.id not in here]
    alerts = db.scalar(select(func.count()).select_from(Alert).where(
        Alert.site_id == cp.site_id, Alert.status.in_(["open", "acknowledged", "escalated"]),
        Alert.zone_id.in_(zone_ids))) if zone_ids else 0
    incidents = db.scalar(select(func.count()).select_from(Incident).join(Alert, Alert.id == Incident.alert_id).where(
        Incident.site_id == cp.site_id, Incident.resolved_at.is_(None), Alert.zone_id.in_(zone_ids))) if zone_ids else 0
    if cp.kind == "base":
        state = "ok"
    elif cp.last_heard_at is None:
        state = "never"
    elif (now - cp.last_heard_at).total_seconds() > cp.report_interval_s:
        state = "no_update"
    else:
        state = "ok"
    return {"id": cp.id, "kind": cp.kind, "label": cp.label, "camp": pt.label if pt else None,
            "point_id": cp.point_id, "zone_ids": cp.zone_ids or [], "zones": zones,
            "report_interval_s": cp.report_interval_s, "last_heard_at": cp.last_heard_at,
            "last_heard_via": cp.last_heard_via, "state": state, "enrolled": cp.node_id is not None,
            "groups_present": present, "groups_walking": walking, "groups_expected": expected,
            "open_alerts": alerts, "open_incidents": incidents}


@router.get("/control-points")
def list_control_points(site_id: uuid.UUID, db: Session = Depends(get_session),
                        _: Principal = Depends(require("dashboard.view"))):
    """Base and camp kits: zones, last heard, groups present and expected, open alerts (T-MD-10)."""
    now = datetime.now(UTC)
    return [_cp_out(db, cp, now) for cp in multiday.control_points(db, site_id)]

"""Group split and merge (T-EDGE-2, D29). A guide picks trekkers into a new group (with `parent_group_id`); each
part is then tracked on its own by the expected-presence engine and the rules. Merge moves everyone back."""
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..codes import next_group_code
from ..db import get_session
from ..models.people import Registration, TrekGroup, Trekker
from .deps import problem, require_any

router = APIRouter(prefix="/app/v1/sites/{site_id}/groups", tags=["on the trail"])
WHO = require_any("checkin.all", "checkin.own_company")
MOVABLE = {"checked_in", "on_trail", "at_camp"}


class SplitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID  # the new group's id, made on the phone, so a retry doesn't split twice
    trekker_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=3, max_length=300)


class MergeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    into_group_id: uuid.UUID


def _group(db: Session, site_id: uuid.UUID, gid: uuid.UUID, p: Principal) -> TrekGroup:
    g = db.get(TrekGroup, gid)
    if g is None or g.site_id != site_id:
        raise problem(404, "not_found", "Group not found")
    if not p.can("checkin.all", site_id):
        reg = db.get(Registration, g.registration_id)
        if reg.operator_account_id not in p.operator_account_ids():
            raise problem(403, "forbidden", "Not your group")
    return g


def _members(db: Session, g: TrekGroup) -> list[Trekker]:
    return db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()


@router.post("/{group_id}/split", status_code=201)
def split(site_id: uuid.UUID, group_id: uuid.UUID, body: SplitIn, db: Session = Depends(get_session),
          p: Principal = Depends(WHO)):
    existing = db.get(TrekGroup, body.id)
    if existing is not None:
        if existing.parent_group_id != group_id:
            raise problem(409, "id_in_use", "That group id is already used")
        return {"group_id": str(existing.id), "code": existing.code, "people": len(_members(db, existing))}
    g = _group(db, site_id, group_id, p)
    members = _members(db, g)
    movers = [m for m in members if m.id in set(body.trekker_ids)]
    if len(movers) != len(set(body.trekker_ids)):
        raise problem(422, "validation_failed", "Everyone moving must be in this group")
    if any(m.status not in MOVABLE for m in movers):
        raise problem(422, "validation_failed", "Only people on the trail can move to a new group")
    if len(movers) == sum(1 for m in members if m.status in MOVABLE):
        raise problem(422, "validation_failed", "Leave at least one person in the original group")
    new = TrekGroup(id=body.id, site_id=site_id, trek_id=g.trek_id, registration_id=g.registration_id,
                    parent_group_id=g.id, code=next_group_code(db, g.trek_id), partner_label=g.partner_label,
                    direction=g.direction, exit_target_point_id=g.exit_target_point_id,
                    expected_size=sum(1 for m in movers if m.role == "trekker"))
    db.add(new)
    db.flush()
    for m in movers:
        m.group_id = new.id
    g.expected_size = max(0, g.expected_size - new.expected_size)
    audit.record(db, action="group.split", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trek_group", entity_id=str(g.id),
                 payload={"new_group": str(new.id), "people": len(movers), "reason": body.reason})
    db.commit()
    return {"group_id": str(new.id), "code": new.code, "people": len(movers), "from": g.code}


@router.post("/{group_id}/merge")
def merge(site_id: uuid.UUID, group_id: uuid.UUID, body: MergeIn, db: Session = Depends(get_session),
          p: Principal = Depends(WHO)):
    g = _group(db, site_id, group_id, p)
    into = _group(db, site_id, body.into_group_id, p)
    if g.id == into.id or g.trek_id != into.trek_id or g.registration_id != into.registration_id:
        raise problem(422, "validation_failed", "Groups can be merged only within the same booking on the same trek")
    moved = _members(db, g)
    for m in moved:
        m.group_id = into.id
    into.expected_size += g.expected_size
    g.expected_size = 0
    audit.record(db, action="group.merge", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trek_group", entity_id=str(into.id), payload={"merged": str(g.id), "people": len(moved)})
    db.commit()
    return {"group_id": str(into.id), "code": into.code, "people": len(_members(db, into)), "merged": g.code}

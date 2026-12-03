"""Multi-day treks: stages between camps, roll calls and stage shifts (D54, T-MD-1…4), and which control point
(base station or camp kit) is responsible for each group (D55, T-MD-5).

A trek with stages is planned day by day: stage n runs from one point (the entry or a camp) to the next (a camp or
the exit), with a departure window and an arrival window. Each group gets its own copy of the stages, so a weather
hold for one group doesn't move the others. Roll calls are scans at the camp: `camp_in` on arrival, `camp_out` on
departure. Everyone in the group, staff included, must be in the arrival roll call before the window closes;
anyone missing is overdue (A6). A planned night at a camp is never "not moving".
"""
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import audit
from .models.operations import ControlPoint
from .models.people import GroupStage, TrekGroup, Trekker, TrekStage
from .models.site_config import RoutePoint

ARRIVE = {"camp": "camp_in", "exit": "check_out"}


def trek_stages(db: Session, trek_id: uuid.UUID) -> list[TrekStage]:
    return db.scalars(select(TrekStage).where(TrekStage.trek_id == trek_id).order_by(TrekStage.seq)).all()


def has_stages(db: Session, trek_id: uuid.UUID) -> bool:
    return db.scalar(select(TrekStage.id).where(TrekStage.trek_id == trek_id).limit(1)) is not None


def group_stages(db: Session, g: TrekGroup) -> list[GroupStage]:
    """The group's own itinerary, copied from the trek's the first time it is needed (T-MD-1)."""
    rows = db.scalars(select(GroupStage).where(GroupStage.group_id == g.id).order_by(GroupStage.seq)).all()
    if rows or g.direction == "return":
        return rows
    for st in trek_stages(db, g.trek_id):
        # The same id on every node, so copies made separately at the base and at a camp kit merge as one row.
        db.add(GroupStage(id=uuid.uuid5(g.id, f"stage:{st.seq}"), group_id=g.id, seq=st.seq, from_point_id=st.from_point_id, to_point_id=st.to_point_id,
                          depart_from=st.depart_from, depart_to=st.depart_to, arrive_from=st.arrive_from,
                          arrive_to=st.arrive_to))
    db.flush()
    return db.scalars(select(GroupStage).where(GroupStage.group_id == g.id).order_by(GroupStage.seq)).all()


def scanned_at_point(db: Session, ids: list[uuid.UUID], point_id: uuid.UUID, kind: str) -> dict[uuid.UUID, datetime]:
    """trekker_id → latest scan of this kind at this point."""
    if not ids:
        return {}
    if kind == "check_out":  # the exit: any check-out counts, wherever the guide scanned it
        q = "SELECT trekker_id, max(scanned_at) FROM tracking.scan_event WHERE kind = 'check_out' " \
            "AND trekker_id = ANY(:ids) GROUP BY trekker_id"
    else:
        q = "SELECT trekker_id, max(scanned_at) FROM tracking.scan_event WHERE kind = :k AND point_id = :p " \
            "AND trekker_id = ANY(:ids) GROUP BY trekker_id"
    return dict(db.execute(text(q), {"k": kind, "p": point_id, "ids": ids}).all())


def _people(db: Session, g: TrekGroup) -> list[Trekker]:
    """Everyone who should answer the roll call: the group's members who haven't left the trek."""
    return [m for m in db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()
            if m.status in ("checked_in", "on_trail", "at_camp", "returning", "checked_out")]


def progress(db: Session, g: TrekGroup, now: datetime) -> list[dict]:
    """Each stage of the group with its windows, roll calls and state:
    done · at_camp (arrived, not yet left) · walking · waiting (before departure) · late · ended."""
    people = _people(db, g)
    everyone = [m.id for m in people]
    active = [m.id for m in people if m.status != "checked_out"]
    out = []
    points = {}

    def pt(pid):
        if pid not in points:
            points[pid] = db.get(RoutePoint, pid) if pid else None
        return points[pid]

    for st in group_stages(db, g):
        to = pt(st.to_point_id)
        frm = pt(st.from_point_id)
        arrive_kind = ARRIVE.get(to.kind, "camp_in") if to else "camp_in"
        # The exit roll call is everyone checking out; a camp roll call is everyone still on the trek.
        ids = everyone if arrive_kind == "check_out" else active
        arrived = scanned_at_point(db, ids, st.to_point_id, arrive_kind)
        left = scanned_at_point(db, ids, st.from_point_id, "camp_out") if frm is not None and frm.kind == "camp" \
            else {}
        done = bool(ids) and len(arrived) == len(ids)
        if done:
            state = "done"
        elif not active:
            state = "ended"  # everyone has left the trek (checked out early, or evacuated)
        elif now > st.arrive_to:
            state = "late"
        elif left or (frm is not None and frm.kind != "camp" and st.depart_from and now >= st.depart_from):
            state = "walking"
        else:
            state = "waiting"
        out.append({"seq": st.seq, "from": frm.label if frm else None, "from_point_id": st.from_point_id,
                    "to": to.label if to else None, "to_point_id": st.to_point_id, "to_kind": to.kind if to else None,
                    "depart_from": st.depart_from, "depart_to": st.depart_to, "arrive_from": st.arrive_from,
                    "arrive_to": st.arrive_to, "shift_reason": st.shift_reason, "shifted_at": st.shifted_at,
                    "people": len(ids), "left": len(left), "arrived": len(arrived),
                    "arrived_at": max(arrived.values()) if done else None, "state": state})
    # Seen further along (a later roll call or departure) means the earlier stages were walked, even if this node
    # never got those roll calls: a camp kit only knows its own camp's until the merge.
    for i in range(len(out) - 2, -1, -1):
        later = out[i + 1]
        if out[i]["state"] in ("late", "walking", "waiting") and (later["arrived"] or later["left"]
                                                                   or later["state"] == "done"):
            out[i]["state"] = "done"
    # A group that has arrived at a camp and not left for the next stage is "at camp".
    for i, s in enumerate(out):
        if s["state"] == "done" and s["to_kind"] == "camp" and i + 1 < len(out) and out[i + 1]["left"] == 0 \
                and out[i + 1]["state"] != "done":
            s["state"] = "at_camp"
    return out


def overdue(db: Session, g: TrekGroup, active: list[Trekker], now: datetime, p: dict, route_id) -> list:
    """A6 for a staged trek: the first stage whose arrival roll call is incomplete after its window, and a missed
    departure roll call (a warning: the group may simply still be at the camp)."""
    from .rules.alerts import Candidate  # noqa: PLC0415

    ids = [m.id for m in active]
    if not ids:
        return []
    for s in progress(db, g, now):
        if s["state"] in ("done", "at_camp", "ended"):
            continue
        to = db.get(RoutePoint, s["to_point_id"])
        if s["state"] == "late":
            # Recent GPS at or past the camp counts as arrived; the roll call will follow.
            beyond = db.scalar(text("""
                SELECT 1 FROM tracking.position_fix f, site_config.route r, site_config.route_point pt
                WHERE r.id = :r AND pt.id = :pt AND (f.group_id = :g OR f.trekker_id = ANY(:ids))
                  AND f.fixed_at >= :since
                  AND ST_LineLocatePoint(r.geom, f.geom) >= ST_LineLocatePoint(r.geom, pt.geom) - 0.01 LIMIT 1"""),
                {"r": route_id, "g": g.id, "ids": ids, "since": now - timedelta(minutes=p["gps_recent_min"]),
                 "pt": to.id})
            if beyond:
                return []
            late = int((now - s["arrive_to"]).total_seconds() // 60)
            sev = "critical" if late >= p["critical_after_min"] else "warning"
            if s["arrived"]:
                return [Candidate("A6", sev, f"overdue:{g.id}:stage{s['seq']}:partial",
                                  f"{s['people'] - s['arrived']} of {s['people']} in {g.code} missed the roll call "
                                  f"at {s['to']}", [g.id])]
            return [Candidate("A6", sev, f"overdue:{g.id}:stage{s['seq']}",
                              f"{g.code} is {late} min late at {s['to']}", [g.id])]
        frm = db.get(RoutePoint, s["from_point_id"]) if s["from_point_id"] else None
        if frm is not None and frm.kind == "camp" and s["depart_to"] and now > s["depart_to"] \
                and s["left"] < s["people"]:
            if s["left"]:
                return [Candidate("A6", "warning", f"notleft:{g.id}:stage{s['seq']}:partial",
                                  f"{s['people'] - s['left']} of {s['people']} in {g.code} missed the departure "
                                  f"roll call at {s['from']}", [g.id])]
            return [Candidate("A6", "warning", f"notleft:{g.id}:stage{s['seq']}",
                              f"{g.code} has not left {s['from']} (departure roll call missing)", [g.id])]
        return []
    return []


def shift(db: Session, g: TrekGroup, from_seq: int, minutes: int, reason: str, user_id, now: datetime) -> int:
    """Moves this stage and every later one by `minutes` (a weather hold is positive, an early stop can be
    negative). Returns how many stages moved. Overdue rules follow the new times (T-MD-4)."""
    d = timedelta(minutes=minutes)
    moved = 0
    for st in group_stages(db, g):
        if st.seq < from_seq:
            continue
        st.arrive_from, st.arrive_to = st.arrive_from + d, st.arrive_to + d
        if st.depart_from:
            st.depart_from, st.depart_to = st.depart_from + d, st.depart_to + d
        st.shift_reason, st.shifted_at, st.shifted_by = reason, now, user_id
        moved += 1
    return moved


# ---------------------------------------------------------------- control points (T-MD-5)

def control_points(db: Session, site_id: uuid.UUID) -> list[ControlPoint]:
    return db.scalars(select(ControlPoint).where(ControlPoint.site_id == site_id).order_by(ControlPoint.kind,
                                                                                         ControlPoint.label)).all()


def owner_of(db: Session, g: TrekGroup, cps: list[ControlPoint], now: datetime) -> ControlPoint | None:
    """The control point responsible for the group: the camp it is at, else the one whose zones it is in."""
    if not cps:
        return None
    members = db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()
    if any(m.status == "at_camp" for m in members):
        pid = db.scalar(text("""
            SELECT s.point_id FROM tracking.scan_event s JOIN identity.trekker t ON t.id = s.trekker_id
            WHERE t.group_id = :g AND s.kind = 'camp_in' ORDER BY s.scanned_at DESC LIMIT 1"""), {"g": g.id})
        for cp in cps:
            if pid and cp.point_id == pid:
                return cp
    from .perception.zones import group_zone  # noqa: PLC0415

    zone = group_zone(db, g, now)
    if zone is not None:
        for cp in cps:
            if str(zone) in {str(z) for z in (cp.zone_ids or [])}:
                return cp
    return next((cp for cp in cps if cp.kind == "base"), None)


def update_owners(db: Session, site_id: uuid.UUID, groups: list[TrekGroup], now: datetime) -> None:
    """Records hand-overs between control points (audited), so each node knows which groups are its own."""
    cps = control_points(db, site_id)
    if not cps:
        return
    labels = {cp.id: cp.label for cp in cps}
    for g in groups:
        cp = owner_of(db, g, cps, now)
        new = cp.id if cp else None
        if new != g.owner_control_point_id:
            old = g.owner_control_point_id
            g.owner_control_point_id = new
            audit.record(db, action="group.handover", actor_kind="system", actor_id="rules", site_id=site_id,
                         entity="trek_group", entity_id=str(g.id),
                         payload={"group": g.code, "from": labels.get(old), "to": labels.get(new)})


def runs_here(g: TrekGroup, cps_by_id: dict, me: str) -> bool:
    """Only the responsible node runs a group's rules (T-MD-5). A camp kit runs its own groups; the base runs
    every group that no camp kit owns."""
    owner = cps_by_id.get(g.owner_control_point_id) if g.owner_control_point_id else None
    if me:
        return owner is not None and str(owner.id) == me
    return owner is None or owner.kind == "base"

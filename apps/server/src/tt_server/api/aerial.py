"""Drones, patrols, the planner, uploads, observations, live overlay and the station map (R1 step 7).

App API §2.7–2.9, realtime API `overlay.frame`, device and media API §4.2.
"""
import base64
import pathlib
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

import segno
from fastapi import APIRouter, Depends, Header, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import audit, weather
from ..aerial import planner, search
from ..aerial.patrols import (Blocked, current_conditions, drone_stream_code, end_patrol, new_live_source, short_stream_url,
                              start_checks, stream_addresses,
                              weather_problems)
from ..aerial.profiles import PROFILES, RELAY_MASKS, limits, profile_for
from ..auth.principal import Principal, load_principal
from ..auth.security import token_hash
from ..config import get_settings
from ..db import get_session
from ..models.operations import (
    Drone, Evidence, Observation, Patrol, Pilot, PlannerInstruction, Upload, VideoSource, ZoneCheck)
from ..models.platform import AuthSession, Site, User
from ..perception import overlay, second_look
from ..perception.checks import (COVERAGE, a1_conf, count_people, manual_check, not_rejected, sure_tracks,
                                 zone_check_for_instruction)
from ..perception.frames import capture_args
from ..perception.uploads import upload_dir
from ..perception.zones import zone_statuses
from .deps import COOKIE, problem, require, require_any

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["aerial"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _now() -> datetime:
    return datetime.now(UTC)


def _site(db: Session, site_id: uuid.UUID) -> Site:
    site = db.get(Site, site_id)
    if site is None:
        raise problem(404, "not_found", "Site not found")
    return site


# ------------------------------------------------------------------ drones and pilots


def _drone_out(d: Drone, now: datetime) -> dict:
    prof = d.capability_profile or profile_for(d.model)
    return {"id": d.id, "label": d.label, "model": d.model, "tier": prof.get("tier"),
            "registration_ref": d.registration_ref, "permission_valid_until": d.permission_valid_until,
            "registration_valid": d.permission_valid_until is not None and d.permission_valid_until >= now,
            "telemetry": prof.get("telemetry"), "placement": prof.get("placement"), "camera": prof.get("camera"),
            "max_flight_min": prof.get("max_flight_min"), "category": prof.get("category_in"),
            "needs_observer_with_goggles": bool(prof.get("fpv_goggles_need_observer")),
            "relay_mask": prof.get("relay_mask"), "limits": limits(prof),
            "limits_verified": not any(isinstance(v, str) and v.startswith("verify")
                                       for v in (prof.get("limits") or {}).values())}


@router.get("/drones")
def list_drones(site_id: uuid.UUID, db: Session = Depends(get_session),
                _: Principal = Depends(require("dashboard.view"))):
    now = _now()
    return [_drone_out(d, now) for d in db.scalars(select(Drone).where(Drone.site_id == site_id)
                                                     .order_by(Drone.label)).all()]


class DroneIn(Strict):
    label: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=80)
    registration_ref: str | None = Field(default=None, max_length=60)
    permission_valid_until: datetime | None = None


@router.get("/drone-models")
def drone_models(site_id: uuid.UUID, _: Principal = Depends(require("dashboard.view"))):
    return {"models": list(PROFILES), "relay_masks": list(RELAY_MASKS)}


@router.post("/drones", status_code=201)
def add_drone(site_id: uuid.UUID, body: DroneIn, db: Session = Depends(get_session),
              p: Principal = Depends(require("config.edit"))):
    d = Drone(site_id=site_id, label=body.label, model=body.model, capability_profile=profile_for(body.model),
              registration_ref=body.registration_ref, permission_valid_until=body.permission_valid_until)
    db.add(d)
    db.flush()
    audit.record(db, action="drone.add", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="drone", entity_id=str(d.id))
    db.commit()
    return _drone_out(d, _now())


class PilotIn(Strict):
    rpc_ref: str | None = Field(default=None, max_length=60)
    valid_until: datetime | None = None


@router.get("/pilots/me")
def my_pilot(site_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(require("patrol.fly"))):
    pl = db.scalars(select(Pilot).where(Pilot.user_id == p.user_id)).first()
    user = db.get(User, p.user_id)
    return {"name": user.display_name, "rpc_ref": pl.rpc_ref if pl else None,
            "valid_until": pl.valid_until if pl else None}


@router.put("/pilots/me")
def set_my_pilot(site_id: uuid.UUID, body: PilotIn, db: Session = Depends(get_session),
                 p: Principal = Depends(require("patrol.fly"))):
    pl = db.scalars(select(Pilot).where(Pilot.user_id == p.user_id)).first()
    if pl is None:
        pl = Pilot(user_id=p.user_id)
        db.add(pl)
    pl.rpc_ref, pl.valid_until = body.rpc_ref, body.valid_until
    audit.record(db, action="pilot.certificate", actor_kind="user", actor_id=str(p.user_id), site_id=site_id)
    db.commit()
    return {"rpc_ref": pl.rpc_ref, "valid_until": pl.valid_until}


# ------------------------------------------------------------------ patrols


class Conditions(Strict):
    rain: Literal["none", "light", "heavy"] = "none"
    wind_ms: float = Field(ge=0, le=60)
    temp_c: float = Field(ge=-40, le=60)


class PatrolIn(Strict):
    drone_id: uuid.UUID
    mode: Literal["manual", "assisted"] = "assisted"
    zone_ids: list[uuid.UUID] = []
    observer_name: str | None = Field(default=None, max_length=120)
    goggles: bool = False
    battery_pct: int | None = None
    conditions: Conditions | None = None
    video: Literal["stream", "capture"] = "stream"
    capture_input: str | None = Field(default=None, max_length=200)


def _patrol_out(db: Session, pt: Patrol, now: datetime) -> dict:
    drone = db.get(Drone, pt.drone_id)
    pilot = db.get(Pilot, pt.pilot_id)
    user = db.get(User, pilot.user_id) if pilot else None
    sources = db.scalars(select(VideoSource).where(VideoSource.patrol_id == pt.id)
                         .order_by(VideoSource.created_at)).all()
    return {"id": pt.id, "drone": {"id": drone.id, "label": drone.label, "model": drone.model},
            "pilot": user.display_name if user else None, "observer_name": pt.observer_name, "mode": pt.mode,
            "status": pt.status, "started_at": pt.started_at, "ended_at": pt.ended_at,
            "battery_start_pct": pt.battery_start_pct, "conditions": pt.conditions,
            "video_sources": [{"id": v.id, "kind": v.kind, "status": v.status, "latency_ms": v.latency_ms,
                               "fps": v.fps, "last_frame_at": v.last_frame_at, "capture_input": v.capture_input}
                              for v in sources],
            "battery": planner.battery_advice(db, pt, None, 0, now) if pt.status == "active" else None}


@router.get("/patrols")
def list_patrols(site_id: uuid.UUID, active: bool = False, db: Session = Depends(get_session),
                 _: Principal = Depends(require("dashboard.view"))):
    q = select(Patrol).where(Patrol.site_id == site_id)
    if active:
        q = q.where(Patrol.status == "active")
    now = _now()
    return [_patrol_out(db, pt, now) for pt in db.scalars(q.order_by(Patrol.started_at.desc()).limit(50)).all()]


@router.post("/patrols", status_code=201)
def start_patrol(site_id: uuid.UUID, body: PatrolIn, db: Session = Depends(get_session),
                 p: Principal = Depends(require("patrol.fly"))):
    now = _now()
    site = _site(db, site_id)
    drone = db.get(Drone, body.drone_id)
    if drone is None or drone.site_id != site_id:
        raise problem(404, "not_found", "Drone not found")
    pilot = db.scalars(select(Pilot).where(Pilot.user_id == p.user_id)).first()
    busy = db.scalars(select(Patrol).where(Patrol.drone_id == drone.id, Patrol.status == "active")).first()
    if busy is not None:
        raise problem(409, "drone_busy", f"{drone.label} is already on a patrol")
    cond = current_conditions(site, body.conditions.model_dump() if body.conditions else None, now)
    try:
        warnings = start_checks(db, site, drone, pilot, observer=body.observer_name, goggles=body.goggles,
                                conditions=cond, battery_pct=body.battery_pct, now=now)
    except Blocked as b:
        raise problem(423, "patrol_start_blocked", b.detail, "; ".join(b.items)) from None
    if body.video == "capture":
        try:
            capture_args(body.capture_input or "")
        except ValueError:
            raise problem(422, "bad_capture_input", "Choose a capture device, e.g. avfoundation:1") from None
    if pilot is None:
        pilot = Pilot(user_id=p.user_id)
        db.add(pilot)
        db.flush()
    prof = drone.capability_profile or profile_for(drone.model)
    pt = Patrol(site_id=site_id, drone_id=drone.id, pilot_id=pilot.id, observer_name=body.observer_name,
                mode=body.mode, zone_ids=[str(z) for z in body.zone_ids], battery_start_pct=body.battery_pct,
                conditions=cond, status="active", started_at=now)
    db.add(pt)
    db.flush()
    out = {"patrol_id": pt.id, "warnings": warnings,
           "approved_relay_apps": (site.settings or {}).get("approved_relay_apps", [])}
    camera = "perspective"  # the Avata 360 flies in single-lens mode until .OSV conversion is solved (TQ8)
    if body.video == "capture":
        vs = VideoSource(patrol_id=pt.id, kind="window", relay_mask=prof.get("relay_mask"), camera=camera,
                         capture_input=body.capture_input, status="waiting")
        db.add(vs)
        db.flush()
        out |= {"video_source_id": vs.id, "capture_input": body.capture_input,
                "start_command": f"tt-vision capture --source {vs.id}"}
    else:
        vs, key = new_live_source(db, pt, prof.get("relay_mask"), camera)
        out |= {"video_source_id": vs.id, "stream_key": key, **stream_addresses(vs.id, key)}
        short = short_stream_url(drone_stream_code(db, drone))
        out |= {"short_rtmp_url": short, "qr_svg": segno.make(short, error="m").svg_data_uri(scale=4, border=2)}
    audit.record(db, action="patrol.start", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="patrol", entity_id=str(pt.id), payload={"drone": str(drone.id), "conditions": cond})
    db.commit()
    return out


@router.get("/patrols/{patrol_id}/short-address")
def patrol_short_address(site_id: uuid.UUID, patrol_id: uuid.UUID, db: Session = Depends(get_session),
                         _: Principal = Depends(require("patrol.fly"))):
    """The drone's short stream address for an active patrol, for a pilot page that started it before short
    addresses existed (or lost what the start returned). Pilots only: the code is the stream's key."""
    pt = _patrol(db, site_id, patrol_id)
    if pt.status != "active":
        raise problem(409, "patrol_not_active", "The patrol has ended")
    short = short_stream_url(drone_stream_code(db, db.get(Drone, pt.drone_id)))
    db.commit()
    return {"short_rtmp_url": short, "qr_svg": segno.make(short, error="m").svg_data_uri(scale=4, border=2)}


def _patrol(db: Session, site_id: uuid.UUID, patrol_id: uuid.UUID) -> Patrol:
    pt = db.get(Patrol, patrol_id)
    if pt is None or pt.site_id != site_id:
        raise problem(404, "not_found", "Patrol not found")
    return pt


@router.post("/patrols/{patrol_id}/end")
def stop_patrol(site_id: uuid.UUID, patrol_id: uuid.UUID, db: Session = Depends(get_session),
                p: Principal = Depends(require("patrol.fly"))):
    pt = _patrol(db, site_id, patrol_id)
    if pt.status != "active":
        raise problem(409, "not_active", "This patrol has already ended")
    end_patrol(db, pt)
    audit.record(db, action="patrol.end", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="patrol", entity_id=str(pt.id))
    db.commit()
    return _patrol_out(db, pt, _now())


class BatteryIn(Strict):
    pct: int = Field(ge=1, le=100)


@router.post("/patrols/{patrol_id}/battery")
def battery(site_id: uuid.UUID, patrol_id: uuid.UUID, body: BatteryIn, db: Session = Depends(get_session),
            _: Principal = Depends(require("patrol.fly"))):
    """New battery level (e.g. after a battery swap). The estimate counts down from here."""
    pt = _patrol(db, site_id, patrol_id)
    pt.battery_start_pct = body.pct
    pt.conditions = {**(pt.conditions or {}), "battery_at": _now().isoformat()}
    db.commit()
    return planner.battery_advice(db, pt, None, 0, _now())


# ------------------------------------------------------------------ planner (assisted mode)


@router.get("/planner/next")
def planner_next(site_id: uuid.UUID, patrol_id: uuid.UUID, db: Session = Depends(get_session),
                 _: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    pt = _patrol(db, site_id, patrol_id)
    if pt.status != "active":
        raise problem(409, "not_active", "This patrol has ended")
    nxt = planner.next_instruction(db, pt)
    db.commit()
    return {"instruction": nxt, "battery": planner.battery_advice(db, pt, None, 0, _now())}


@router.get("/planner/flight-plan")
def flight_plan(site_id: uuid.UUID, drone_id: uuid.UUID, battery_pct: int = 100, temp_c: float | None = None,
                db: Session = Depends(get_session), _: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    """How many zones one battery covers, before take-off (F-DRN-7)."""
    d = db.get(Drone, drone_id)
    if d is None or d.site_id != site_id:
        raise problem(404, "not_found", "Drone not found")
    if not 1 <= battery_pct <= 100:
        raise problem(422, "validation_failed", "Battery must be 1–100 %")
    if temp_c is None:
        temp_c = ((db.get(Site, site_id).settings or {}).get("weather") or {}).get("temp_c")
    return planner.flight_plan(db, site_id, d, battery_pct, temp_c, _now())


@router.get("/weather")
def get_weather(site_id: uuid.UUID, db: Session = Depends(get_session),
                _: Principal = Depends(require_any("patrol.fly", "dashboard.view"))):
    """The cached forecast (F-OPS-2), its age, and whether each drone may fly in it."""
    site = db.get(Site, site_id)
    out = weather.status(site, _now())
    cond = current_conditions(site, None, _now())
    out["drones"] = [{"drone_id": d.id, "label": d.label,
                      "problems": weather_problems(d.capability_profile or profile_for(d.model), cond) if cond else None}
                     for d in db.scalars(select(Drone).where(Drone.site_id == site_id).order_by(Drone.label)).all()]
    return out


@router.post("/weather/refresh")
def refresh_weather(site_id: uuid.UUID, db: Session = Depends(get_session),
                    _: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    site = db.get(Site, site_id)
    res = weather.refresh(db, site, _now(), force=True)
    db.commit()
    return {**res, **weather.status(site, _now())}


@router.get("/planner/queue")
def planner_queue(site_id: uuid.UUID, db: Session = Depends(get_session),
                  _: Principal = Depends(require("dashboard.view"))):
    return [{"zone_id": z["zone_id"], "label": z["label"], "priority": z["priority"], "status": z["status"],
             "expected": z["expected"], "reinspect": z["reinspect"]} for z in planner.priorities(db, site_id, _now())]


def _instruction(db: Session, site_id: uuid.UUID, ins_id: uuid.UUID) -> tuple[PlannerInstruction, Patrol]:
    ins = db.get(PlannerInstruction, ins_id)
    pt = db.get(Patrol, ins.patrol_id) if ins else None
    if ins is None or pt.site_id != site_id:
        raise problem(404, "not_found", "Instruction not found")
    return ins, pt


class StartIn(Strict):
    at_instructed_point: bool = True


@router.post("/planner/instructions/{ins_id}/start")
def scan_start(site_id: uuid.UUID, ins_id: uuid.UUID, body: StartIn, db: Session = Depends(get_session),
               p: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    """Start scan (T-TD-3): pressed by the pilot or observer on the pilot page, or by the operator."""
    ins, pt = _instruction(db, site_id, ins_id)
    if ins.status != "issued":
        raise problem(409, "wrong_state", "This scan has already started or finished")
    ins.status, ins.scan_started_at, ins.at_instructed_point = "scanning", _now(), body.at_instructed_point
    audit.record(db, action="scan.start", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="planner_instruction", entity_id=str(ins.id),
                 payload={"at_instructed_point": body.at_instructed_point})
    db.commit()
    return planner.as_dict(db, ins, pt, _now())


class DoneIn(Strict):
    coverage: Literal["whole", "most", "part"] = "most"


@router.post("/planner/instructions/{ins_id}/done")
def scan_done(site_id: uuid.UUID, ins_id: uuid.UUID, body: DoneIn, db: Session = Depends(get_session),
              p: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    """Ends a scan. A zone scan returns "found X of Y expected"; if people are missing, the pilot is kept on the zone
    with a widening search (ring 1 at once). A finished search ring returns how many people the AI saw on it and the
    next, wider ring, unless the battery estimate says to come back."""
    ins, pt = _instruction(db, site_id, ins_id)
    if ins.status != "scanning":
        raise problem(409, "wrong_state", "Start the scan first")
    now = _now()
    ins.status, ins.done_at, ins.coverage_fraction = "done", now, COVERAGE[body.coverage]
    db.flush()
    # D80: the station looks at this scan again from its recording, more thoroughly, and may revise the count.
    second_look.queue(db, pt, ins.scan_started_at or now, now, "scan", ins)
    if ins.kind == "search":
        return _ring_done(db, ins, pt, p, now)
    zc = zone_check_for_instruction(db, ins)
    result = search_ins = None
    if zc is not None:
        status = next((z for z in zone_statuses(db, site_id, now) if z["zone_id"] == ins.zone_id), None) or {}
        expected = status.get("expected", 0)
        missing = max(expected - zc.people_count, 0)
        origin = search.drone_origin(db, pt, now)
        result = {"zone": status.get("label", ""), "seen": zc.people_count, "expected": expected,
                  "missing": missing, "coverage_fraction": zc.coverage_fraction,
                  "groups": [{"group_label": g["code"], "count": g["people"]} for g in status.get("groups", [])],
                  "last_known": search.last_known(db, status.get("groups", []), now, origin) if missing else []}
        if missing:
            search_ins = search.start_search(db, pt, ins, missing, result["last_known"], now)
            audit.record(db, action="search.start", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                         entity="planner_instruction", entity_id=str(search_ins.id),
                         payload={"zone_id": str(ins.zone_id), "seen": zc.people_count, "expected": expected})
    db.commit()
    return {"zone_check": {"zone_id": zc.zone_id, "people_count": zc.people_count,
                           "coverage_fraction": zc.coverage_fraction, "checked_at": zc.checked_at} if zc else None,
            "note": None if zc else "Not counted: the drone was not at the instructed point. Tag the zone by hand.",
            "result": result,
            "search": planner.as_dict(db, search_ins, pt, now) if search_ins is not None else None}


def _ring_done(db: Session, ins: PlannerInstruction, pt: Patrol, p: Principal, now: datetime) -> dict:
    conf = a1_conf(db, pt.site_id)
    ins.people_seen = count_people(sure_tracks(not_rejected(db, list(db.scalars(select(Observation).where(
        Observation.instruction_id == ins.id, Observation.cls == "person")).all())), conf))
    label = next((z["label"] for z in zone_statuses(db, pt.site_id, now) if z["zone_id"] == ins.zone_id), "")
    audit.record(db, action="search.ring_done", actor_kind="user", actor_id=str(p.user_id), site_id=pt.site_id,
                 entity="planner_instruction", entity_id=str(ins.id),
                 payload={"ring": ins.search_ring, "people_seen": ins.people_seen})
    nxt = search.next_ring(db, ins)
    lon, lat = search.target_of(db, nxt)
    advice = planner.battery_advice(db, pt, (lon, lat), nxt.scan_s, now)
    stopped = None
    if advice["return_now"]:
        nxt.status, nxt.done_at, nxt.skip_reason = "skipped", now, "battery"
        search.unresolved(db, pt, ins, label, "battery low", now)
        stopped = advice["reason"]
    db.commit()
    return {"zone_check": None, "note": None,
            "ring": {"ring": ins.search_ring, "people_seen": ins.people_seen, "missing": ins.missing},
            "search": None if stopped else planner.as_dict(db, nxt, pt, now), "stopped": stopped}


@router.post("/planner/instructions/{ins_id}/found")
def search_found(site_id: uuid.UUID, ins_id: uuid.UUID, db: Session = Depends(get_session),
                 p: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    """The pilot found the missing people: the search ends and the planner moves on."""
    ins, pt = _instruction(db, site_id, ins_id)
    if ins.kind != "search" or ins.status not in ("issued", "scanning"):
        raise problem(409, "wrong_state", "There is no search running here")
    ins.status, ins.done_at, ins.skip_reason = "done", _now(), "found"
    audit.record(db, action="search.found", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="planner_instruction", entity_id=str(ins.id),
                 payload={"zone_id": str(ins.zone_id), "ring": ins.search_ring, "missing": ins.missing})
    db.commit()
    return {"status": "found"}


class SkipIn(Strict):
    reason: str = Field(min_length=2, max_length=200)


@router.post("/planner/instructions/{ins_id}/skip")
def scan_skip(site_id: uuid.UUID, ins_id: uuid.UUID, body: SkipIn, db: Session = Depends(get_session),
              p: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    """Skips a scan, or stops a search. A search stopped before the people were found warns the control room."""
    ins, pt = _instruction(db, site_id, ins_id)
    if ins.status not in ("issued", "scanning"):
        raise problem(409, "wrong_state", "This scan has already finished")
    now = _now()
    ins.status, ins.skip_reason, ins.done_at = "skipped", body.reason, now
    if ins.kind == "search":
        label = next((z["label"] for z in zone_statuses(db, site_id, now) if z["zone_id"] == ins.zone_id), "")
        search.unresolved(db, pt, ins, label, body.reason, now)
        audit.record(db, action="search.stop", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                     entity="planner_instruction", entity_id=str(ins.id),
                     payload={"reason": body.reason, "ring": ins.search_ring})
    db.commit()
    return {"status": "skipped"}


@router.get("/patrols/{patrol_id}/leads")
def patrol_leads(site_id: uuid.UUID, patrol_id: uuid.UUID, db: Session = Depends(get_session),
                 _: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    """Places worth flying to (possible falls, a group seen apart), with bearing and distance from the drone."""
    pt = _patrol(db, site_id, patrol_id)
    return search.leads(db, pt, _now())


class LeadAnswerIn(Strict):
    kind: Literal["alert", "observation"]
    answer: Literal["found", "not_here"]


@router.post("/patrols/{patrol_id}/leads/{lead_id}/answer", status_code=201)
def answer_lead(site_id: uuid.UUID, patrol_id: uuid.UUID, lead_id: uuid.UUID, body: LeadAnswerIn,
                db: Session = Depends(get_session), p: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    """"Found them" or "Not here, keep searching". Kept as a label on the detection; the alert itself stays for the
    control room to close."""
    pt = _patrol(db, site_id, patrol_id)
    lab = search.answer_lead(db, pt, body.kind, lead_id, body.answer, p.user_id)
    if lab is None:
        raise problem(404, "not_found", "Lead not found")
    audit.record(db, action=f"lead.{body.answer}", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity=body.kind, entity_id=str(lead_id), payload={"patrol_id": str(pt.id)})
    db.commit()
    return {"id": lab.id, "label": lab.label}


class ManualCheckIn(Strict):
    video_source_id: uuid.UUID
    start: datetime = Field(alias="from")
    end: datetime = Field(alias="to")
    coverage: Literal["whole", "most", "part"] = "most"
    note: str | None = Field(default=None, max_length=300)
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


@router.post("/zones/{zone_id}/manual-check", status_code=201)
def zone_manual_check(site_id: uuid.UUID, zone_id: uuid.UUID, body: ManualCheckIn,
                      db: Session = Depends(get_session),
                      p: Principal = Depends(require_any("patrol.fly", "alert.handle"))):
    vs = db.get(VideoSource, body.video_source_id)
    pt = db.get(Patrol, vs.patrol_id) if vs else None
    if pt is None or pt.site_id != site_id:
        raise problem(404, "not_found", "Video source not found")
    zc = manual_check(db, site_id, zone_id, vs.id, body.start, body.end, COVERAGE[body.coverage], pt.id)
    audit.record(db, action="zone.manual_check", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="zone", entity_id=str(zone_id), payload={"note": body.note})
    db.commit()
    return {"zone_id": zc.zone_id, "people_count": zc.people_count, "coverage_fraction": zc.coverage_fraction}


@router.get("/zones/{zone_id}/checks")
def zone_checks(site_id: uuid.UUID, zone_id: uuid.UUID, db: Session = Depends(get_session),
                _: Principal = Depends(require("dashboard.view"))):
    rows = db.scalars(select(ZoneCheck).where(ZoneCheck.site_id == site_id, ZoneCheck.zone_id == zone_id)
                      .order_by(ZoneCheck.checked_at.desc()).limit(50)).all()
    return [{"checked_at": r.checked_at, "people_count": r.people_count, "coverage_fraction": r.coverage_fraction,
             "patrol_id": r.patrol_id} for r in rows]


# ------------------------------------------------------------------ observations, evidence, map


def _obs_out(db: Session, rows) -> list[dict]:
    out = []
    for o, lon, lat in rows:
        out.append({"id": o.id, "class": o.cls, "conf": round(o.confidence, 3), "t": o.frame_t,
                    "lon": lon, "lat": lat, "geo_quality": o.geo_quality, "error_radius_m": o.error_radius_m,
                    "placement": o.placement, "zone_id": o.zone_id, "track_id": o.track_id,
                    "video_source_id": o.video_source_id, "evidence_id": o.evidence_id,
                    "replaced": len(o.placement_history or []), "model": f"{o.model_id} {o.model_version}"})
    return out


@router.get("/observations")
def observations(site_id: uuid.UUID, since_min: int = 30, cls: str | None = None, min_conf: float = 0.0,
                 db: Session = Depends(get_session), _: Principal = Depends(require("dashboard.view"))):
    from sqlalchemy import func  # noqa: PLC0415
    q = select(Observation, func.ST_X(Observation.geom), func.ST_Y(Observation.geom)).where(
        Observation.site_id == site_id, Observation.frame_t >= _now() - timedelta(minutes=since_min),
        Observation.confidence >= min_conf)
    if cls:
        q = q.where(Observation.cls == cls)
    return _obs_out(db, db.execute(q.order_by(Observation.frame_t.desc()).limit(500)).all())


@router.get("/evidence/{evidence_id}")
def evidence_file(site_id: uuid.UUID, evidence_id: uuid.UUID, db: Session = Depends(get_session),
                  p: Principal = Depends(require("evidence.view"))):
    e = db.get(Evidence, evidence_id)
    if e is None or e.site_id != site_id or not e.object_uri.startswith("file://"):
        raise problem(404, "not_found", "Evidence not found")
    audit.record(db, action="evidence.view", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="evidence", entity_id=str(e.id))
    db.commit()
    path = e.object_uri.removeprefix("file://")
    return FileResponse(path, media_type="image/jpeg" if path.endswith(".jpg") else "image/png",
                        headers={"Cache-Control": "private, no-store", "X-Content-SHA256": e.sha256})


@router.get("/map")
def station_map(site_id: uuid.UUID, db: Session = Depends(get_session),
                _: Principal = Depends(require("dashboard.view"))):
    """Everything the dashboard map draws, from the site's own geometry (no map tiles needed)."""
    now = _now()
    v = db.scalar(text("SELECT id FROM site_config.config_version WHERE site_id = :s AND status = 'published'"),
                  {"s": site_id})
    if v is None:
        return {"routes": [], "zones": [], "areas": [], "points": [], "checkpoints": [], "groups": [],
                "observations": [], "patrols": []}

    def rows(sql: str, **kw):
        return db.execute(text(sql), {"v": v, **kw}).mappings().all()

    import json  # noqa: PLC0415
    routes = [{"id": r["id"], "stable_id": r["stable_id"], "name": r["name"], "geometry": json.loads(r["g"])}
              for r in rows("SELECT id, stable_id, name, ST_AsGeoJSON(geom) g FROM site_config.route "
                            "WHERE config_version_id = :v")]
    status = {z["zone_id"]: z for z in zone_statuses(db, site_id, now)}
    zones = [{"id": r["id"], "label": r["label"], "geometry": json.loads(r["g"]),
              "status": status.get(r["id"], {}).get("status"), "reason": status.get(r["id"], {}).get("reason"),
              "expected": status.get(r["id"], {}).get("expected", 0)}
             for r in rows("SELECT id, label, ST_AsGeoJSON(geom) g FROM site_config.zone WHERE config_version_id = :v")]
    areas = [{"id": r["id"], "label": r["label"], "kind": r["kind"], "geometry": json.loads(r["g"])}
             for r in rows("SELECT id, label, kind, ST_AsGeoJSON(geom) g FROM site_config.map_area "
                           "WHERE config_version_id = :v")]
    points = [{"id": r["id"], "label": r["label"], "kind": r["kind"], "lon": r["x"], "lat": r["y"]}
              for r in rows("""SELECT p.id, p.label, p.kind, ST_X(p.geom) x, ST_Y(p.geom) y FROM site_config.route_point p
                               JOIN site_config.route r ON r.id = p.route_id WHERE r.config_version_id = :v""")]
    checkpoints = [{"id": r["id"], "label": r["label"], "lon": r["x"], "lat": r["y"]}
                   for r in rows("""SELECT c.id, c.label, ST_X(c.geom) x, ST_Y(c.geom) y FROM site_config.checkpoint c
                                    JOIN site_config.route r ON r.id = c.route_id WHERE r.config_version_id = :v""")]
    groups = [{"group_id": r["group_id"], "code": r["code"], "lon": r["x"], "lat": r["y"], "at": r["fixed_at"],
               "accuracy_m": r["accuracy_m"]} for r in db.execute(text("""
        SELECT DISTINCT ON (g.id) g.id group_id, g.code, ST_X(f.geom) x, ST_Y(f.geom) y, f.fixed_at, f.accuracy_m
        FROM tracking.position_fix f JOIN identity.trek_group g
          ON g.id = f.group_id OR g.id = (SELECT group_id FROM identity.trekker t WHERE t.id = f.trekker_id)
        WHERE g.site_id = :s AND f.fixed_at >= :since ORDER BY g.id, f.fixed_at DESC"""),
        {"s": site_id, "since": now - timedelta(minutes=30)}).mappings().all()]
    from sqlalchemy import func  # noqa: PLC0415
    obs = _obs_out(db, db.execute(select(Observation, func.ST_X(Observation.geom), func.ST_Y(Observation.geom))
                                  .where(Observation.site_id == site_id, Observation.geom.is_not(None),
                                         Observation.frame_t >= now - timedelta(minutes=15))
                                  .order_by(Observation.frame_t.desc()).limit(200)).all())
    targets = [{"patrol_id": r["patrol_id"], "lon": r["x"], "lat": r["y"], "status": r["status"]}
               for r in db.execute(text("""
        SELECT i.patrol_id, ST_X(i.target) x, ST_Y(i.target) y, i.status FROM aerial.planner_instruction i
        JOIN aerial.patrol p ON p.id = i.patrol_id
        WHERE p.site_id = :s AND p.status = 'active' AND i.status IN ('issued', 'scanning')"""),
        {"s": site_id}).mappings().all()]
    return {"routes": routes, "zones": zones, "areas": areas, "points": points, "checkpoints": checkpoints,
            "groups": groups, "observations": obs, "patrols": targets}


# ------------------------------------------------------------------ uploads (tus core protocol)

TUS = {"Tus-Resumable": "1.0.0"}
KINDS = {"video", "video_360_osv", "image", "srt", "flight_log"}


def _tus_meta(raw: str) -> dict[str, str]:
    out = {}
    for part in filter(None, (x.strip() for x in raw.split(","))):
        k, _, v = part.partition(" ")
        out[k] = base64.b64decode(v).decode() if v else ""
    return out


@router.options("/uploads")
def tus_options(site_id: uuid.UUID):
    return Response(status_code=204, headers={**TUS, "Tus-Version": "1.0.0", "Tus-Extension": "creation",
                                              "Tus-Max-Size": str(get_settings().upload_max_mb * 1024 * 1024)})


@router.post("/uploads", status_code=201)
def tus_create(site_id: uuid.UUID, request: Request, upload_length: int = Header(alias="Upload-Length"),
               upload_metadata: str = Header(default="", alias="Upload-Metadata"),
               db: Session = Depends(get_session), p: Principal = Depends(require("patrol.fly"))):
    meta = _tus_meta(upload_metadata)
    if upload_length > get_settings().upload_max_mb * 1024 * 1024:
        raise problem(413, "too_large", "File is larger than this station accepts")
    kind = meta.get("kind", "")
    name = pathlib.Path(meta.get("filename", "upload.bin")).name[:200]
    if kind not in KINDS:
        kind = "srt" if name.lower().endswith(".srt") else "video_360_osv" if name.lower().endswith(".osv") else \
            "image" if name.lower().endswith((".jpg", ".jpeg", ".png", ".dng")) else "video"
    try:
        pt = _patrol(db, site_id, uuid.UUID(meta.get("patrol_id", "")))
    except ValueError:
        raise problem(422, "patrol_required", "Say which patrol the footage is from") from None
    captured = None
    if meta.get("captured_at"):
        captured = datetime.fromisoformat(meta["captured_at"].replace("Z", "+00:00"))
    up = Upload(site_id=site_id, patrol_id=pt.id, kind=kind, filename=name, length=upload_length, path="",
                captured_at=captured, created_by=p.user_id)
    db.add(up)
    db.flush()
    up.path = str((upload_dir(site_id) / f"{up.id}{pathlib.Path(name).suffix.lower()}").resolve())
    pathlib.Path(up.path).touch()
    db.commit()
    loc = str(request.url_for("tus_patch", site_id=site_id, upload_id=up.id).path)
    return Response(status_code=201, headers={**TUS, "Location": loc, "Upload-Offset": "0"})


@router.head("/uploads/{upload_id}")
def tus_head(site_id: uuid.UUID, upload_id: uuid.UUID, db: Session = Depends(get_session),
             _: Principal = Depends(require("patrol.fly"))):
    up = db.get(Upload, upload_id)
    if up is None or up.site_id != site_id:
        return Response(status_code=404, headers=TUS)
    return Response(status_code=200, headers={**TUS, "Upload-Offset": str(up.offset), "Upload-Length": str(up.length),
                                              "Cache-Control": "no-store"})


@router.patch("/uploads/{upload_id}", name="tus_patch")
async def tus_patch(site_id: uuid.UUID, upload_id: uuid.UUID, request: Request,
                    upload_offset: int = Header(alias="Upload-Offset"), db: Session = Depends(get_session),
                    _: Principal = Depends(require("patrol.fly"))):
    up = db.get(Upload, upload_id)
    if up is None or up.site_id != site_id:
        raise problem(404, "not_found", "Upload not found")
    if request.headers.get("content-type") != "application/offset+octet-stream":
        raise problem(415, "bad_content_type", "Use application/offset+octet-stream")
    if upload_offset != up.offset:
        raise problem(409, "offset_mismatch", f"Resume from byte {up.offset}")
    written = 0
    with open(up.path, "r+b") as f:
        f.seek(up.offset)
        async for chunk in request.stream():
            if up.offset + written + len(chunk) > up.length:
                raise problem(413, "too_long", "More bytes than the declared length")
            f.write(chunk)
            written += len(chunk)
    up.offset += written
    if up.offset == up.length:
        up.status = "queued"
    db.commit()
    return Response(status_code=204, headers={**TUS, "Upload-Offset": str(up.offset)})


@router.get("/uploads/{upload_id}")
def upload_status(site_id: uuid.UUID, upload_id: uuid.UUID, db: Session = Depends(get_session),
                  _: Principal = Depends(require("patrol.fly"))):
    up = db.get(Upload, upload_id)
    if up is None or up.site_id != site_id:
        raise problem(404, "not_found", "Upload not found")
    return {"id": up.id, "kind": up.kind, "filename": up.filename, "status": up.status, "offset": up.offset,
            "length": up.length, "result": up.result, "error": up.error}


@router.get("/uploads")
def list_uploads(site_id: uuid.UUID, patrol_id: uuid.UUID | None = None, db: Session = Depends(get_session),
                 _: Principal = Depends(require("patrol.fly"))):
    q = select(Upload).where(Upload.site_id == site_id)
    if patrol_id:
        q = q.where(Upload.patrol_id == patrol_id)
    return [{"id": u.id, "kind": u.kind, "filename": u.filename, "status": u.status, "result": u.result,
             "error": u.error, "created_at": u.created_at}
            for u in db.scalars(q.order_by(Upload.created_at.desc()).limit(50)).all()]


# ------------------------------------------------------------------ live video: playback and overlay


@router.post("/video-sources/{vs_id}/whep")
async def whep(site_id: uuid.UUID, vs_id: uuid.UUID, request: Request, db: Session = Depends(get_session),
               _: Principal = Depends(require("video.view"))):
    """WebRTC playback (WHEP) through the station, so the browser never needs the media server's credentials."""
    vs = db.get(VideoSource, vs_id)
    pt = db.get(Patrol, vs.patrol_id) if vs else None
    if pt is None or pt.site_id != site_id or not vs.kind.startswith("live"):
        raise problem(404, "not_found", "Live video not found")
    s = get_settings()
    offer = await request.body()
    auth = base64.b64encode(f"station:{s.media_read_token}".encode()).decode()
    drone = db.get(Drone, pt.drone_id)
    paths = [f"live/{vs.id}"] + ([f"live/{drone.stream_code}"] if drone and drone.stream_code else [])
    for path in paths:  # the pilot may send to the long address or to the drone's short one
        # Off the event loop: the media server checks this viewer by calling back into this same app
        # (`/media/auth`); a blocking call here held that check up until both timed out (502 in the browser).
        answer = await run_in_threadpool(_whep_post, f"{s.media_webrtc_internal}/{path}/whep", offer, auth)
        if answer is not None:
            return Response(answer, status_code=201, media_type="application/sdp")
    raise problem(502, "media_unavailable", "The video isn't reaching the station yet")


def _whep_post(url: str, offer: bytes, auth: str) -> bytes | None:
    req = urllib.request.Request(url, data=offer, method="POST",
                                 headers={"Content-Type": "application/sdp", "Authorization": f"Basic {auth}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 - fixed internal address
            return r.read()
    except OSError:
        return None


def _ws_principal(ws: WebSocket, db: Session) -> Principal | None:
    token = ws.cookies.get(COOKIE) or ws.query_params.get("token", "")
    if not token:
        return None
    sess = db.scalars(select(AuthSession).where(AuthSession.token_hash == token_hash(token))).first()
    if sess is None or sess.revoked_at is not None or sess.expires_at <= _now():
        return None
    user = db.get(User, sess.user_id)
    return load_principal(db, user) if user and user.disabled_at is None else None


@router.websocket("/video-sources/{vs_id}/overlay")
async def overlay_ws(ws: WebSocket, site_id: uuid.UUID, vs_id: uuid.UUID):
    """`overlay.frame` messages for one video source (lossy). Session cookie auth, permission video.view."""
    db = next(get_session())
    try:
        p = _ws_principal(ws, db)
        vs = db.get(VideoSource, vs_id)
        patrol = db.get(Patrol, vs.patrol_id) if vs else None
        if p is None or not p.can("video.view", site_id) or patrol is None or patrol.site_id != site_id:
            await ws.close(code=4403)
            return
    finally:
        db.close()
    await ws.accept()
    overlay.hub.start_listener(get_settings().database_url)
    q = overlay.hub.subscribe(str(vs_id))
    try:
        while True:
            await ws.send_json(await q.get())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        overlay.hub.unsubscribe(str(vs_id), q)


@router.get("/video-sources/{vs_id}")
def video_source(site_id: uuid.UUID, vs_id: uuid.UUID, db: Session = Depends(get_session),
                 _: Principal = Depends(require("video.view"))):
    vs = db.get(VideoSource, vs_id)
    pt = db.get(Patrol, vs.patrol_id) if vs else None
    if pt is None or pt.site_id != site_id:
        raise problem(404, "not_found", "Video source not found")
    return {"id": vs.id, "kind": vs.kind, "status": vs.status, "latency_ms": vs.latency_ms, "fps": vs.fps,
            "last_frame_at": vs.last_frame_at, "patrol_id": pt.id}



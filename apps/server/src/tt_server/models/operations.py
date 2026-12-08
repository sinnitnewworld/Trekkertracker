"""Drones, patrols, perception, safety workflow, notifications, billing, audit and sync
(TRD §4.1, §4.4, §9, §10.4–10.9)."""
import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import JSON, BigInteger, Boolean, Float, Identity, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created, fk, pk, ts

# ---------------- aerial ----------------
A = {"schema": "aerial"}


class ControlPoint(Base):
    """Base field station or camp kit, owning a set of zones (D55, T-MD-5)."""
    __tablename__ = "control_point"
    __table_args__ = A
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    kind: Mapped[str] = mapped_column(String(8))  # base | camp
    label: Mapped[str] = mapped_column(String(80))
    # The camp kit's sync enrolment at the base. Not a foreign key: enrolments stay on the base (they hold token
    # hashes) while the control point itself syncs to the camps.
    node_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    zone_ids: Mapped[list] = mapped_column(JSON, default=list)
    last_heard_at: Mapped[datetime | None] = ts()
    # R3: the camp this kit sits at (a route point of kind camp), how often it should be heard from (T-MD-10),
    # and how it was last heard from (sync, lora, satellite).
    point_id: Mapped[uuid.UUID | None] = fk("site_config.route_point.id", nullable=True)
    report_interval_s: Mapped[int] = mapped_column(Integer, default=3600, server_default="3600")
    last_heard_via: Mapped[str | None] = mapped_column(String(12))


class Drone(Base):
    __tablename__ = "drone"
    __table_args__ = A
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    label: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(80))  # e.g. "Potensic Atom 2", "DJI Avata 360"
    capability_profile: Mapped[dict] = mapped_column(JSON)  # architecture doc 12 §12.2
    registration_ref: Mapped[str | None] = mapped_column(String(60))  # UIN (micro and above)
    permission_valid_until: Mapped[datetime | None] = ts()
    # Short, fixed stream name for this drone (`live/<code>`): the pilot types one short address into the drone app
    # once and reuses it every flight. It is accepted only while this drone has an active patrol.
    stream_code: Mapped[str | None] = mapped_column(String(16), unique=True)


class Pilot(Base):
    __tablename__ = "pilot"
    __table_args__ = A
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    rpc_ref: Mapped[str | None] = mapped_column(String(60))  # remote pilot certificate
    valid_until: Mapped[datetime | None] = ts()


class Patrol(Base):
    __tablename__ = "patrol"
    __table_args__ = A
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    control_point_id: Mapped[uuid.UUID | None] = fk("aerial.control_point.id", nullable=True)
    drone_id: Mapped[uuid.UUID] = fk("aerial.drone.id")
    pilot_id: Mapped[uuid.UUID] = fk("aerial.pilot.id")
    observer_name: Mapped[str | None] = mapped_column(String(120))  # FPV goggles need a visual observer (T-TD-8)
    mode: Mapped[str] = mapped_column(String(12))  # manual | assisted | autonomous
    zone_ids: Mapped[list] = mapped_column(JSON, default=list)
    stream_key_hash: Mapped[str | None] = mapped_column(String(128))
    battery_start_pct: Mapped[int | None] = mapped_column(Integer)  # entered by pilot (T-TD-7)
    conditions: Mapped[dict | None] = mapped_column(JSON)  # weather at start: rain, wind_ms, temp_c, source (T-WX-1)
    status: Mapped[str] = mapped_column(String(12), default="active")
    started_at: Mapped[datetime] = created()
    ended_at: Mapped[datetime | None] = ts()


class NoFlyFlag(Base):
    """D34, with reason (no_fly, weather, night)."""
    __tablename__ = "no_fly_flag"
    __table_args__ = A
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    reason: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text)
    set_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    starts_at: Mapped[datetime] = created()
    ends_at: Mapped[datetime | None] = ts()


class PlannerInstruction(Base):
    __tablename__ = "planner_instruction"
    __table_args__ = A
    id: Mapped[uuid.UUID] = pk()
    patrol_id: Mapped[uuid.UUID] = fk("aerial.patrol.id")
    zone_id: Mapped[uuid.UUID] = fk("site_config.zone.id")
    target = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    alt_m: Mapped[float] = mapped_column(Float)
    pitch_deg: Mapped[float] = mapped_column(Float)
    scan_s: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="issued")  # issued|scanning|done|skipped
    scan_started_at: Mapped[datetime | None] = ts()
    at_instructed_point: Mapped[bool | None] = mapped_column(Boolean)  # T-TD-3
    created_at: Mapped[datetime] = created()
    done_at: Mapped[datetime | None] = ts()
    skip_reason: Mapped[str | None] = mapped_column(String(200))
    coverage_fraction: Mapped[float | None] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(8), default="scan", server_default="scan")  # scan | search
    search_ring: Mapped[int | None] = mapped_column(Integer)  # 1, 2, 3 … each ring twice as wide (search only)
    missing: Mapped[int | None] = mapped_column(Integer)  # people not seen when the search began (search only)
    people_seen: Mapped[int | None] = mapped_column(Integer)  # people the AI counted on a finished search ring


# ---------------- perception ----------------
P = {"schema": "perception"}


class VideoSource(Base):
    __tablename__ = "video_source"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    patrol_id: Mapped[uuid.UUID] = fk("aerial.patrol.id")
    kind: Mapped[str] = mapped_column(String(16))  # live_rtmp|live_rtsp|live_srt|window|upload|upload_360
    relay_mask: Mapped[str | None] = mapped_column(String(40))  # D63
    has_telemetry: Mapped[bool] = mapped_column(Boolean, default=False)
    has_thermal: Mapped[bool] = mapped_column(Boolean, default=False)
    camera: Mapped[str] = mapped_column(String(12), default="perspective")  # perspective | 360
    stream_key_hash: Mapped[str | None] = mapped_column(String(128), index=True)  # live sources; revoked at patrol end
    capture_input: Mapped[str | None] = mapped_column(String(200))  # window or USB capture device on the station
    status: Mapped[str] = mapped_column(String(12), default="waiting")  # waiting | live | stalled | ended
    last_frame_at: Mapped[datetime | None] = ts()
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    fps: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = created()


class TelemetrySample(Base):
    __tablename__ = "telemetry_sample"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    video_source_id: Mapped[uuid.UUID] = fk("perception.video_source.id")
    t: Mapped[datetime] = ts(nullable=False)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    alt_rel_m: Mapped[float | None] = mapped_column(Float)
    alt_abs_m: Mapped[float | None] = mapped_column(Float)
    yaw_deg: Mapped[float | None] = mapped_column(Float)
    gimbal_pitch_deg: Mapped[float | None] = mapped_column(Float)
    gimbal_yaw_deg: Mapped[float | None] = mapped_column(Float)
    focal_mm: Mapped[float | None] = mapped_column(Float)


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    kind: Mapped[str] = mapped_column(String(8))  # frame | clip
    object_uri: Mapped[str] = mapped_column(String(400))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    captured_at: Mapped[datetime] = ts(nullable=False)
    retention_class: Mapped[str] = mapped_column(String(12), default="routine")  # routine|incident|minors
    uploaded_at: Mapped[datetime | None] = ts()  # field station: when the file reached the cloud (T-SYNC-6)


class ExportRequest(Base):
    """Evidence export with chain of custody (T-ROLE-8, E-REG-1): requested → approved/refused → executed."""
    __tablename__ = "export_request"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    requested_by: Mapped[uuid.UUID] = fk("platform.user.id")
    incident_id: Mapped[uuid.UUID | None] = fk("safety.incident.id", nullable=True)
    from_at: Mapped[datetime | None] = ts()
    to_at: Mapped[datetime | None] = ts()
    reason: Mapped[str] = mapped_column(Text)
    recipient: Mapped[str] = mapped_column(String(200))  # who it is for, e.g. "Forest range office, case 12/2026"
    status: Mapped[str] = mapped_column(String(12), default="requested")  # requested|approved|refused|executed
    decided_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    decided_at: Mapped[datetime | None] = ts()
    decision_note: Mapped[str | None] = mapped_column(Text)
    executed_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    executed_at: Mapped[datetime | None] = ts()
    package_path: Mapped[str | None] = mapped_column(String(400))
    package_sha256: Mapped[str | None] = mapped_column(String(64))
    manifest: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class Observation(Base):
    __tablename__ = "observation"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    video_source_id: Mapped[uuid.UUID] = fk("perception.video_source.id")
    frame_t: Mapped[datetime] = ts(nullable=False)
    cls: Mapped[str] = mapped_column("class", String(32))
    confidence: Mapped[float] = mapped_column(Float)
    bbox_px: Mapped[list] = mapped_column(JSON)
    track_id: Mapped[int | None] = mapped_column(BigInteger)
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    geo_quality: Mapped[str] = mapped_column(String(8), default="none")  # none | coarse | fine
    error_radius_m: Mapped[float | None] = mapped_column(Float)
    zone_id: Mapped[uuid.UUID | None] = fk("site_config.zone.id", nullable=True)
    model_id: Mapped[str] = mapped_column(String(60))
    model_version: Mapped[str] = mapped_column(String(40))
    frame_w: Mapped[int | None] = mapped_column(Integer)
    frame_h: Mapped[int | None] = mapped_column(Integer)
    instruction_id: Mapped[uuid.UUID | None] = fk("aerial.planner_instruction.id", nullable=True)
    placement: Mapped[str | None] = mapped_column(String(16))  # telemetry | nadir | instruction | tagged
    placement_history: Mapped[list] = mapped_column(JSON, default=list)  # earlier placements, kept (T-TD-4)
    evidence_id: Mapped[uuid.UUID | None] = fk("perception.evidence.id", nullable=True)


class SecondLook(Base):
    """A slower, more thorough analysis of recorded footage after the fact (D80): one finished scan, or a few minutes
    of flight. Its sightings go into a video source of kind `second_look`, which counts ahead of the live one."""
    __tablename__ = "second_look"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    patrol_id: Mapped[uuid.UUID] = fk("aerial.patrol.id")
    instruction_id: Mapped[uuid.UUID | None] = fk("aerial.planner_instruction.id", nullable=True)
    window_start: Mapped[datetime] = ts(nullable=False)
    window_end: Mapped[datetime] = ts(nullable=False)
    reason: Mapped[str] = mapped_column(String(12))  # scan | timed | asked
    status: Mapped[str] = mapped_column(String(12), default="queued")  # queued|running|done|failed|no_footage
    video_source_id: Mapped[uuid.UUID | None] = fk("perception.video_source.id", nullable=True)
    result: Mapped[dict] = mapped_column(JSON, default=dict)  # counts, findings and the verdict
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = ts()


class DetectionLabel(Base):
    """An operator's verdict on a detection or a drone alert, building the evaluation set (F-AI-9, T-AI-6).
    Never used to retrain automatically: a reviewer exports the set."""
    __tablename__ = "detection_label"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    observation_id: Mapped[uuid.UUID | None] = fk("perception.observation.id", nullable=True)
    alert_id: Mapped[uuid.UUID | None] = fk("safety.alert.id", nullable=True)
    label: Mapped[str] = mapped_column(String(12))  # correct | incorrect | unsure
    correct_class: Mapped[str | None] = mapped_column(String(32))  # what it really was, if not what the model said
    note: Mapped[str | None] = mapped_column(Text)
    model_id: Mapped[str | None] = mapped_column(String(60))
    model_version: Mapped[str | None] = mapped_column(String(40))
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    at: Mapped[datetime] = created()


class ZoneReference(Base):
    """Reference picture of a zone in normal conditions, for spotting obstructions and landslides (A10, F-MAP-6)."""
    __tablename__ = "zone_reference"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    zone_id: Mapped[uuid.UUID] = fk("site_config.zone.id")
    evidence_id: Mapped[uuid.UUID] = fk("perception.evidence.id")
    note: Mapped[str | None] = mapped_column(Text)
    added_by: Mapped[uuid.UUID] = fk("platform.user.id")
    added_at: Mapped[datetime] = created()
    retired_at: Mapped[datetime | None] = ts()


class ZoneCheck(Base):
    __tablename__ = "zone_check"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    zone_id: Mapped[uuid.UUID] = fk("site_config.zone.id")
    patrol_id: Mapped[uuid.UUID | None] = fk("aerial.patrol.id", nullable=True)
    checked_at: Mapped[datetime] = ts(nullable=False)
    people_count: Mapped[int] = mapped_column(Integer)
    coverage_fraction: Mapped[float] = mapped_column(Float)


class Upload(Base):
    """Resumable upload (tus core protocol) of footage or a sidecar file, then analysed as a job (T-VID-6)."""
    __tablename__ = "upload"
    __table_args__ = P
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    patrol_id: Mapped[uuid.UUID] = fk("aerial.patrol.id")
    kind: Mapped[str] = mapped_column(String(16))  # video | video_360_osv | image | srt | flight_log
    filename: Mapped[str] = mapped_column(String(200))
    length: Mapped[int] = mapped_column(BigInteger)
    offset: Mapped[int] = mapped_column(BigInteger, default=0)
    path: Mapped[str] = mapped_column(String(400))
    captured_at: Mapped[datetime | None] = ts()
    status: Mapped[str] = mapped_column(String(12), default="uploading")  # uploading|queued|analysing|done|failed
    video_source_id: Mapped[uuid.UUID | None] = fk("perception.video_source.id", nullable=True)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = fk("platform.user.id")
    created_at: Mapped[datetime] = created()


# ---------------- safety ----------------
SF = {"schema": "safety"}


class Alert(Base):
    __tablename__ = "alert"
    __table_args__ = SF
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    rule: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(8))  # critical | warning | info
    title: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(12), default="open")  # open|acknowledged|dismissed|escalated
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    zone_id: Mapped[uuid.UUID | None] = fk("site_config.zone.id", nullable=True)
    group_ids: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float | None] = mapped_column(Float)
    dedup_key: Mapped[str] = mapped_column(String(120), index=True)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)  # optimistic concurrency (E-ALT-4)
    first_seen: Mapped[datetime] = created()
    last_seen: Mapped[datetime] = created()


class AlertAction(Base):
    __tablename__ = "alert_action"
    __table_args__ = SF
    id: Mapped[uuid.UUID] = pk()
    alert_id: Mapped[uuid.UUID] = fk("safety.alert.id")
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    action: Mapped[str] = mapped_column(String(12))  # ack | dismiss | reinspect | escalate
    reason: Mapped[str | None] = mapped_column(String(24))
    note: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = created()


class Incident(Base):
    """Created ONLY by a user's escalate action (T-ALT-5, ADR-009)."""
    __tablename__ = "incident"
    __table_args__ = SF
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    alert_id: Mapped[uuid.UUID] = fk("safety.alert.id")
    code: Mapped[str] = mapped_column(String(16))  # INC-0412
    status: Mapped[str] = mapped_column(String(16), default="open")
    opened_by: Mapped[uuid.UUID] = fk("platform.user.id")
    opened_at: Mapped[datetime] = created()
    resolved_at: Mapped[datetime | None] = ts()
    outcome: Mapped[str | None] = mapped_column(String(16))  # resolved | false_alarm | evacuated
    version: Mapped[int] = mapped_column(Integer, default=1)
    # Set when sync finds two different changes made at the same version on different nodes (T-SYNC-4c).
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class IncidentTransition(Base):
    __tablename__ = "incident_transition"
    __table_args__ = SF
    id: Mapped[uuid.UUID] = pk()
    incident_id: Mapped[uuid.UUID] = fk("safety.incident.id")
    from_status: Mapped[str] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    note: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = created()


class IncidentHandover(Base):
    """D59: which outside agency was told, how and when."""
    __tablename__ = "incident_handover"
    __table_args__ = SF
    id: Mapped[uuid.UUID] = pk()
    incident_id: Mapped[uuid.UUID] = fk("safety.incident.id")
    agency_id: Mapped[uuid.UUID] = fk("platform.site_agency.id")
    channel: Mapped[str] = mapped_column(String(12))  # radio | phone | sms | in_person
    by_user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    at: Mapped[datetime] = created()


class AttentionPage(Base):
    """D32: staff-only paging for unacknowledged alerts (ADR-015)."""
    __tablename__ = "attention_page"
    __table_args__ = SF
    id: Mapped[uuid.UUID] = pk()
    alert_id: Mapped[uuid.UUID] = fk("safety.alert.id")
    staff_user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    channel: Mapped[str] = mapped_column(String(8))  # lan_push | sms
    sent_at: Mapped[datetime] = created()
    acked_at: Mapped[datetime | None] = ts()
    status: Mapped[str] = mapped_column(String(10), default="sent", server_default="sent")  # sent | failed


class Shift(Base):
    __tablename__ = "shift"
    __table_args__ = SF
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    control_point_id: Mapped[uuid.UUID | None] = fk("aerial.control_point.id", nullable=True)
    operator_user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    summary_hash: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = created()


# ---------------- notification ----------------
class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = {"schema": "notification"}
    id: Mapped[uuid.UUID] = pk()
    incident_id: Mapped[uuid.UUID] = fk("safety.incident.id")
    channel: Mapped[str] = mapped_column(String(16))  # radio_script|sms|push|onsite_briefing
    recipient_ref: Mapped[str | None] = mapped_column(String(80))  # roster entry id, never a trekker
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued | sent | failed
    queued_at: Mapped[datetime] = created()
    sent_at: Mapped[datetime | None] = ts()
    # Delivery retries with exponential backoff (TRD §9.4).
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = ts()
    last_error: Mapped[str | None] = mapped_column(String(200))


# ---------------- billing ----------------
class BillingCount(Base):
    __tablename__ = "billing_count"
    __table_args__ = {"schema": "billing"}
    id: Mapped[uuid.UUID] = pk()
    registration_id: Mapped[uuid.UUID] = fk("booking.registration.id")
    payer: Mapped[str] = mapped_column(String(16))  # company | site_authority | onsite_fee | none (D49)
    billable_trekkers: Mapped[int] = mapped_column(Integer)
    extra_over_booking: Mapped[int] = mapped_column(Integer, default=0)
    finalised_at: Mapped[datetime | None] = ts()


# ---------------- audit ----------------
class AuditEvent(Base):
    """Append-only, hash-chained (T-SEC-6)."""
    __tablename__ = "audit_event"
    __table_args__ = {"schema": "audit"}
    id: Mapped[uuid.UUID] = pk()
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
    site_id: Mapped[uuid.UUID | None] = fk("platform.site.id", nullable=True)
    actor_kind: Mapped[str] = mapped_column(String(12))  # user | device | system | partner | node
    actor_id: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    payload_hash: Mapped[str] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = created()
    # Each node keeps its own chain, so events synced in from a field station never fork the cloud's (T-SYNC-4a).
    node: Mapped[str] = mapped_column(String(80), default="local", server_default="local")


# ---------------- sync ----------------
class Outbox(Base):
    """Written in the same transaction as each change (T-SYNC-1), by the session hook in `sync/capture.py`."""
    __tablename__ = "outbox"
    __table_args__ = {"schema": "sync"}
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    record_id: Mapped[uuid.UUID] = mapped_column(index=True)
    site_id: Mapped[uuid.UUID | None] = fk("platform.site.id", nullable=True)
    entity: Mapped[str] = mapped_column(String(64))
    op: Mapped[str] = mapped_column(String(8))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()
    pushed_at: Mapped[datetime | None] = ts()
    origin_node: Mapped[str] = mapped_column(String(80), default="local", server_default="local")
    hlc: Mapped[str | None] = mapped_column(String(80))


class NodeState(Base):
    """Sync bookkeeping. On a field station: one row for the cloud (cursors, last success, last error). In the cloud:
    one row per field node (last hello, clock offset, heartbeat)."""
    __tablename__ = "node_state"
    __table_args__ = {"schema": "sync"}
    id: Mapped[uuid.UUID] = pk()
    node: Mapped[str] = mapped_column(String(80), unique=True)
    site_id: Mapped[uuid.UUID | None] = fk("platform.site.id", nullable=True)
    pushed_seq: Mapped[int] = mapped_column(BigInteger, default=0)
    pull_cursor: Mapped[int] = mapped_column(BigInteger, default=0)
    last_attempt_at: Mapped[datetime | None] = ts()
    last_ok_at: Mapped[datetime | None] = ts()
    last_error: Mapped[str | None] = mapped_column(Text)
    clock_offset_s: Mapped[float | None] = mapped_column(Float)
    heartbeat: Mapped[dict | None] = mapped_column(JSON)


class ParkedRecord(Base):
    """A pushed or pulled record that could not be applied (E-SYN-4). Kept for review and retried."""
    __tablename__ = "parked_record"
    __table_args__ = {"schema": "sync"}
    id: Mapped[uuid.UUID] = pk()
    origin_node: Mapped[str] = mapped_column(String(80))
    record_id: Mapped[uuid.UUID] = mapped_column(index=True)
    entity: Mapped[str] = mapped_column(String(64))
    record: Mapped[dict] = mapped_column(JSON)
    code: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = created()
    resolved_at: Mapped[datetime | None] = ts()


class Blob(Base):
    """Evidence files received in the cloud, by content hash (T-SYNC-6)."""
    __tablename__ = "blob"
    __table_args__ = {"schema": "sync"}
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    size: Mapped[int] = mapped_column(BigInteger)
    offset: Mapped[int] = mapped_column(BigInteger, default=0)
    path: Mapped[str] = mapped_column(String(400))
    complete_at: Mapped[datetime | None] = ts()


# ---------------- partner webhooks ----------------
class WebhookSubscription(Base):
    __tablename__ = "webhook_subscription"
    __table_args__ = {"schema": "platform"}
    id: Mapped[uuid.UUID] = pk()
    operator_account_id: Mapped[uuid.UUID] = fk("platform.operator_account.id")
    url: Mapped[str] = mapped_column(String(500))
    secret: Mapped[str] = mapped_column(String(80))  # needed to sign each delivery; shown to the partner once
    events: Mapped[list] = mapped_column(JSON, default=list)  # empty = all
    created_at: Mapped[datetime] = created()
    disabled_at: Mapped[datetime | None] = ts()


class WebhookDelivery(Base):
    __tablename__ = "webhook_delivery"
    __table_args__ = (UniqueConstraint("subscription_id", "dedup_key"), {"schema": "platform"})
    id: Mapped[uuid.UUID] = pk()
    subscription_id: Mapped[uuid.UUID] = fk("platform.webhook_subscription.id")
    event: Mapped[str] = mapped_column(String(48))
    dedup_key: Mapped[str] = mapped_column(String(200))
    payload: Mapped[dict] = mapped_column(JSON)
    occurred_at: Mapped[datetime] = ts(nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="queued")  # queued | sent | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = ts()
    last_error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class LinkMessage(Base):
    """A LoRa or satellite message (T-MD-7, T-MD-8): queued to send at a camp, or received at the base.
    Node-local (the sync schema is never synced); the records it carries are merged by id."""
    __tablename__ = "link_message"
    __table_args__ = {"schema": "sync"}
    id: Mapped[uuid.UUID] = pk()
    msg_id: Mapped[str] = mapped_column(String(32), index=True)  # the same message relayed twice is kept once
    direction: Mapped[str] = mapped_column(String(4))  # out | in
    channel: Mapped[str] = mapped_column(String(12))  # lora | satellite
    priority: Mapped[int] = mapped_column(Integer)  # 0 incident … 5 heartbeat
    kind: Mapped[str] = mapped_column(String(16))
    from_node: Mapped[str] = mapped_column(String(80))
    body: Mapped[dict] = mapped_column(JSON)
    text: Mapped[str | None] = mapped_column(Text)  # satellite: the short text that was (or is to be) sent
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    hops: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = created()
    sent_at: Mapped[datetime | None] = ts()
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)

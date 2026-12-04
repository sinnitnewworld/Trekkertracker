"""Bookings, treks, groups, trekkers and tracking (TRD §4.3–4.4, D38, D43, D47, D48, D51, D54, D60)."""
import uuid
from datetime import date, datetime, time

from geoalchemy2 import Geometry
from sqlalchemy import JSON, Boolean, Date, Float, Integer, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created, fk, pk, ts, updated


class Trek(Base):
    __tablename__ = "trek"
    __table_args__ = {"schema": "booking"}
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    route_id: Mapped[uuid.UUID] = fk("site_config.route.id")
    config_version_id: Mapped[uuid.UUID] = fk("site_config.config_version.id")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[time] = mapped_column(Time)
    expected_duration_min: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="planned")  # planned|running|closed
    # Planned from the trail catalogue (D73): organiser and trail ids, expected group size. No personal data.
    plan: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class TrekStage(Base):
    """Multi-day itinerary template (D54, T-MD-1)."""
    __tablename__ = "trek_stage"
    __table_args__ = (UniqueConstraint("trek_id", "seq"), {"schema": "booking"})
    id: Mapped[uuid.UUID] = pk()
    trek_id: Mapped[uuid.UUID] = fk("booking.trek.id")
    seq: Mapped[int] = mapped_column(Integer)
    day: Mapped[int] = mapped_column(Integer)
    from_point_id: Mapped[uuid.UUID] = fk("site_config.route_point.id")
    to_point_id: Mapped[uuid.UUID] = fk("site_config.route_point.id")
    depart_from: Mapped[datetime] = ts(nullable=False)
    depart_to: Mapped[datetime] = ts(nullable=False)
    arrive_from: Mapped[datetime] = ts(nullable=False)
    arrive_to: Mapped[datetime] = ts(nullable=False)


class Registration(Base):
    """A booking. Opaque booking_ref and counts only: no personal data (D12)."""
    __tablename__ = "registration"
    __table_args__ = (UniqueConstraint("operator_account_id", "booking_ref"), {"schema": "booking"})
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    operator_account_id: Mapped[uuid.UUID | None] = fk("platform.operator_account.id", nullable=True)
    booking_ref: Mapped[str | None] = mapped_column(String(64))
    trek_id: Mapped[uuid.UUID] = fk("booking.trek.id")
    participant_count: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(8))  # api | import | onsite (D48)
    provisional: Mapped[bool] = mapped_column(Boolean, default=False)  # D38
    minors_present: Mapped[bool] = mapped_column(Boolean)  # D60
    guardian_consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    override_extra_count: Mapped[int] = mapped_column(Integer, default=0)  # D28
    status: Mapped[str] = mapped_column(String(16), default="booked")
    cancellation: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class TrekGroup(Base):
    __tablename__ = "trek_group"
    __table_args__ = (UniqueConstraint("trek_id", "code"), {"schema": "identity"})
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    trek_id: Mapped[uuid.UUID] = fk("booking.trek.id")
    registration_id: Mapped[uuid.UUID] = fk("booking.registration.id")
    parent_group_id: Mapped[uuid.UUID | None] = fk("identity.trek_group.id", nullable=True)
    code: Mapped[str] = mapped_column(String(16))  # system-generated G-<n> (T-SITE-11)
    partner_label: Mapped[str | None] = mapped_column(String(32))
    direction: Mapped[str] = mapped_column(String(8), default="outbound")  # outbound | return (D51)
    exit_target_point_id: Mapped[uuid.UUID | None] = fk("site_config.route_point.id", nullable=True)
    expected_size: Mapped[int] = mapped_column(Integer)
    leader_device_id: Mapped[uuid.UUID | None] = fk("identity.device.id", nullable=True, use_alter=True)
    # R3: the control point (base or camp kit) responsible for the group now (T-MD-5); changes are hand-overs.
    owner_control_point_id: Mapped[uuid.UUID | None] = fk("aerial.control_point.id", nullable=True)
    created_at: Mapped[datetime] = created()


class GroupStage(Base):
    """Per-group copy of the itinerary, shiftable on its own (T-MD-1, T-MD-4)."""
    __tablename__ = "group_stage"
    __table_args__ = (UniqueConstraint("group_id", "seq"), {"schema": "identity"})
    id: Mapped[uuid.UUID] = pk()
    group_id: Mapped[uuid.UUID] = fk("identity.trek_group.id")
    seq: Mapped[int] = mapped_column(Integer)
    to_point_id: Mapped[uuid.UUID] = fk("site_config.route_point.id")
    arrive_from: Mapped[datetime] = ts(nullable=False)
    arrive_to: Mapped[datetime] = ts(nullable=False)
    shifted_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    # R3: departure window from the previous camp (the departure roll call) and the last shift's reason.
    from_point_id: Mapped[uuid.UUID | None] = fk("site_config.route_point.id", nullable=True)
    depart_from: Mapped[datetime | None] = ts()
    depart_to: Mapped[datetime | None] = ts()
    shift_reason: Mapped[str | None] = mapped_column(String(300))
    shifted_at: Mapped[datetime | None] = ts()


class Trekker(Base):
    """Anonymous member of a group. Role, code and status ONLY (D12, D43, T-PRV-1)."""
    __tablename__ = "trekker"
    __table_args__ = (UniqueConstraint("site_id", "short_code"), {"schema": "identity"})
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    group_id: Mapped[uuid.UUID] = fk("identity.trek_group.id")
    short_code: Mapped[str] = mapped_column(String(16))
    role: Mapped[str] = mapped_column(String(8), default="trekker")  # trekker|guide|porter|cook|handler
    status: Mapped[str] = mapped_column(String(16), default="registered")


class Credential(Base):
    __tablename__ = "credential"
    __table_args__ = {"schema": "identity"}
    id: Mapped[uuid.UUID] = pk()
    trekker_id: Mapped[uuid.UUID] = fk("identity.trekker.id")
    kind: Mapped[str] = mapped_column(String(4))  # qr | nfc
    token: Mapped[str] = mapped_column(String(64), unique=True)  # random 128-bit
    issued_at: Mapped[datetime] = created()
    revoked_at: Mapped[datetime | None] = ts()


class Device(Base):
    """Trackers bound to a trekker or group for a trek."""
    __tablename__ = "device"
    __table_args__ = {"schema": "identity"}
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    kind: Mapped[str] = mapped_column(String(16))  # tracker_app | wearable | leader_tracker
    adapter: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(80))
    bound_trekker_id: Mapped[uuid.UUID | None] = fk("identity.trekker.id", nullable=True)
    bound_group_id: Mapped[uuid.UUID | None] = fk("identity.trek_group.id", nullable=True, index=False)
    bound_at: Mapped[datetime | None] = ts()
    unbound_at: Mapped[datetime | None] = ts()
    last_seen_at: Mapped[datetime | None] = ts()
    battery_pct: Mapped[float | None] = mapped_column(Float)


class TurnBack(Base):
    """D51: reason from a fixed list, no free-text health details."""
    __tablename__ = "turn_back"
    __table_args__ = {"schema": "identity"}
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    group_id: Mapped[uuid.UUID] = fk("identity.trek_group.id")
    new_group_id: Mapped[uuid.UUID] = fk("identity.trek_group.id")
    reason: Mapped[str] = mapped_column(String(10))  # tired|unwell|injured|weather|personal|other
    escort_trekker_id: Mapped[uuid.UUID | None] = fk("identity.trekker.id", nullable=True)
    exit_point_id: Mapped[uuid.UUID | None] = fk("site_config.route_point.id", nullable=True)
    approval: Mapped[str] = mapped_column(String(10), default="not_needed")  # not_needed|pending|approved|refused
    approved_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    at: Mapped[datetime] = created()


class ScanEvent(Base):
    __tablename__ = "scan_event"
    __table_args__ = {"schema": "tracking"}
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    trekker_id: Mapped[uuid.UUID] = fk("identity.trekker.id")
    kind: Mapped[str] = mapped_column(String(12))  # check_in|checkpoint|camp_in|camp_out|check_out
    point_id: Mapped[uuid.UUID | None] = fk("site_config.route_point.id", nullable=True)
    checkpoint_id: Mapped[uuid.UUID | None] = fk("site_config.checkpoint.id", nullable=True)
    credential_kind: Mapped[str] = mapped_column(String(8))  # qr | nfc | manual
    device_id: Mapped[uuid.UUID | None] = fk("platform.device_enrolment.id", nullable=True)
    scanned_at: Mapped[datetime] = ts(nullable=False)
    received_at: Mapped[datetime] = created()


class PositionFix(Base):
    __tablename__ = "position_fix"
    __table_args__ = {"schema": "tracking"}
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    trekker_id: Mapped[uuid.UUID | None] = fk("identity.trekker.id", nullable=True)
    group_id: Mapped[uuid.UUID | None] = fk("identity.trek_group.id", nullable=True)
    source: Mapped[str] = mapped_column(String(12))  # tracker_app | wearable | leader
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    accuracy_m: Mapped[float | None] = mapped_column(Float)
    battery_pct: Mapped[float | None] = mapped_column(Float)
    fixed_at: Mapped[datetime] = ts(nullable=False)
    received_at: Mapped[datetime] = created()


class UnboundReading(Base):
    """A wearable reading from a device not bound to anyone: kept 24 h so a late binding can be checked, then
    deleted (T-DEV-2, E-DEV-2). Never becomes a position of a trekker."""
    __tablename__ = "unbound_reading"
    __table_args__ = (UniqueConstraint("site_id", "adapter", "external_id", "t"), {"schema": "tracking"})
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    adapter: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(80))
    t: Mapped[datetime] = ts(nullable=False)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    battery_pct: Mapped[float | None] = mapped_column(Float)
    received_at: Mapped[datetime] = created()


class TrackerSession(Base):
    """Tracker App session for one group, started by scanning a wristband; ends at check-out (T-TRK-1)."""
    __tablename__ = "tracker_session"
    __table_args__ = {"schema": "identity"}
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    group_id: Mapped[uuid.UUID] = fk("identity.trek_group.id")
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    created_at: Mapped[datetime] = created()
    ended_at: Mapped[datetime | None] = ts()

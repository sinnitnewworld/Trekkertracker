"""Platform: sites, accounts, users, roles, devices, permissions, agencies (TRD §4.1, §10.7, §10.8)."""
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created, fk, pk, ts, updated

S = {"schema": "platform"}


class Site(Base):
    __tablename__ = "site"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    utm_epsg: Mapped[int] = mapped_column(Integer)
    trail_mode: Mapped[str] = mapped_column(String(8), default="closed")  # closed | open (D41)
    retention_policy: Mapped[dict | None] = mapped_column(JSON)  # D23, required before activation
    billing_policy: Mapped[dict | None] = mapped_column(JSON)  # D49
    settings: Mapped[dict] = mapped_column(JSON, default=dict)  # approved_relay_apps, attention timings…
    activated_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class OperatorAccount(Base):
    """A trekking company (D17). Company name only, never a person."""
    __tablename__ = "operator_account"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="active")
    created_at: Mapped[datetime] = created()


class AuthorityAccount(Base):
    """Forest department, temple board, village council (D61)."""
    __tablename__ = "authority_account"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    name: Mapped[str] = mapped_column(String(200))


class ApiKey(Base):
    __tablename__ = "api_key"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    operator_account_id: Mapped[uuid.UUID] = fk("platform.operator_account.id")
    key_hash: Mapped[str] = mapped_column(String(200))
    prefix: Mapped[str] = mapped_column(String(16), index=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = created()
    revoked_at: Mapped[datetime | None] = ts()


class User(Base):
    """Staff, company and authority users. Never trekkers (D12)."""
    __tablename__ = "user"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(16))  # staff | company | authority
    username: Mapped[str] = mapped_column(String(120), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(200))
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    pin_hash: Mapped[str | None] = mapped_column(String(200))
    operator_account_id: Mapped[uuid.UUID | None] = fk("platform.operator_account.id", nullable=True)
    authority_account_id: Mapped[uuid.UUID | None] = fk("platform.authority_account.id", nullable=True)
    disabled_at: Mapped[datetime | None] = ts()
    locked_local_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class RoleAssignment(Base):
    """T-ROLE-1: role + scope + validity."""
    __tablename__ = "role_assignment"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    role: Mapped[str] = mapped_column(String(40))
    scope_type: Mapped[str] = mapped_column(String(16))  # platform | site | control_point | company_site
    scope_id: Mapped[uuid.UUID | None] = fk("platform.site.id", nullable=True)
    control_point_id: Mapped[uuid.UUID | None] = fk("aerial.control_point.id", nullable=True)
    operator_account_id: Mapped[uuid.UUID | None] = fk("platform.operator_account.id", nullable=True)
    valid_from: Mapped[datetime | None] = ts()
    valid_until: Mapped[datetime | None] = ts()
    granted_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    granted_at: Mapped[datetime] = created()


class AuthSession(Base):
    __tablename__ = "auth_session"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    device_id: Mapped[uuid.UUID | None] = fk("platform.device_enrolment.id", nullable=True)
    method: Mapped[str] = mapped_column(String(16))  # password | password_totp | pin
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = ts(nullable=False)
    last_stepup_at: Mapped[datetime | None] = ts()
    revoked_at: Mapped[datetime | None] = ts()


class DeviceEnrolment(Base):
    """Checkpoint phones, replica devices, field stations, camp kits (T-SEC-3)."""
    __tablename__ = "device_enrolment"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    kind: Mapped[str] = mapped_column(String(24))  # checkpoint | replica | field_station | camp_kit | gateway
    label: Mapped[str] = mapped_column(String(120))
    token_hash: Mapped[str | None] = mapped_column(String(128), unique=True)
    created_at: Mapped[datetime] = created()
    revoked_at: Mapped[datetime | None] = ts()
    last_seen_at: Mapped[datetime | None] = ts()  # shift handover lists devices not heard from (T-EDGE-6)


class PinAttempt(Base):
    """Wrong guide PINs per user and device (T-ROLE-5)."""
    __tablename__ = "pin_attempt"
    __table_args__ = (UniqueConstraint("user_id", "device_id"), S)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    device_id: Mapped[uuid.UUID] = fk("platform.device_enrolment.id")
    failures: Mapped[int] = mapped_column(Integer, default=0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)


class BreakGlassGrant(Base):
    __tablename__ = "break_glass_grant"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    site_id: Mapped[uuid.UUID | None] = fk("platform.site.id", nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    starts_at: Mapped[datetime] = ts(nullable=False)  # when asked, until approved; then when access began
    ends_at: Mapped[datetime] = ts(nullable=False)  # = starts_at while pending
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending | active | refused | ended
    hours: Mapped[int] = mapped_column(Integer, default=2)  # asked for, at most 4 (T-ROLE-10)
    decided_at: Mapped[datetime | None] = ts()


class Permission(Base):
    """Regulatory permissions: area access, drone ops (D19, D50)."""
    __tablename__ = "permission"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    type: Mapped[str] = mapped_column(String(24))  # area_access | drone_ops
    issuer: Mapped[str] = mapped_column(String(200))
    reference: Mapped[str | None] = mapped_column(String(120))
    valid_from: Mapped[datetime] = ts(nullable=False)
    valid_until: Mapped[datetime] = ts(nullable=False)


class SiteAgency(Base):
    """Outside rescue agency contacts (D59). Staff/contact data, never trekker data."""
    __tablename__ = "site_agency"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(24))  # forest|police|sdrf|ndrf|army|itbp|helicopter|medical|other
    radio_channel: Mapped[str | None] = mapped_column(String(40))
    phone: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)


class DutyRoster(Base):
    """On-duty operator and backup per control point (D32, D33)."""
    __tablename__ = "duty_roster"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    control_point_id: Mapped[uuid.UUID | None] = fk("aerial.control_point.id", nullable=True)
    user_id: Mapped[uuid.UUID] = fk("platform.user.id")
    duty: Mapped[str] = mapped_column(String(16))  # operator | backup | ground_team
    phone: Mapped[str | None] = mapped_column(String(40))
    starts_at: Mapped[datetime] = ts(nullable=False)
    ends_at: Mapped[datetime | None] = ts()


class OperatorSite(Base):
    """Which sites a trekking company may book (Booking API GET /sites)."""
    __tablename__ = "operator_site"
    __table_args__ = (UniqueConstraint("operator_account_id", "site_id"), S)
    id: Mapped[uuid.UUID] = pk()
    operator_account_id: Mapped[uuid.UUID] = fk("platform.operator_account.id")
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")


class IdempotencyRecord(Base):
    """Stored responses for Idempotency-Key retries, kept 7 days (API README §2.3)."""
    __tablename__ = "idempotency_record"
    __table_args__ = (UniqueConstraint("caller", "key"), S)
    id: Mapped[uuid.UUID] = pk()
    caller: Mapped[str] = mapped_column(String(64))
    key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()

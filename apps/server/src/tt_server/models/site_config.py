"""Site configuration: versioned geography and rules (TRD §4.2, D40, D47, D54)."""
import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import JSON, Boolean, Float, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created, fk, pk

S = {"schema": "site_config"}


class ConfigVersion(Base):
    """Configuration is published as whole versions; running treks stay pinned (T-SYNC-4)."""
    __tablename__ = "config_version"
    __table_args__ = (UniqueConstraint("site_id", "number"), S)
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft | published | superseded
    published_by: Mapped[uuid.UUID | None] = fk("platform.user.id", nullable=True)
    created_at: Mapped[datetime] = created()


class Zone(Base):
    """Site-level map section shared by routes (D40, ADR-017)."""
    __tablename__ = "zone"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    config_version_id: Mapped[uuid.UUID] = fk("site_config.config_version.id")
    label: Mapped[str] = mapped_column(String(40))
    geom = mapped_column(Geometry("POLYGON", srid=4326), nullable=False)
    patrol_interval_s: Mapped[int] = mapped_column(Integer, default=900)
    reference_image_ids: Mapped[list] = mapped_column(JSON, default=list)


class Route(Base):
    __tablename__ = "route"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    config_version_id: Mapped[uuid.UUID] = fk("site_config.config_version.id")
    # Same across map versions; booking partners and treks refer to routes by this.
    stable_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    name: Mapped[str] = mapped_column(String(120))
    geom = mapped_column(Geometry("LINESTRING", srid=4326), nullable=False)


class RouteSegment(Base):
    __tablename__ = "route_segment"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    route_id: Mapped[uuid.UUID] = fk("site_config.route.id")
    seq: Mapped[int] = mapped_column(Integer)
    geom = mapped_column(Geometry("LINESTRING", srid=4326), nullable=False)
    corridor_width_m: Mapped[float] = mapped_column(Float, default=25.0)


class RouteZone(Base):
    __tablename__ = "route_zone"
    __table_args__ = (UniqueConstraint("route_id", "seq"), S)
    id: Mapped[uuid.UUID] = pk()
    route_id: Mapped[uuid.UUID] = fk("site_config.route.id")
    zone_id: Mapped[uuid.UUID] = fk("site_config.zone.id")
    seq: Mapped[int] = mapped_column(Integer)


class RoutePoint(Base):
    """Entry, exit, turnaround and camp points (D47, D54)."""
    __tablename__ = "route_point"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    route_id: Mapped[uuid.UUID] = fk("site_config.route.id")
    kind: Mapped[str] = mapped_column(String(12))  # entry | exit | turnaround | camp
    label: Mapped[str] = mapped_column(String(80))
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    area = mapped_column(Geometry("POLYGON", srid=4326), nullable=True)  # camp area


class Checkpoint(Base):
    __tablename__ = "checkpoint"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    route_id: Mapped[uuid.UUID] = fk("site_config.route.id")
    seq: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(80))
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    expected_offset_min: Mapped[int] = mapped_column(Integer)
    tolerance_min: Mapped[int] = mapped_column(Integer, default=20)


class MapArea(Base):
    """Restricted, hazard, allowed (D30) and populated (D42) areas."""
    __tablename__ = "map_area"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    config_version_id: Mapped[uuid.UUID] = fk("site_config.config_version.id")
    kind: Mapped[str] = mapped_column(String(12))  # restricted | hazard | allowed | populated
    label: Mapped[str] = mapped_column(String(80))
    geom = mapped_column(Geometry("POLYGON", srid=4326), nullable=False)
    max_dwell_min: Mapped[int | None] = mapped_column(Integer)


class AlertRuleConfig(Base):
    __tablename__ = "alert_rule_config"
    __table_args__ = (UniqueConstraint("config_version_id", "rule"), S)
    id: Mapped[uuid.UUID] = pk()
    config_version_id: Mapped[uuid.UUID] = fk("site_config.config_version.id")
    rule: Mapped[str] = mapped_column(String(32))  # A1..A12, zone_staleness, turn_back_health…
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class OfflinePack(Base):
    __tablename__ = "offline_pack"
    __table_args__ = S
    id: Mapped[uuid.UUID] = pk()
    site_id: Mapped[uuid.UUID] = fk("platform.site.id")
    pmtiles_uri: Mapped[str] = mapped_column(String(400))
    dem_uri: Mapped[str] = mapped_column(String(400))
    sha256: Mapped[str] = mapped_column(String(64))
    built_at: Mapped[datetime] = created()

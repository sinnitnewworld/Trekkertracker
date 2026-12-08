"""Clear what happened on the station, keep who can log in and how the sites are set up.

Used after trying the station out (`trekker-station reset-data --keep-logins`): the demo logins keep working on the
demo site, but its treks, alerts, patrols, pictures and recordings are gone. Everything not listed in KEEP is emptied,
so a table added later is cleared unless someone decides to keep it.
"""
import pathlib
import shutil

from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import get_settings
from .models.base import Base

# Logins and what they need to work: sites, people, roles, companies, authority accounts, phone codes, and each
# site's published setup (map, zones, checkpoints, rules, drones, agencies, permission, offline map).
KEEP = frozenset({
    "platform.site", "platform.user", "platform.role_assignment", "platform.operator_account",
    "platform.operator_site", "platform.authority_account", "platform.permission", "platform.api_key",
    "platform.device_enrolment", "platform.site_agency", "platform.webhook_subscription",
    "aerial.drone", "aerial.pilot", "aerial.control_point",
    "site_config.config_version", "site_config.route", "site_config.route_point", "site_config.route_segment",
    "site_config.route_zone", "site_config.zone", "site_config.checkpoint", "site_config.alert_rule_config",
    "site_config.map_area", "site_config.offline_pack",
    "sync.node_state",  # this station's identity for the cloud link
})
# Station files that are activity; models, map packs and map caches stay.
FILES = ("evidence", "uploads", "recordings", "exports", "blobs", "demo.json")


def _tables() -> list[str]:
    import importlib  # noqa: PLC0415
    import pkgutil  # noqa: PLC0415

    from . import models  # noqa: PLC0415
    for m in pkgutil.iter_modules(models.__path__):
        importlib.import_module(f"{models.__name__}.{m.name}")
    return sorted(Base.metadata.tables)


def activity_tables() -> list[str]:
    return [t for t in _tables() if t not in KEEP]


def clear_activity(db: Session, data_dir: str | None = None) -> dict:
    """Empties every activity table in one statement. Postgres refuses (and nothing changes) if a kept table still
    points at one of them, so the setup can't be left half-linked."""
    tables = activity_tables()
    counts = {t: db.execute(text(f"select count(*) from {t}")).scalar_one() for t in tables}
    db.execute(text(f"truncate {', '.join(tables)} restart identity"))
    db.commit()
    root = pathlib.Path(data_dir or get_settings().data_dir)
    files = 0
    for name in FILES:
        p = root / name
        if p.is_dir():
            files += sum(1 for f in p.rglob("*") if f.is_file())
            shutil.rmtree(p)
        elif p.exists():
            files += 1
            p.unlink()
    return {"rows": sum(counts.values()), "tables": len(tables), "files": files}

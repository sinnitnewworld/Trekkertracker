"""Hazard detections from drone video: possible fall (A4), dangerous wildlife (A8), fire and smoke (A9), trail
obstruction or landslide (A10). Night-time people (A12) are ordinary person detections from a thermal model and go
through the same count and placement rules as A1.

These rules only turn a model's detections into alerts. Which classes a model can see depends on the model loaded
from the registry (permissive licences only, D39). Falls (`person_lying`) come from the optional fall model (D78,
grounding.py); no smoke, fire, wildlife or obstruction model is installed yet, so a site sees those alerts only once
such a model is added.

Wildlife: only the site's list of dangerous animals raises an alert; every other animal is ignored (D44).
"""
import uuid
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models.operations import Observation
from ..models.platform import Site
from ..models.site_config import ConfigVersion, Zone
from ..rules.alerts import Candidate, upsert
from ..rules.engine import params

# Detector class → rule. Models name classes differently; these are the names our registry entries map to.
FALL = {"person_lying", "fallen_person", "fall"}
FIRE = {"fire", "flame", "hotspot"}
SMOKE = {"smoke"}
OBSTRUCTION = {"obstruction", "landslide", "rockfall", "fallen_tree"}
# Used when a site hasn't set its own list (settings.wildlife). Site leads should set the animals of their area.
DEFAULT_WILDLIFE = ["elephant", "leopard", "tiger", "bear", "gaur", "bison", "wild_boar", "king_cobra"]
NICE = {"wild_boar": "wild boar", "king_cobra": "king cobra"}


def wildlife(settings: dict | None) -> list[str]:
    return [str(x).lower() for x in ((settings or {}).get("wildlife") or DEFAULT_WILDLIFE)]


def rule_for(cls: str, settings: dict | None) -> str | None:
    c = cls.lower()
    if c in FALL:
        return "A4"
    if c in FIRE or c in SMOKE:
        return "A9"
    if c in OBSTRUCTION:
        return "A10"
    if c in wildlife(settings):
        return "A8"
    return None


def _trail_distance_m(db: Session, o: Observation, v: uuid.UUID) -> int | None:
    d = db.scalar(text("""
        SELECT min(ST_Distance(geography(r.geom), geography(o.geom))) FROM site_config.route r, perception.observation o
        WHERE o.id = :o AND r.config_version_id = :v AND o.geom IS NOT NULL"""), {"o": o.id, "v": v})
    return int(d) if d is not None else None


def check(db: Session, o: Observation, now: datetime) -> dict | None:
    """Raises or refreshes the alert for one stored observation, if its class is a hazard. Returns the alert info."""
    # Read fresh: a video pipeline keeps one session for hours, and the site lead may change the list meanwhile.
    settings = db.scalar(select(Site.settings).where(Site.id == o.site_id).execution_options(populate_existing=True))
    rule = rule_for(o.cls, settings)
    if rule is None:
        return None
    v = db.scalar(select(ConfigVersion.id).where(ConfigVersion.site_id == o.site_id,
                                                 ConfigVersion.status == "published"))
    if v is None:
        return None
    p = params(db, v, rule) or {}
    if o.confidence < float(p.get("conf", 0.5)):
        return None
    zone = db.get(Zone, o.zone_id) if o.zone_id else None
    where = zone.label if zone else "an unplaced spot"
    lon = lat = None
    if o.geom is not None:
        lon, lat = db.execute(text("SELECT ST_X(geom), ST_Y(geom) FROM perception.observation WHERE id = :o"),
                              {"o": o.id}).one()
    conf = f" (confidence {o.confidence:.2f})"
    c = o.cls.lower()
    zkey = str(o.zone_id or o.instruction_id or o.video_source_id)
    if rule == "A4":
        cand = Candidate("A4", "critical", f"fall:{zkey}", f"Possible fall, {where}{conf}")
    elif rule == "A9":
        smoke = c in SMOKE
        cand = Candidate("A9", "warning" if smoke else "critical", f"{'smoke' if smoke else 'fire'}:{zkey}",
                         f"Possible {'smoke' if smoke else 'fire'}, {where}{conf}")
    elif rule == "A10":
        cand = Candidate("A10", "warning", f"obstruction:{zkey}",
                         f"Trail may be blocked ({c.replace('_', ' ')}), {where}{conf}")
    else:
        dist = _trail_distance_m(db, o, v)
        near = float(p.get("near_m", 300))
        if dist is not None and dist > near:
            return None  # far from the trail: not a danger to trekkers
        away = f"{dist} m from the trail, " if dist is not None else ""
        cand = Candidate("A8", "warning", f"wildlife:{c}:{zkey}",
                         f"{NICE.get(c, c).capitalize()} {away}{where}{conf}")
    cand.zone_id, cand.lon, cand.lat, cand.confidence = o.zone_id, lon, lat, o.confidence
    alert, created = upsert(db, o.site_id, cand, now)
    if o.evidence_id and str(o.evidence_id) not in (alert.evidence_ids or []):
        alert.evidence_ids = [*(alert.evidence_ids or []), str(o.evidence_id)]
    return {"alert_id": alert.id, "rule": rule, "created": created}

"""Daily retention job (T-PRV-3, T-MIN-2), on the field station and in the cloud.

Reads `site.retention_policy`:
    routine_evidence_days, incident_evidence_days, raw_video_days, position_fix_days   (required, no defaults: O5)
    min_evidence_days                                                                (optional; T-MIN-2)

- Evidence held by an open incident is kept. Once the incident is resolved, `incident_evidence_days` runs from then.
- Evidence from a zone and day where a group with minors was on the trail uses `min_evidence_days`.
- A field station with a cloud link only deletes what the cloud has acknowledged (data architecture §2.7). Raw video
  (uploads and the live recordings, D80) never leaves the site, so it is pruned by age alone.
- Deletions are local to each node and are never synced, so they can't remove the other side's copy early.
- The audit log gets counts only, never content.
"""
import pathlib
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import audit
from .config import get_settings
from .models.operations import Upload
from .models.platform import Site

REQUIRED = ("routine_evidence_days", "incident_evidence_days", "raw_video_days", "position_fix_days")


def missing_policy(site: Site) -> list[str]:
    p = site.retention_policy or {}
    return [k for k in REQUIRED if not isinstance(p.get(k), int) or p[k] < 1]


def _needs_ack() -> bool:
    s = get_settings()
    return s.role != "cloud" and bool(s.cloud_url)


def _unlink(uri: str) -> None:
    if uri.startswith("file://"):
        pathlib.Path(urlparse(uri).path).unlink(missing_ok=True)


def run(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    site = db.get(Site, site_id)
    missing = missing_policy(site)
    if missing:
        return {"skipped": "no retention policy", "missing": missing}
    p = site.retention_policy
    days = lambda k: now - timedelta(days=int(p[k]))  # noqa: E731
    minors_days = int(p.get("min_evidence_days") or p["routine_evidence_days"])
    ack = _needs_ack()
    acked = ("AND NOT EXISTS (SELECT 1 FROM sync.outbox o WHERE o.record_id = {t}.id AND o.pushed_at IS NULL)"
             if ack else "")
    counts = {}

    # Evidence: which incident (if any) holds it, and whether a group with minors was in that zone that day.
    rows = db.execute(text(f"""
        WITH held AS (
            SELECT (jsonb_array_elements_text(a.evidence_ids::jsonb))::uuid AS evidence_id,
                   bool_or(i.resolved_at IS NULL) AS open, max(i.resolved_at) AS resolved_at
            FROM safety.alert a JOIN safety.incident i ON i.alert_id = a.id
            WHERE a.site_id = :s GROUP BY 1),
        minors AS (
            SELECT DISTINCT o.evidence_id FROM perception.observation o
            JOIN booking.trek t ON t.site_id = o.site_id
                 AND o.frame_t::date BETWEEN t.start_date AND t.end_date
            JOIN site_config.route_zone rz ON rz.route_id = t.route_id AND rz.zone_id = o.zone_id
            JOIN booking.registration r ON r.trek_id = t.id AND r.minors_present
            WHERE o.site_id = :s AND o.evidence_id IS NOT NULL)
        SELECT e.id, e.object_uri, e.sha256, e.captured_at, h.open, h.resolved_at, (m.evidence_id IS NOT NULL) minors
        FROM perception.evidence e
        LEFT JOIN held h ON h.evidence_id = e.id
        LEFT JOIN minors m ON m.evidence_id = e.id
        WHERE e.site_id = :s AND e.retention_class <> 'reference'
          -- zone reference pictures (A10) are kept until retired; they show the trail, not people
          {"AND e.uploaded_at IS NOT NULL " + acked.format(t="e") if ack else ""}
    """), {"s": site_id}).all()
    expired = []
    for r in rows:
        if r.open:
            continue
        if r.resolved_at is not None:
            expired_at = r.resolved_at + timedelta(days=int(p["incident_evidence_days"]))
        elif r.minors:
            expired_at = r.captured_at + timedelta(days=minors_days)
        else:
            expired_at = r.captured_at + timedelta(days=int(p["routine_evidence_days"]))
        if expired_at <= now:
            expired.append(r)
    if expired:
        ids = [r.id for r in expired]
        db.execute(text("UPDATE perception.observation SET evidence_id = NULL WHERE evidence_id = ANY(:i)"), {"i": ids})
        db.execute(text("DELETE FROM perception.evidence WHERE id = ANY(:i)"), {"i": ids})
        for r in expired:
            _unlink(r.object_uri)
            if get_settings().role == "cloud":
                from .sync.core import blob_path
                still = db.scalar(text("SELECT 1 FROM perception.evidence WHERE sha256 = :h LIMIT 1"), {"h": r.sha256})
                if not still:
                    blob_path(r.sha256).unlink(missing_ok=True)
                    db.execute(text("DELETE FROM sync.blob WHERE sha256 = :h"), {"h": r.sha256})
    counts["evidence"] = len(expired)

    res = db.execute(text(f"""
        DELETE FROM tracking.position_fix f WHERE f.site_id = :s AND f.fixed_at < :cut {acked.format(t="f")}"""),
                     {"s": site_id, "cut": days("position_fix_days")})
    counts["position_fixes"] = res.rowcount

    pruned = 0
    for up in db.scalars(select(Upload).where(Upload.site_id == site_id, Upload.created_at < days("raw_video_days"),
                                              Upload.status != "pruned")).all():
        if up.path:
            pathlib.Path(up.path).unlink(missing_ok=True)
        up.status = "pruned"
        pruned += 1
    counts["raw_video_files"] = pruned
    # Live recordings (D80) are raw video too: same limit.
    from .aerial.recordings import prune  # noqa: PLC0415
    counts["recording_pieces"] = prune(db, site_id, days("raw_video_days"))

    audit.record(db, action="retention.run", actor_kind="system", site_id=site_id,
                 payload={**counts, "waited_for_cloud": ack})
    db.commit()
    return counts

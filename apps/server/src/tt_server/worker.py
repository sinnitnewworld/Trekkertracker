"""Field-station background worker: runs the rules, pages for unacknowledged alerts, delivers queued SMS, marks
silent video streams as stalled and analyses queued uploads.

    uv run tt-worker            # every worker_interval_s seconds, for the site in TT_SITE_ID or every site
"""
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import links, retention, weather, webhooks
from .api.partner import send_daily_reports
from .api.devices import purge_unbound
from .api.status import worker_beat
from .config import get_settings
from .db import get_session
from .models.operations import VideoSource
from .models.platform import Site
from . import maps
from .perception.uploads import process_queued
from .rules.engine import evaluate
from .safety.attention import page_unacknowledged
from .safety.delivery import deliver_queued
from .sync.capture import update_where

log = logging.getLogger("tt.worker")


def run_once(db: Session, now: datetime | None = None, site_ids: list[uuid.UUID] | None = None) -> dict:
    now = now or datetime.now(UTC)
    if site_ids is None:
        sid = get_settings().site_id
        site_ids = [uuid.UUID(sid)] if sid else list(db.scalars(select(Site.id)).all())
    out = {}
    update_where(db, VideoSource, VideoSource.status == "live", VideoSource.last_frame_at < now - timedelta(seconds=15),
                 status="stalled")
    for sid in site_ids:
        if get_settings().weather and get_settings().role != "cloud":
            site = db.get(Site, sid)
            if site is not None:
                weather.refresh(db, site, now)
        alerts = evaluate(db, sid, now)
        pages = page_unacknowledged(db, sid, now)
        sms = deliver_queued(db, sid, now)
        db.commit()
        out[str(sid)] = {"alerts": len(alerts), "pages": len(pages), **sms}
        out[str(sid)]["unbound_purged"] = purge_unbound(db, now)
        db.commit()
        if _daily_done.get(sid) != now.date():
            out[str(sid)]["retention"] = retention.run(db, sid, now)
            if get_settings().role == "cloud":
                out[str(sid)]["daily_reports"] = send_daily_reports(db, sid, now.date() - timedelta(days=1))
            _daily_done[sid] = now.date()
    if get_settings().role == "cloud":
        out["webhooks"] = {"queued": webhooks.generate(db), **webhooks.deliver_due(db, now)}
    elif get_settings().lora or get_settings().satellite:
        out["links"] = links.tick(db)  # camps ↔ base without internet (R3)
    return out


# Daily jobs (retention T-PRV-3, company daily report) run on the first pass of each day. Both are safe to repeat,
# so a restart that runs them again does no harm.
_daily_done: dict = {}


def main() -> None:
    from .observability import setup_logging  # noqa: PLC0415

    setup_logging(get_settings().log_format)
    every = get_settings().worker_interval_s
    log.info("worker started, every %s s", every)
    while True:
        db = next(get_session())
        try:
            log.info("%s", run_once(db))
            worker_beat()
            if process_queued(db):
                log.info("analysed an upload")
            if maps.process_requests(db):
                log.info("made a map pack")
        except Exception:  # keep running; the next pass retries
            log.exception("worker pass failed")
            db.rollback()
        finally:
            db.close()
        time.sleep(every)


if __name__ == "__main__":
    main()

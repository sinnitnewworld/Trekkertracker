"""Field-station background worker: runs the rules, pages for unacknowledged alerts, delivers queued SMS, marks
silent video streams as stalled and analyses queued uploads.

    uv run tt-worker            # every worker_interval_s seconds, for the site in TT_SITE_ID or every site
"""
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_session
from .models.operations import VideoSource
from .models.platform import Site
from .perception.uploads import process_queued
from .rules.engine import evaluate
from .safety.attention import page_unacknowledged
from .safety.delivery import deliver_queued

log = logging.getLogger("tt.worker")


def run_once(db: Session, now: datetime | None = None, site_ids: list[uuid.UUID] | None = None) -> dict:
    now = now or datetime.now(UTC)
    if site_ids is None:
        sid = get_settings().site_id
        site_ids = [uuid.UUID(sid)] if sid else list(db.scalars(select(Site.id)).all())
    out = {}
    db.execute(update(VideoSource).where(VideoSource.status == "live",
                                         VideoSource.last_frame_at < now - timedelta(seconds=15)).values(status="stalled"))
    for sid in site_ids:
        alerts = evaluate(db, sid, now)
        pages = page_unacknowledged(db, sid, now)
        sms = deliver_queued(db, sid, now)
        db.commit()
        out[str(sid)] = {"alerts": len(alerts), "pages": len(pages), **sms}
    return out


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    every = get_settings().worker_interval_s
    log.info("worker started, every %s s", every)
    while True:
        db = next(get_session())
        try:
            log.info("%s", run_once(db))
            if process_queued(db):
                log.info("analysed an upload")
        except Exception:  # keep running; the next pass retries
            log.exception("worker pass failed")
            db.rollback()
        finally:
            db.close()
        time.sleep(every)


if __name__ == "__main__":
    main()

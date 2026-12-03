"""Field station sync agent (`tt-sync`). Pushes the outbox, pulls cloud changes, then uploads evidence files.

    TT_CLOUD_URL=https://cloud.example TT_SYNC_TOKEN=… TT_NODE_ID=field:site-01 tt-sync          # runs forever
    tt-sync --once                                                                              # one round

Offline is normal: a failed round records the error, keeps everything queued and tries again next interval.
"""
import argparse
import json
import pathlib
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from urllib.parse import quote, urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models.operations import Evidence, Outbox
from ..models.platform import Site
from . import core

CHUNK = 4 << 20


class Http:
    """Talks to the cloud's /sync/v1 with the field station's token."""

    def __init__(self, base: str, token: str, timeout: float = 30):
        self.base, self.token, self.timeout = base.rstrip("/"), token, timeout

    def request(self, method: str, path: str, *, body: dict | None = None, data: bytes | None = None,
                headers: dict | None = None) -> tuple[int, dict, dict]:
        h = {"Authorization": f"Bearer {self.token}", **(headers or {})}
        if body is not None:
            data = json.dumps(body, default=str).encode()
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read()
                return r.status, dict(r.headers), (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                payload = json.loads(raw) if raw else {}
            except ValueError:
                payload = {"detail": raw[:200].decode(errors="replace")}
            return e.code, dict(e.headers), payload


class SyncError(Exception):
    pass


def _ok(resp, what: str) -> dict:
    code, _, body = resp
    if code >= 300:
        detail = body.get("detail") if isinstance(body, dict) else body
        if isinstance(detail, dict):
            detail = detail.get("title") or detail.get("code")
        raise SyncError(f"{what}: HTTP {code} {detail or ''}".strip())
    return body


def _local_file(uri: str) -> pathlib.Path | None:
    if uri.startswith("file://"):
        return pathlib.Path(urlparse(uri).path)
    return None


def upload_evidence(db: Session, http, site_id=None, limit: int = 50) -> int:
    """Lower priority than event data (T-SYNC-6): runs after push and pull, a few files per round."""
    sent = 0
    q = select(Evidence).where(Evidence.uploaded_at.is_(None)).order_by(Evidence.captured_at).limit(limit)
    if site_id is not None:
        q = q.where(Evidence.site_id == site_id)
    for e in db.scalars(q).all():
        path = _local_file(e.object_uri)
        if path is None or not path.exists():
            continue
        size = path.stat().st_size
        code, headers, body = http.request("HEAD", f"/sync/v1/blobs/{e.sha256}?size={size}")
        offset = int(headers.get("Upload-Offset") or headers.get("upload-offset") or 0) if code < 300 else 0
        with open(path, "rb") as f:
            f.seek(offset)
            while offset < size:
                chunk = f.read(CHUNK)
                body = _ok(http.request("PATCH", f"/sync/v1/blobs/{e.sha256}?size={size}", data=chunk,
                                        headers={"Upload-Offset": str(offset),
                                                 "Content-Type": "application/offset+octet-stream"}), "evidence")
                offset = int(body["offset"])
        e.uploaded_at = datetime.now(UTC)
        db.commit()
        sent += 1
    return sent


def sync_once(db: Session, http) -> dict:
    """One round: hello, push until empty, pull until caught up, retry parked, upload files, heartbeat."""
    s = get_settings()
    st = core.node_state(db, "cloud")
    st.last_attempt_at = datetime.now(UTC)
    db.commit()
    result = {"pushed": 0, "pulled": 0, "rejected": 0, "files": 0}
    try:
        sent_at = time.time()
        hello = _ok(http.request("POST", "/sync/v1/hello", body={"node": s.node_id, "schema_version":
                                                                 core.SCHEMA_VERSION, "node_time": sent_at}), "hello")
        rtt = time.time() - sent_at
        st.clock_offset_s = round(float(hello["cloud_time"]) + rtt / 2 - time.time(), 3)
        site_id = uuid.UUID(hello["site_id"]) if hello.get("site_id") else None
        if site_id and db.get(Site, site_id) is not None:
            st.site_id = site_id  # a brand-new camp kit gets the site row in its first pull
        upstream = hello.get("server_node")  # records that came from upstream are not sent back to it
        while True:
            records, last, more = core.collect(db, st.pushed_seq, skip_origin=upstream)
            if not records:
                if last > st.pushed_seq:  # only upstream's own records were left
                    st.pushed_seq = last
                    db.query(Outbox).filter(Outbox.seq <= last, Outbox.pushed_at.is_(None)).update(
                        {"pushed_at": datetime.now(UTC)})
                    db.commit()
                    if more:
                        continue
                break
            ack = _ok(http.request("POST", "/sync/v1/push", body={"node": s.node_id, "records": records}), "push")
            st.pushed_seq = max(st.pushed_seq, int(ack["accepted_seq"]))
            db.query(Outbox).filter(Outbox.seq <= st.pushed_seq, Outbox.pushed_at.is_(None)).update(
                {"pushed_at": datetime.now(UTC)})
            result["pushed"] += len(records)
            result["rejected"] += len(ack.get("rejected", []))
            db.commit()
            if not more or st.pushed_seq < last:
                break
        while True:
            page = _ok(http.request("GET", f"/sync/v1/pull?cursor={st.pull_cursor}&node_id={quote(s.node_id)}"),
                       "pull")
            if page["records"]:
                core.apply(db, "cloud", page["records"])
                result["pulled"] += len(page["records"])
            st = core.node_state(db, "cloud")
            st.pull_cursor = int(page["cursor"])
            db.commit()
            if not page.get("more"):
                break
        core.retry_parked(db)
        if site_id and st.site_id is None and db.get(Site, site_id) is not None:
            st.site_id = site_id
            db.commit()
        result["files"] = upload_evidence(db, http, st.site_id)
        status = core.status(db)
        _ok(http.request("POST", "/sync/v1/heartbeat", body={
            "queued": status["queued"], "oldest_unsent_s": status["oldest_unsent_s"],
            "files_waiting": status["files_waiting"], "parked": status["parked"],
            "clock_offset_s": st.clock_offset_s}), "heartbeat")
        st = core.node_state(db, "cloud")
        st.last_ok_at, st.last_error = datetime.now(UTC), None
        db.commit()
    except (SyncError, OSError, urllib.error.URLError, KeyError, ValueError) as e:
        db.rollback()
        st = core.node_state(db, "cloud")
        st.last_error = str(e)[:400]
        db.commit()
        result["error"] = st.last_error
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    s = get_settings()
    if not s.cloud_url or not s.sync_token:
        raise SystemExit("Set TT_CLOUD_URL and TT_SYNC_TOKEN (the field station's enrolment token) first.")
    from ..db import get_session
    http = Http(s.cloud_url, s.sync_token)
    while True:
        db = next(get_session())
        try:
            print(json.dumps({"at": datetime.now(UTC).isoformat(), **sync_once(db, http)}), flush=True)
        finally:
            db.close()
        if a.once:
            return
        time.sleep(s.sync_interval_s)

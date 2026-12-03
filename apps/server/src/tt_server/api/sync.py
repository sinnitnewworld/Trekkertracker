"""Sync API (T-SYNC-2/3/6/10), served by the cloud. Field stations authenticate with the token issued when they
were enrolled (DeviceEnrolment kind `field_station`, or `camp_kit` for camp links)."""
import time
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, webhooks
from ..auth.principal import Principal
from ..auth.security import token_hash
from ..config import get_settings
from ..db import get_session
from ..models.operations import Blob, ControlPoint
from ..models.platform import DeviceEnrolment
from ..sync import core
from .deps import problem, require_any

router = APIRouter(prefix="/sync/v1", tags=["sync"])
app_router = APIRouter(prefix="/app/v1", tags=["sync"])
NODE_KINDS = {"field_station", "camp_kit"}


def node(request: Request, db: Session = Depends(get_session)) -> DeviceEnrolment:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    e = db.scalars(select(DeviceEnrolment).where(DeviceEnrolment.token_hash == token_hash(token))).first() \
        if token else None
    if e is None or e.revoked_at is not None or e.kind not in NODE_KINDS:
        raise problem(401, "unauthenticated", "Unknown or revoked node token")
    e.last_seen_at = datetime.now(UTC)
    db.commit()
    return e


def _name(e: DeviceEnrolment) -> str:
    return f"{e.kind}:{e.id}"


def _heard(db: Session, e: DeviceEnrolment) -> None:
    """A camp kit syncing with the base counts as heard from (T-MD-10)."""
    cp = db.scalars(select(ControlPoint).where(ControlPoint.node_id == e.id)).first()
    if cp is not None:
        cp.last_heard_at, cp.last_heard_via = datetime.now(UTC), "sync"


@router.post("/hello")
def hello(body: dict = Body(default={}), e: DeviceEnrolment = Depends(node), db: Session = Depends(get_session)):
    if body.get("schema_version", core.SCHEMA_VERSION) not in core.ACCEPTED_SCHEMAS:
        raise problem(426, "update_required", "This field station needs a software update before it can sync",
                      "It keeps working offline in the meantime.")
    st = core.node_state(db, _name(e), e.site_id)
    if body.get("node_time"):
        st.clock_offset_s = round(time.time() - float(body["node_time"]), 3)
    db.commit()
    return {"cloud_time": time.time(), "site_id": str(e.site_id), "node": _name(e),
            "server_node": get_settings().node_id, "accepted_schemas": sorted(core.ACCEPTED_SCHEMAS)}


@router.post("/push")
def push(body: dict = Body(...), e: DeviceEnrolment = Depends(node), db: Session = Depends(get_session)):
    records = body.get("records") or []
    result = core.apply(db, _name(e), records, site_id=e.site_id)
    rejected = {r["id"] for r in result["rejected"]}
    webhooks.applied(db, [r for r in records if r.get("id") not in rejected])
    st = core.node_state(db, _name(e), e.site_id)
    st.pushed_seq = max(st.pushed_seq, result["accepted_seq"])
    st.last_ok_at = datetime.now(UTC)
    _heard(db, e)
    if result["rejected"]:
        audit.record(db, action="sync.rejected", actor_kind="node", actor_id=_name(e), site_id=e.site_id,
                     payload={"count": len(result["rejected"]), "codes": sorted({r["code"] for r in result["rejected"]})})
    db.commit()
    return result


@router.get("/pull")
def pull(cursor: int = 0, node_id: str | None = None, e: DeviceEnrolment = Depends(node),
         db: Session = Depends(get_session)):
    # node_id: the caller's own name; its own records (relayed through here) are not sent back to it.
    records, last, more = core.collect(db, cursor, site_id=e.site_id, skip_origin=node_id)
    return {"records": records, "cursor": last, "more": more}


@router.post("/heartbeat")
def heartbeat(body: dict = Body(default={}), e: DeviceEnrolment = Depends(node), db: Session = Depends(get_session)):
    st = core.node_state(db, _name(e), e.site_id)
    st.heartbeat = {k: body.get(k) for k in ("queued", "oldest_unsent_s", "files_waiting", "parked", "clock_offset_s",
                                             "disk_free_gb")}
    st.last_ok_at = datetime.now(UTC)
    _heard(db, e)
    db.commit()
    return {"ok": True}


@router.head("/blobs/{sha256}")
def blob_head(sha256: str, e: DeviceEnrolment = Depends(node), db: Session = Depends(get_session)):
    b = db.get(Blob, sha256)
    return Response(status_code=200 if b else 404,
                    headers={"Upload-Offset": str(b.offset if b else 0),
                             "Upload-Complete": "1" if b and b.complete_at else "0"})


@router.patch("/blobs/{sha256}")
async def blob_patch(sha256: str, request: Request, size: int, upload_offset: int = Header(alias="Upload-Offset"),
                     e: DeviceEnrolment = Depends(node), db: Session = Depends(get_session)):
    data = await request.body()
    try:
        b = core.blob_append(db, sha256, size, upload_offset, data)
    except ValueError as err:
        code, offset = err.args
        status = 409 if code == "offset" else 422
        raise problem(status, code if code != "offset" else "offset_mismatch",
                      {"offset": f"Resume from byte {offset}", "checksum": "File does not match its hash; start again",
                       "too_large": "More bytes than the declared size", "bad_hash": "Not a SHA-256"}[code])
    return {"offset": b.offset, "complete": b.complete_at is not None}


@app_router.get("/sites/{site_id}/sync")
def sync_status(site_id: uuid.UUID, db: Session = Depends(get_session),
                _: Principal = Depends(require_any("dashboard.view", "fleet.view"))):
    """Sync state for the dashboard header (T-SYNC-8)."""
    return core.status(db, site_id)

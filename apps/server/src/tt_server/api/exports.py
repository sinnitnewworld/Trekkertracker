"""Evidence export with chain of custody (T-ROLE-8, E-REG-1, doc 11 §11.5).

    request  (site lead, authority viewer, compliance officer)  → step-up, reason and recipient required
    approve or refuse  (site lead or authority approver; never the person who asked)
    execute  (compliance officer): builds a zip of the frames, each checked against the hash stored when it was
             captured, with manifest.json listing every file's SHA-256 and the custody trail. The zip's own
             SHA-256 is recorded and shown, so the recipient can check nothing changed.

Every step is written to the audit log.
"""
import hashlib
import json
import pathlib
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..config import get_settings
from ..db import get_session
from ..models.operations import Alert, AuditEvent, Evidence, ExportRequest, Incident
from ..models.platform import User
from .deps import problem, require, require_any

router = APIRouter(prefix="/app/v1/sites/{site_id}/exports", tags=["evidence export"])
MAX_RANGE = timedelta(days=7)


class ExportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    incident_id: uuid.UUID | None = None
    from_at: datetime | None = None
    to_at: datetime | None = None
    reason: str = Field(min_length=10, max_length=1000)
    recipient: str = Field(min_length=3, max_length=200)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(None, max_length=1000)


def _name(db: Session, uid) -> str | None:
    u = db.get(User, uid) if uid else None
    return u.display_name if u else None


def _out(db: Session, r: ExportRequest) -> dict:
    inc = db.get(Incident, r.incident_id) if r.incident_id else None
    return {"id": str(r.id), "status": r.status, "incident": inc.code if inc else None,
            "incident_id": str(r.incident_id) if r.incident_id else None,
            "from_at": r.from_at.isoformat() if r.from_at else None, "to_at": r.to_at.isoformat() if r.to_at else None,
            "reason": r.reason, "recipient": r.recipient,
            "requested_by": _name(db, r.requested_by), "requested_at": r.created_at.isoformat(),
            "decided_by": _name(db, r.decided_by), "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            "decision_note": r.decision_note, "executed_by": _name(db, r.executed_by),
            "executed_at": r.executed_at.isoformat() if r.executed_at else None,
            "files": len((r.manifest or {}).get("files", [])), "package_sha256": r.package_sha256}


def _get(db: Session, site_id: uuid.UUID, export_id: uuid.UUID) -> ExportRequest:
    r = db.get(ExportRequest, export_id)
    if r is None or r.site_id != site_id:
        raise problem(404, "not_found", "Export request not found")
    return r


@router.get("")
def list_exports(site_id: uuid.UUID, db: Session = Depends(get_session),
                 _: Principal = Depends(require_any("evidence.export.request", "evidence.export.approve",
                                                    "evidence.export.execute"))):
    rows = db.scalars(select(ExportRequest).where(ExportRequest.site_id == site_id)
                      .order_by(ExportRequest.created_at.desc())).all()
    return [_out(db, r) for r in rows]


@router.post("", status_code=201)
def request_export(site_id: uuid.UUID, body: ExportIn, db: Session = Depends(get_session),
                   p: Principal = Depends(require("evidence.export.request"))):
    if body.incident_id:
        inc = db.get(Incident, body.incident_id)
        if inc is None or inc.site_id != site_id:
            raise problem(422, "validation_failed", "That incident isn't at this site")
    elif not (body.from_at and body.to_at) or body.to_at <= body.from_at or body.to_at - body.from_at > MAX_RANGE:
        raise problem(422, "validation_failed", "Choose an incident, or a time range of at most 7 days")
    r = ExportRequest(site_id=site_id, requested_by=p.user_id, incident_id=body.incident_id, from_at=body.from_at,
                      to_at=body.to_at, reason=body.reason, recipient=body.recipient)
    db.add(r)
    db.flush()
    audit.record(db, action="export.requested", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="export_request", entity_id=str(r.id), payload={"recipient": body.recipient})
    db.commit()
    return _out(db, r)


def _decide(db: Session, site_id: uuid.UUID, export_id: uuid.UUID, p: Principal, approve: bool, note: str | None):
    r = _get(db, site_id, export_id)
    if r.status != "requested":
        raise problem(409, "already_decided", f"This request is already {r.status}")
    if r.requested_by == p.user_id:
        raise problem(403, "same_person", "Someone other than the person who asked must decide")
    if not approve and not (note and note.strip()):
        raise problem(422, "validation_failed", "Say why the request is refused")
    r.status = "approved" if approve else "refused"
    r.decided_by, r.decided_at, r.decision_note = p.user_id, datetime.now(UTC), note
    audit.record(db, action=f"export.{r.status}", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="export_request", entity_id=str(r.id))
    db.commit()
    return _out(db, r)


@router.post("/{export_id}/approve")
def approve(site_id: uuid.UUID, export_id: uuid.UUID, body: Decision, db: Session = Depends(get_session),
            p: Principal = Depends(require("evidence.export.approve"))):
    return _decide(db, site_id, export_id, p, True, body.note)


@router.post("/{export_id}/refuse")
def refuse(site_id: uuid.UUID, export_id: uuid.UUID, body: Decision, db: Session = Depends(get_session),
           p: Principal = Depends(require("evidence.export.approve"))):
    return _decide(db, site_id, export_id, p, False, body.note)


def _evidence_in_scope(db: Session, r: ExportRequest) -> list[Evidence]:
    if r.incident_id:
        inc = db.get(Incident, r.incident_id)
        alert = db.get(Alert, inc.alert_id)
        ids = [uuid.UUID(str(x)) for x in (alert.evidence_ids or [])]
        return db.scalars(select(Evidence).where(Evidence.id.in_(ids)).order_by(Evidence.captured_at)).all() \
            if ids else []
    return db.scalars(select(Evidence).where(Evidence.site_id == r.site_id, Evidence.captured_at >= r.from_at,
                                             Evidence.captured_at <= r.to_at).order_by(Evidence.captured_at)).all()


def _file(e: Evidence) -> pathlib.Path | None:
    if e.object_uri.startswith("file://"):
        p = pathlib.Path(urlparse(e.object_uri).path)
        if p.exists():
            return p
    from ..sync.core import blob_path  # in the cloud, the frame arrived as a blob
    b = blob_path(e.sha256)
    return b if b.exists() else None


@router.post("/{export_id}/execute")
def execute(site_id: uuid.UUID, export_id: uuid.UUID, db: Session = Depends(get_session),
            p: Principal = Depends(require("evidence.export.execute"))):
    r = _get(db, site_id, export_id)
    if r.status != "approved":
        raise problem(409, "not_approved", "Only an approved request can be executed")
    files, problems = [], []
    for e in _evidence_in_scope(db, r):
        path = _file(e)
        if path is None:
            problems.append({"evidence_id": str(e.id), "problem": "file not found (deleted by retention?)"})
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != e.sha256:
            problems.append({"evidence_id": str(e.id), "problem": "file does not match its recorded hash"})
            continue
        files.append((e, path))
    if not files:
        raise problem(422, "nothing_to_export", "No evidence files could be exported for this request",
                      "; ".join(x["problem"] for x in problems) or "No evidence in scope")
    custody = [{"action": a.action, "at": a.at.isoformat(), "actor": a.actor_id, "hash": a.hash}
               for a in db.scalars(select(AuditEvent).where(AuditEvent.entity == "export_request",
                                                            AuditEvent.entity_id == str(r.id))
                                   .order_by(AuditEvent.seq)).all()]
    manifest = {"export_id": str(r.id), "site_id": str(site_id), "reason": r.reason, "recipient": r.recipient,
                "incident_id": str(r.incident_id) if r.incident_id else None,
                "from_at": r.from_at.isoformat() if r.from_at else None, "to_at": r.to_at.isoformat() if r.to_at else None,
                "created_at": datetime.now(UTC).isoformat(),
                "files": [{"name": f"evidence/{e.captured_at.strftime('%Y%m%dT%H%M%S')}_{e.id}.png",
                           "evidence_id": str(e.id), "sha256": e.sha256, "captured_at": e.captured_at.isoformat(),
                           "kind": e.kind} for e, _ in files],
                "not_included": problems, "custody": custody,
                "note": "Frames are as captured; nothing was cropped or edited. Check each file with SHA-256."}
    folder = pathlib.Path(get_settings().data_dir) / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"export-{r.id}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for (e, path), entry in zip(files, manifest["files"]):
            z.write(path, entry["name"])
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
    r.package_sha256 = hashlib.sha256(out.read_bytes()).hexdigest()
    r.package_path, r.manifest = str(out), manifest
    r.status, r.executed_by, r.executed_at = "executed", p.user_id, datetime.now(UTC)
    audit.record(db, action="export.executed", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="export_request", entity_id=str(r.id),
                 payload={"files": len(files), "package_sha256": r.package_sha256})
    db.commit()
    return _out(db, r)


@router.get("/{export_id}/package")
def package(site_id: uuid.UUID, export_id: uuid.UUID, db: Session = Depends(get_session),
            p: Principal = Depends(require("evidence.export.execute"))):
    r = _get(db, site_id, export_id)
    if r.status != "executed" or not r.package_path or not pathlib.Path(r.package_path).exists():
        raise problem(404, "not_found", "No package for this request")
    audit.record(db, action="export.downloaded", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="export_request", entity_id=str(r.id))
    db.commit()
    return FileResponse(r.package_path, media_type="application/zip", filename=f"evidence-export-{r.id}.zip",
                        headers={"X-Content-SHA256": r.package_sha256, "Cache-Control": "private, no-store"})

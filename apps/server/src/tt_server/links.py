"""LoRa data links and satellite messengers between camps and the base (D56, T-MD-7, T-MD-8).

LoRa carries a compact message set with record ids, so the base learns of roll calls, scans, turn backs, alerts
and incidents while the camp has no internet. Each message is a small binary frame of at most `lora_max_bytes`
(scans as raw 16-byte ids, about four to a 200-byte message; other kinds as compressed JSON); a roll call that
doesn't fit is split. Messages wait in a priority queue (incident → alert →
overdue and turn back → roll call and scans → group status → heartbeat) and are relayed camp to camp up to
`lora_max_hops`. Each has an id, so a message heard twice (directly and via a relay) is kept once, and the full
sync later merges the same records by id.

The satellite messenger sends short text only: a status summary every few hours (counts only, no names or codes of
people) and an incident summary once a person has escalated an incident. Most messengers have no open API, so
the default adapter is "manual": the camp operator sends the text shown on screen, and the base operator pastes
what arrives (or a provider gateway posts it to `/sync/v1/satellite`).

Not proven with real radios: the serial adapter assumes a LoRa modem in transparent mode (one base64 line per
message). Choosing the radios and messenger is open question TQ7.
"""
import base64
import hashlib
import json
import os
import re
import struct
import time
import urllib.request
import uuid
import zlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models.operations import Alert, ControlPoint, Incident, LinkMessage, NodeState, Outbox
from .models.people import ScanEvent, TrekGroup, Trekker, TurnBack

PRIORITY = {"incident": 0, "alert": 1, "overdue": 2, "turn_back": 2, "roll_call": 3, "scans": 3,
            "group_status": 4, "heartbeat": 5}
SCAN_KIND = {"check_in": "ci", "checkpoint": "cp", "camp_in": "in", "camp_out": "out", "check_out": "co"}
KIND_SCAN = {v: k for k, v in SCAN_KIND.items()}
HEARTBEAT_EVERY = timedelta(minutes=15)


# ---------------------------------------------------------------- encoding

def _u(x) -> str:
    """A UUID in 22 characters."""
    return base64.urlsafe_b64encode(uuid.UUID(str(x)).bytes).decode().rstrip("=")


def _uuid(s: str) -> uuid.UUID:
    return uuid.UUID(bytes=base64.urlsafe_b64decode(s + "=="))


KINDS = ["incident", "alert", "overdue", "turn_back", "roll_call", "scans", "group_status", "heartbeat", "status"]
SCANS = ("roll_call", "scans")
_HEAD = struct.Struct(">BB8sI")  # version|kind, hops, message id, unix time


def _b(u22: str | None) -> bytes:
    return _uuid(u22).bytes if u22 else bytes(16)


def _s(raw: bytes) -> str | None:
    return None if raw == bytes(16) else _u(uuid.UUID(bytes=raw))


def encode(msg: dict) -> bytes:
    """Binary frame: header, sender, then for scans raw 16-byte ids (36 bytes a scan, about four in 200 bytes);
    for everything else zlib-compressed JSON."""
    node = msg["n"].encode()[:40]
    out = _HEAD.pack((1 << 4) | KINDS.index(msg["k"]), msg.get("h", 0), bytes.fromhex(msg["m"]), msg["t"])
    out += bytes([len(node)]) + node
    d = msg["d"]
    if msg["k"] in SCANS:
        base = min((r[2] for r in d["r"]), default=msg["t"])
        out += bytes([list(KIND_SCAN).index(d["k"])]) + _b(d.get("p")) + struct.pack(">I", base)
        for sid, tid, at in d["r"]:
            out += _b(sid) + _b(tid) + struct.pack(">I", at - base)
        return out
    return out + zlib.compress(json.dumps(d, separators=(",", ":")).encode(), 9)


def decode(raw: bytes) -> dict:
    vk, hops, mid, at = _HEAD.unpack_from(raw)
    if vk >> 4 != 1:
        raise ValueError("unknown version")
    i = _HEAD.size
    n = raw[i]
    node = raw[i + 1:i + 1 + n].decode()
    i += 1 + n
    kind = KINDS[vk & 0x0F]
    if kind in SCANS:
        k, place, (base,) = list(KIND_SCAN)[raw[i]], _s(raw[i + 1:i + 17]), struct.unpack_from(">I", raw, i + 17)
        i += 21
        rows = []
        while i + 36 <= len(raw):
            rows.append([_s(raw[i:i + 16]), _s(raw[i + 16:i + 32]), base + struct.unpack_from(">I", raw, i + 32)[0]])
            i += 36
        d = {"k": k, "p": place, "r": rows}
    else:
        d = json.loads(zlib.decompress(raw[i:]))
    return {"v": 1, "m": mid.hex(), "k": kind, "n": node, "t": at, "h": hops, "d": d}


def _msg(kind: str, data: dict, key: str) -> dict:
    node = get_settings().node_id
    mid = hashlib.sha256(f"{node}|{kind}|{key}".encode()).hexdigest()[:16]  # 8 bytes
    return {"v": 1, "m": mid, "k": kind, "n": node, "t": int(time.time()), "h": 0, "d": data}


def _queue(db: Session, msg: dict, channel: str = "lora", text_: str | None = None) -> LinkMessage | None:
    if db.scalar(select(LinkMessage.id).where(LinkMessage.msg_id == msg["m"], LinkMessage.direction == "out",
                                              LinkMessage.channel == channel)):
        return None
    lm = LinkMessage(msg_id=msg["m"], direction="out", channel=channel, priority=PRIORITY.get(msg["k"], 5),
                     kind=msg["k"], from_node=msg["n"], body=msg, text=text_, hops=msg.get("h", 0),
                     size_bytes=len(text_.encode()) if text_ else len(encode(msg)))
    db.add(lm)
    return lm


def _split(kind: str, head: dict, rows: list, key: str) -> list[dict]:
    """As many messages as needed so each fits the radio's payload."""
    limit = get_settings().lora_max_bytes
    out, chunk = [], []
    for r in rows:
        trial = _msg(kind, {**head, "r": [*chunk, r]}, f"{key}:{len(out)}")
        if chunk and len(encode(trial)) > limit:
            out.append(_msg(kind, {**head, "r": chunk}, f"{key}:{len(out)}"))
            chunk = [r]
        else:
            chunk.append(r)
    if chunk:
        out.append(_msg(kind, {**head, "r": chunk}, f"{key}:{len(out)}"))
    return out


# ---------------------------------------------------------------- what a camp sends

def _cursor(db: Session, name: str) -> NodeState:
    st = db.scalars(select(NodeState).where(NodeState.node == name)).first()
    if st is None:
        st = NodeState(node=name, pushed_seq=0, pull_cursor=0)
        db.add(st)
        db.flush()
    return st


def queue_changes(db: Session, now: datetime | None = None) -> int:
    """Turns this node's new changes into LoRa messages. Returns how many were queued."""
    now = now or datetime.now(UTC)
    s = get_settings()
    st = _cursor(db, "lora")
    rows = db.scalars(select(Outbox).where(Outbox.seq > st.pull_cursor, Outbox.origin_node == s.node_id,
                                           Outbox.op == "upsert").order_by(Outbox.seq).limit(2000)).all()
    msgs: list[dict] = []
    scans: dict[tuple, list] = {}
    for o in rows:
        p = o.payload
        if o.entity == "tracking.scan_event":
            place = p.get("point_id") or p.get("checkpoint_id")
            at = int(datetime.fromisoformat(p["scanned_at"]).timestamp())
            scans.setdefault((p["kind"], place, o.site_id), []).append([_u(p["id"]), _u(p["trekker_id"]), at])
        elif o.entity == "safety.alert" and p.get("status") == "open":
            kind = "overdue" if p.get("rule") == "A6" else "alert"
            g = db.get(TrekGroup, uuid.UUID(p["group_ids"][0])) if p.get("group_ids") else None
            msgs.append(_msg(kind, {"i": _u(p["id"]), "r": p.get("rule"), "s": p.get("severity"),
                                    "g": g.code if g else None, "x": (p.get("title") or "")[:80]}, f"a:{p['id']}"))
        elif o.entity == "safety.incident":
            inc = db.get(Incident, o.record_id)
            alert = db.get(Alert, inc.alert_id) if inc else None
            codes = [g.code for g in db.scalars(select(TrekGroup).where(TrekGroup.id.in_(
                [uuid.UUID(str(x)) for x in (alert.group_ids or [])]))).all()] if alert else []
            msgs.append(_msg("incident", {"i": _u(p["id"]), "c": p.get("code"), "st": p.get("status"), "g": codes,
                                          "x": (alert.title if alert else "")[:80]}, f"i:{p['id']}:{p.get('status')}"))
        elif o.entity == "identity.turn_back":
            tb = db.get(TurnBack, o.record_id)
            if tb is not None:
                g = db.get(TrekGroup, tb.new_group_id)
                n = db.scalar(select(func.count()).select_from(Trekker).where(Trekker.group_id == tb.new_group_id))
                msgs.append(_msg("turn_back", {"i": _u(tb.id), "g": g.code if g else None, "n": n,
                                               "r": tb.reason, "a": tb.approval}, f"t:{tb.id}:{tb.approval}"))
    for (kind, place, _site), items in scans.items():
        mk = "roll_call" if kind in ("camp_in", "camp_out") else "scans"
        head = {"k": SCAN_KIND[kind], "p": _u(place) if place else None}
        msgs += _split(mk, head, items, f"s:{items[0][0]}")
    n = sum(1 for m in msgs if _queue(db, m))
    if rows:
        st.pull_cursor = rows[-1].seq
    last_hb = db.scalar(select(func.max(LinkMessage.created_at)).where(LinkMessage.kind == "heartbeat",
                                                                       LinkMessage.direction == "out"))
    if s.control_point_id and (last_hb is None or now - last_hb >= HEARTBEAT_EVERY):
        if _queue(db, _msg("heartbeat", status_counts(db, s.control_point_id), f"hb:{int(now.timestamp())}")):
            n += 1
    db.commit()
    return n


def status_counts(db: Session, cp_id: str) -> dict:
    """Counts only (D12): groups and people this control point is responsible for, open alerts and incidents."""
    groups = db.scalars(select(TrekGroup).where(TrekGroup.owner_control_point_id == uuid.UUID(cp_id))).all()
    members = db.scalars(select(Trekker).where(Trekker.group_id.in_([g.id for g in groups]))).all() if groups else []
    cp = db.get(ControlPoint, uuid.UUID(cp_id))
    zone_ids = [uuid.UUID(z) for z in (cp.zone_ids or [])] if cp else []
    alerts = db.scalar(select(func.count()).select_from(Alert).where(
        Alert.status.in_(["open", "acknowledged", "escalated"]), Alert.zone_id.in_(zone_ids))) if zone_ids else 0
    incidents = db.scalar(select(func.count()).select_from(Incident).join(Alert, Alert.id == Incident.alert_id).where(
        Incident.resolved_at.is_(None), Alert.zone_id.in_(zone_ids))) if zone_ids else 0
    return {"g": len(groups), "p": sum(1 for m in members if m.status in ("at_camp", "on_trail", "checked_in")),
            "c": sum(1 for m in members if m.status == "at_camp"), "a": alerts, "i": incidents}


# ---------------------------------------------------------------- transports

class MemoryAir:
    """Radio for tests: who can hear whom (terrain), so relaying can be shown."""

    def __init__(self):
        self.inbox: dict[str, list[bytes]] = {}
        self.range: dict[str, set[str]] = {}

    def link(self, a: str, b: str) -> None:
        self.range.setdefault(a, set()).add(b)
        self.range.setdefault(b, set()).add(a)


class MemoryTransport:
    def __init__(self, air: MemoryAir, name: str):
        self.air, self.name = air, name

    def send(self, raw: bytes) -> None:
        for other in self.air.range.get(self.name, ()):
            self.air.inbox.setdefault(other, []).append(raw)

    def receive(self) -> list[bytes]:
        return self.air.inbox.pop(self.name, [])


class SerialTransport:
    """A LoRa modem in transparent mode on a serial port: one base64 line per message. The port's speed is set
    outside (e.g. `stty -F /dev/ttyUSB0 9600 raw`)."""

    def __init__(self, path: str):
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        self.buf = b""

    def send(self, raw: bytes) -> None:
        os.write(self.fd, base64.b64encode(raw) + b"\n")

    def receive(self) -> list[bytes]:
        try:
            self.buf += os.read(self.fd, 4096)
        except BlockingIOError:
            pass
        *lines, self.buf = self.buf.split(b"\n")
        out = []
        for line in lines:
            try:
                out.append(base64.b64decode(line.strip(), validate=True))
            except ValueError:
                continue  # radio noise
        return out


_memory_air = MemoryAir()


def transport():
    spec = get_settings().lora
    if spec.startswith("serial:"):
        return SerialTransport(spec.removeprefix("serial:"))
    if spec == "memory":
        return MemoryTransport(_memory_air, get_settings().node_id)
    return None


def send_due(db: Session, t, limit: int = 10) -> int:
    """Sends the most urgent queued LoRa messages first. Returns how many went."""
    due = db.scalars(select(LinkMessage).where(LinkMessage.direction == "out", LinkMessage.channel == "lora",
                                               LinkMessage.sent_at.is_(None))
                     .order_by(LinkMessage.priority, LinkMessage.created_at).limit(limit)).all()
    n = 0
    for m in due:
        m.attempts += 1
        try:
            t.send(encode({**m.body, "h": m.hops}))
            m.sent_at, m.last_error = datetime.now(UTC), None
            n += 1
        except OSError as e:
            m.last_error = str(e)[:200]
            break
    db.commit()
    return n


# ---------------------------------------------------------------- what the base (or a relaying camp) receives

def cp_by_node(db: Session, node: str) -> ControlPoint | None:
    """The camp kit a message came from (its TT_NODE_ID is camp-<last 6 of its id>)."""
    for cp in db.scalars(select(ControlPoint).where(ControlPoint.kind == "camp")).all():
        if node == f"camp-{str(cp.id)[-6:]}" or node == str(cp.id):
            return cp
    return None


def receive(db: Session, t) -> int:
    """Takes in what the radio heard. Returns how many new messages."""
    n = 0
    for raw in t.receive():
        try:
            msg = decode(raw)
        except (zlib.error, ValueError):
            continue
        if handle(db, msg, "lora"):
            n += 1
    db.commit()
    return n


def handle(db: Session, msg: dict, channel: str, text_: str | None = None) -> bool:
    s = get_settings()
    if msg.get("n") == s.node_id or db.scalar(select(LinkMessage.id).where(
            LinkMessage.msg_id == msg.get("m"), LinkMessage.direction == "in")):
        return False
    db.add(LinkMessage(msg_id=msg["m"], direction="in", channel=channel, priority=PRIORITY.get(msg["k"], 5),
                       kind=msg["k"], from_node=msg["n"], body=msg, text=text_, hops=msg.get("h", 0),
                       size_bytes=len(text_.encode()) if text_ else len(encode(msg))))
    cp = cp_by_node(db, msg["n"])
    if cp is not None:
        cp.last_heard_at, cp.last_heard_via = datetime.now(UTC), channel
    if msg["k"] in ("roll_call", "scans"):
        _apply_scans(db, msg["d"])
    # A camp passes messages on towards the base (T-MD-7).
    if channel == "lora" and s.role == "camp" and msg.get("h", 0) < s.lora_max_hops:
        _queue(db, {**msg, "h": msg.get("h", 0) + 1})
    return True


def _apply_scans(db: Session, d: dict) -> None:
    """The base records the scans now, with their real ids; the full sync later finds them already here."""
    kind = KIND_SCAN.get(d.get("k"))
    place = _uuid(d["p"]) if d.get("p") else None
    for sid, tid, at in d.get("r", []):
        sid, tid = _uuid(sid), _uuid(tid)
        tk = db.get(Trekker, tid)
        if tk is None or db.get(ScanEvent, sid) is not None:
            continue
        db.add(ScanEvent(id=sid, site_id=tk.site_id, trekker_id=tid, kind=kind, credential_kind="manual",
                         point_id=place if kind in ("camp_in", "camp_out", "check_in", "check_out") else None,
                         checkpoint_id=place if kind == "checkpoint" else None,
                         scanned_at=datetime.fromtimestamp(at, UTC)))
        if kind == "camp_in":
            tk.status = "at_camp"
        elif kind in ("camp_out", "checkpoint") and tk.status in ("at_camp", "checked_in"):
            tk.status = "on_trail"
        elif kind == "check_out":
            tk.status = "checked_out"
    db.flush()


def describe(m: LinkMessage) -> str:
    """One line for the dashboard."""
    d = (m.body or {}).get("d", {})
    k = m.kind
    if k == "roll_call":
        return f"Roll call {'arriving' if d.get('k') == 'in' else 'leaving'}: {len(d.get('r', []))} scanned"
    if k == "scans":
        return f"{len(d.get('r', []))} checkpoint scans"
    if k in ("alert", "overdue"):
        return f"{'Overdue' if k == 'overdue' else 'Alert'} ({d.get('s')}): {d.get('x')}"
    if k == "incident":
        return f"Incident {d.get('c')} ({d.get('st')}): {', '.join(d.get('g') or [])} {d.get('x') or ''}".strip()
    if k == "turn_back":
        return f"Turn back: {d.get('n')} people as {d.get('g')} ({d.get('r')}, {d.get('a')})"
    if k in ("heartbeat", "status"):
        return (f"Status: {d.get('g')} groups, {d.get('p')} people ({d.get('c')} at camp), "
                f"{d.get('a')} open alerts, {d.get('i')} incidents")
    return m.text or k


# ---------------------------------------------------------------- satellite (T-MD-8)

def _short(cp_id: str) -> str:
    return f"camp-{cp_id[-6:]}"


def satellite_status_text(db: Session, cp_id: str, now: datetime) -> str:
    c = status_counts(db, cp_id)
    return (f"TT1 S {_short(cp_id)} {now.strftime('%d%H%MZ')} G{c['g']} P{c['p']} C{c['c']} A{c['a']} "
            f"I{c['i']}")[:get_settings().satellite_max_chars]


def satellite_incident_text(db: Session, cp_id: str, inc: Incident, now: datetime) -> str:
    alert = db.get(Alert, inc.alert_id)
    codes = [g.code for g in db.scalars(select(TrekGroup).where(TrekGroup.id.in_(
        [uuid.UUID(str(x)) for x in (alert.group_ids or [])]))).all()] if alert else []
    return (f"TT1 I {_short(cp_id)} {now.strftime('%d%H%MZ')} {inc.code} {inc.status} {','.join(codes)}"
            )[:get_settings().satellite_max_chars]


def satellite_tick(db: Session, now: datetime | None = None, post=None) -> int:
    """Queues a status summary when due and an incident summary for each escalated incident not yet sent;
    sends them through the HTTP adapter if there is one. Returns how many were queued."""
    s = get_settings()
    if not s.satellite or not s.control_point_id:
        return 0
    now = now or datetime.now(UTC)
    n = 0
    last = db.scalar(select(func.max(LinkMessage.created_at)).where(
        LinkMessage.channel == "satellite", LinkMessage.direction == "out", LinkMessage.kind == "status"))
    if last is None or now - last >= timedelta(hours=s.satellite_every_h):
        txt = satellite_status_text(db, s.control_point_id, now)
        n += _queue(db, _msg("status", status_counts(db, s.control_point_id), f"sat:{now.isoformat()}"),
                    "satellite", txt) is not None
    cp = db.get(ControlPoint, uuid.UUID(s.control_point_id))
    zone_ids = [uuid.UUID(z) for z in (cp.zone_ids or [])] if cp else []
    if zone_ids:
        for inc in db.scalars(select(Incident).join(Alert, Alert.id == Incident.alert_id).where(
                Incident.resolved_at.is_(None), Alert.zone_id.in_(zone_ids))).all():
            msg = _msg("incident", {"c": inc.code, "st": inc.status}, f"sat-i:{inc.id}:{inc.status}")
            n += _queue(db, msg, "satellite", satellite_incident_text(db, s.control_point_id, inc, now)) is not None
    db.flush()
    if s.satellite.startswith("http:"):
        url = s.satellite.removeprefix("http:")
        for m in db.scalars(select(LinkMessage).where(LinkMessage.channel == "satellite",
                                                      LinkMessage.direction == "out",
                                                      LinkMessage.sent_at.is_(None))).all():
            m.attempts += 1
            try:
                (post or _post)(url, {"text": m.text})
                m.sent_at = now
            except OSError as e:
                m.last_error = str(e)[:200]
    db.commit()
    return n


def _post(url: str, body: dict) -> None:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15):
        pass


SAT_RE = re.compile(r"^TT1 (?P<k>[SI]) (?P<node>camp-[0-9a-f]{6}) (?P<at>\d{6}Z) (?P<rest>.*)$")


def parse_satellite(db: Session, text_: str, site_id=None) -> dict | None:
    """Reads a satellite text that arrived at the base. Returns the stored message, or None if it isn't ours.
    With `site_id` (the gateway's site), a message from another site's camp is not ours either."""
    m = SAT_RE.match(text_.strip())
    if not m:
        return None
    if site_id is not None:
        cp = cp_by_node(db, m["node"])
        if cp is None or cp.site_id != site_id:
            return None
    rest = m["rest"].split()
    if m["k"] == "S":
        vals = {x[0].lower(): int(x[1:]) for x in rest if len(x) > 1 and x[0] in "GPCAI" and x[1:].isdigit()}
        msg = {"v": 1, "m": hashlib.sha256(text_.encode()).hexdigest()[:16], "k": "status", "n": m["node"],
               "t": int(time.time()), "h": 0, "d": vals}
    else:
        code, status, groups = (rest + ["", "", ""])[:3]
        msg = {"v": 1, "m": hashlib.sha256(text_.encode()).hexdigest()[:16], "k": "incident", "n": m["node"],
               "t": int(time.time()), "h": 0, "d": {"c": code, "st": status, "g": [g for g in groups.split(",") if g]}}
    if not handle(db, msg, "satellite", text_.strip()):
        return {"duplicate": True}
    db.commit()
    return msg


def tick(db: Session) -> dict:
    """One pass for the worker: queue, send and receive LoRa; satellite summaries."""
    out = {}
    t = transport()
    if t is not None:
        out["lora_queued"] = queue_changes(db)
        out["lora_received"] = receive(db, t)
        out["lora_sent"] = send_due(db, t)
    if get_settings().satellite:
        out["satellite_queued"] = satellite_tick(db)
    return out

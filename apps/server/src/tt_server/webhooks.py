"""Partner webhooks (booking API §1.3). Sent from the cloud only.

Events come from the outbox, so a site that was offline all day produces them, in order, when it syncs, with
`occurred_at` set to when the thing really happened. Each delivery is signed:

    X-TT-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<body>")>

and retried with exponential backoff (1 min doubling, at most 1 h apart) for 24 hours until a 2xx response.
Payloads carry booking refs, counts and statuses only: no personal data, no evidence (D12, D46).
"""
import hashlib
import hmac
import http.client
import ipaddress
import json
import socket
import ssl
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import get_settings
from .ids import uuid7
from .models.operations import Alert, Incident, NodeState, Outbox, WebhookDelivery, WebhookSubscription
from .models.people import Registration, ScanEvent, TrekGroup, Trekker
from .perception.zones import alert_zone

EVENTS = ("registration.checked_in", "registration.on_trail", "registration.checked_out", "registration.cancelled",
          "registration.reconciliation", "registration.incident", "report.daily")
# Sent to subscriptions with no event list. report.daily is opt-in.
DEFAULT_EVENTS = set(EVENTS) - {"report.daily"}
RETRY_FOR = timedelta(hours=24)
INCIDENT_STATUS = {"open", "team_notified", "en_route", "on_scene", "resolved", "false_alarm"}


def sign(secret: str, t: int, body: bytes) -> str:
    return f"t={t},v1=" + hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()


def _public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """A globally routable unicast address. Covers private, loopback, link-local, carrier-grade NAT (100.64/10),
    192.0.0/24, documentation, benchmarking and reserved ranges, and IPv4 addresses written in IPv6 form."""
    if isinstance(ip, ipaddress.IPv6Address):
        for embedded in (ip.ipv4_mapped, ip.sixtofour, (ip.teredo or (None, None))[1]):
            if embedded is not None:
                return _public(embedded)
        if ip in ipaddress.ip_network("64:ff9b::/96"):  # NAT64: the IPv4 address in the last 32 bits decides
            return _public(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return ip.is_global and not ip.is_multicast


def resolve(url: str) -> tuple[str | None, str | None]:
    """(address to connect to, None) or (None, why this URL can't be used). HTTPS to a public address only.

    Delivery connects to the address returned here, so the check and the connection see the same address (no DNS
    rebinding between them, VAPT F2)."""
    u = urlparse(url)
    s = get_settings()
    if u.scheme != "https" and not (s.webhook_allow_private and u.scheme == "http"):
        return None, "Use an https:// URL"
    if not u.hostname:
        return None, "The URL has no host"
    if s.webhook_allow_private:  # tests and local demos only: any address, resolved when sending
        return u.hostname, None
    try:
        addrs = [a[4][0] for a in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80),
                                                       proto=socket.IPPROTO_TCP)]
    except OSError:
        return None, "The host name does not resolve"
    if not addrs:
        return None, "The host name does not resolve"
    for a in addrs:
        if not _public(ipaddress.ip_address(a.split("%")[0])):
            return None, "The URL points to a private network address"
    return addrs[0], None


def check_url(url: str) -> str | None:
    """Why this URL can't be used, or None."""
    return resolve(url)[1]


def _counts(db: Session, reg_id: uuid.UUID) -> tuple[int, int]:
    def n(kind):
        return db.scalar(select(func.count(func.distinct(ScanEvent.trekker_id)))
                         .join(Trekker, Trekker.id == ScanEvent.trekker_id)
                         .join(TrekGroup, TrekGroup.id == Trekker.group_id)
                         .where(TrekGroup.registration_id == reg_id, ScanEvent.kind == kind,
                                Trekker.role == "trekker")) or 0
    return n("check_in"), n("check_out")


def enqueue(db: Session, account_id: uuid.UUID | None, event: str, dedup_key: str, payload: dict,
            occurred_at: datetime) -> int:
    """Queues one delivery per matching subscription. The same dedup key is never queued twice."""
    if account_id is None or get_settings().role != "cloud":
        return 0
    n = 0
    for sub in db.scalars(select(WebhookSubscription).where(WebhookSubscription.operator_account_id == account_id,
                                                            WebhookSubscription.disabled_at.is_(None))).all():
        wanted = set(sub.events or []) or DEFAULT_EVENTS
        if event not in wanted:
            continue
        body = {"event_id": str(uuid7()), "type": event, "occurred_at": occurred_at.isoformat(), **payload}
        res = db.execute(insert(WebhookDelivery.__table__).values(
            id=uuid7(), subscription_id=sub.id, event=event, dedup_key=dedup_key, payload=body,
            occurred_at=occurred_at, status="queued", attempts=0, next_attempt_at=datetime.now(UTC),
            created_at=datetime.now(UTC)).on_conflict_do_nothing().returning(WebhookDelivery.__table__.c.id))
        n += len(res.all())
    return n


def registration_event(db: Session, reg_id: uuid.UUID, event: str, occurred_at: datetime | None = None,
                       extra: dict | None = None, dedup: str | None = None) -> int:
    reg = db.get(Registration, reg_id)
    if reg is None or not reg.booking_ref:
        return 0
    cin, cout = _counts(db, reg.id)
    payload = {"booking_ref": reg.booking_ref, "status": reg.status, "checked_in_count": cin,
               "checked_out_count": cout, **(extra or {})}
    return enqueue(db, reg.operator_account_id, event, dedup or f"{reg.id}:{event}", payload,
                   occurred_at or datetime.now(UTC))


def _when(o: Outbox, *keys) -> datetime:
    for k in keys:
        v = o.payload.get(k)
        if v:
            try:
                return datetime.fromisoformat(v)
            except ValueError:
                pass
    return o.created_at


def _incident(db: Session, o: Outbox) -> int:
    inc = db.get(Incident, o.record_id)
    if inc is None:
        return 0
    alert = db.get(Alert, inc.alert_id)
    zone = alert_zone(db, alert)
    status = inc.status if inc.status in INCIDENT_STATUS else (
        "false_alarm" if inc.outcome == "false_alarm" else "resolved" if inc.resolved_at else "open")
    n = 0
    group_ids = [uuid.UUID(str(g)) for g in (alert.group_ids if alert else [])]
    for g in db.scalars(select(TrekGroup).where(TrekGroup.id.in_(group_ids))).all() if group_ids else []:
        n += registration_event(db, g.registration_id, "registration.incident", _when(o, "resolved_at", "opened_at"),
                                extra={"incident": {"group_code": g.code, "zone": zone.label if zone else "Unknown",
                                                    "status": status,
                                                    "possible_involvement": len(group_ids) > 1}},
                                dedup=f"{inc.id}:{g.id}:{status}")
    return n


def _registration(db: Session, o: Outbox) -> int:
    status = o.payload.get("status")
    n = 0
    if status in {"checked_in", "on_trail", "checked_out", "cancelled"}:
        n += registration_event(db, o.record_id, f"registration.{status}", _when(o, "updated_at"))
    if o.payload.get("cancellation") == "pending_reconciliation":
        n += registration_event(db, o.record_id, "registration.reconciliation", _when(o, "updated_at"))
    return n


def generate(db: Session, limit: int = 2000) -> int:
    """Turns new outbox rows into queued deliveries. Returns how many were queued."""
    if get_settings().role != "cloud":
        return 0
    st = db.scalars(select(NodeState).where(NodeState.node == "webhooks")).first()
    if st is None:
        st = NodeState(node="webhooks", pushed_seq=0, pull_cursor=0)
        db.add(st)
        db.flush()
    rows = db.scalars(select(Outbox).where(Outbox.seq > st.pull_cursor,
                                           Outbox.entity.in_(["booking.registration", "safety.incident"]))
                      .order_by(Outbox.seq).limit(limit)).all()
    n = 0
    for o in rows:
        if o.op == "delete":
            continue
        if o.entity == "booking.registration":
            n += _registration(db, o)
        else:
            n += _incident(db, o)
    if rows:
        st.pull_cursor = rows[-1].seq
    db.commit()
    return n


def applied(db: Session, records: list[dict]) -> int:
    """Called after the cloud applies a field station's push: those changes produce events too."""
    if get_settings().role != "cloud":
        return 0
    n = 0
    for r in records:
        if r.get("op") == "delete":
            continue
        fake = Outbox(record_id=uuid.UUID(r["id"]), entity=r["entity"], op=r["op"], payload=r["payload"],
                      created_at=datetime.now(UTC))
        if r["entity"] == "booking.registration":
            n += _registration(db, fake)
        elif r["entity"] == "safety.incident":
            n += _incident(db, fake)
    db.commit()
    return n


class _PinnedHTTPS(http.client.HTTPSConnection):
    """HTTPS to a fixed address, still checking the certificate against the host name in the URL."""

    def __init__(self, host: str, port: int, address: str, timeout: float):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._address = address

    def connect(self) -> None:
        sock = socket.create_connection((self._address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, address: str, timeout: float):
        super().__init__(host, port, timeout=timeout)
        self._address = address

    def connect(self) -> None:
        self.sock = socket.create_connection((self._address, self.port), self.timeout)


def _post(url: str, body: bytes, headers: dict, timeout: float = 10) -> tuple[int, str]:
    """One POST to the address that passed the check. Redirects are not followed: a 3xx is a failed delivery."""
    address, why = resolve(url)
    if why:
        return 0, why
    u = urlparse(url)
    conn_cls = _PinnedHTTPS if u.scheme == "https" else _PinnedHTTP
    conn = conn_cls(u.hostname, u.port or (443 if u.scheme == "https" else 80), address, timeout)
    try:
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        conn.request("POST", path, body=body, headers={**headers, "Host": u.netloc})
        status = conn.getresponse().status
        return status, "" if 200 <= status < 300 else f"HTTP {status}"
    except (OSError, http.client.HTTPException) as e:
        return 0, str(e)[:200]
    finally:
        conn.close()


def deliver_due(db: Session, now: datetime | None = None, post=_post, limit: int = 100) -> dict:
    """Sends queued deliveries that are due, oldest event first."""
    now = now or datetime.now(UTC)
    out = {"sent": 0, "retry": 0, "failed": 0}
    due = db.scalars(select(WebhookDelivery).where(WebhookDelivery.status == "queued",
                                                   WebhookDelivery.next_attempt_at <= now)
                     .order_by(WebhookDelivery.occurred_at, WebhookDelivery.created_at).limit(limit)).all()
    for d in due:
        sub = db.get(WebhookSubscription, d.subscription_id)
        if sub is None or sub.disabled_at is not None:
            d.status, d.last_error = "failed", "Subscription removed"
            out["failed"] += 1
            continue
        body = json.dumps(d.payload, separators=(",", ":")).encode()
        t = int(now.timestamp())
        bad = check_url(sub.url)
        code, err = (0, bad) if bad else post(sub.url, body, {
            "Content-Type": "application/json", "User-Agent": "TrekkerTracker-Webhooks/1",
            "X-TT-Event": d.event, "X-TT-Delivery": str(d.id), "X-TT-Signature": sign(sub.secret, t, body)})
        d.attempts += 1
        if 200 <= code < 300:
            d.status, d.sent_at, d.last_error = "sent", now, None
            out["sent"] += 1
        elif now - d.created_at >= RETRY_FOR:
            d.status, d.last_error = "failed", err or f"HTTP {code}"
            out["failed"] += 1
        else:
            d.last_error = err or f"HTTP {code}"
            d.next_attempt_at = now + min(timedelta(minutes=2 ** (d.attempts - 1)), timedelta(hours=1))
            out["retry"] += 1
    db.commit()
    return out

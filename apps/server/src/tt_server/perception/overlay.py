"""Live overlay fan-out (T-VID-4, realtime API `overlay.frame`, lossy).

Analysis may run in another process (started by the media server for each stream), so overlay frames travel over
Postgres NOTIFY (payloads are small: boxes only, never pictures). The API process listens and hands each message to
the WebSocket subscribers of that video source. A slow subscriber loses frames instead of delaying others.
"""
import asyncio
import json
import threading
import uuid
from collections import defaultdict

from sqlalchemy import text
from sqlalchemy.orm import Session

CHANNEL = "tt_overlay"


def publish(db: Session, msg: dict) -> None:
    db.execute(text("SELECT pg_notify(:c, :p)"), {"c": CHANNEL, "p": json.dumps(msg, default=str)})
    db.commit()
    hub.dispatch(msg)  # same-process subscribers (and tests) without waiting for the listener


class Hub:
    def __init__(self):
        self._subs: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = defaultdict(set)
        self._lock = threading.Lock()
        self._seen: set[str] = set()
        self._listener: threading.Thread | None = None

    def subscribe(self, video_source_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=4)
        with self._lock:
            self._subs[video_source_id].add((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, video_source_id: str, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs[video_source_id] = {(lp, x) for lp, x in self._subs[video_source_id] if x is not q}

    def dispatch(self, msg: dict) -> None:
        key = msg.get("msg_id")
        with self._lock:
            if key:
                if key in self._seen:
                    return  # already delivered in-process; this copy came back through NOTIFY
                self._seen.add(key)
                if len(self._seen) > 5000:
                    self._seen.clear()
            targets = list(self._subs.get(str(msg.get("video_source_id")), ()))
        for loop, q in targets:
            loop.call_soon_threadsafe(_offer, q, msg)

    def start_listener(self, dsn: str) -> None:
        if self._listener is not None:
            return
        self._listener = threading.Thread(target=self._listen, args=(dsn,), daemon=True)
        self._listener.start()

    def _listen(self, dsn: str) -> None:
        import time  # noqa: PLC0415

        import psycopg  # noqa: PLC0415
        while True:
            try:
                with psycopg.connect(dsn.replace("postgresql+psycopg://", "postgresql://"), autocommit=True) as conn:
                    conn.execute(f"LISTEN {CHANNEL}")
                    for n in conn.notifies():
                        try:
                            self.dispatch(json.loads(n.payload))
                        except ValueError:
                            continue
            except Exception:  # noqa: BLE001 - reconnect after any database hiccup
                time.sleep(2)


def _offer(q: asyncio.Queue, msg: dict) -> None:
    if q.full():
        try:
            q.get_nowait()  # lossy: drop the oldest frame
        except asyncio.QueueEmpty:
            pass
    q.put_nowait(msg)


hub = Hub()


def new_msg_id() -> str:
    return uuid.uuid4().hex

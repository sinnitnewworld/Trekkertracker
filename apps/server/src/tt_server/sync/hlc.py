"""Hybrid logical clock (T-SYNC-5). Text form sorts in time order: `2026-12-02T10:58:03.120Z/0007/node`."""
import threading
from datetime import UTC, datetime

_lock = threading.Lock()
_last_ms = 0
_counter = 0


def _fmt(ms: int, counter: int, node: str) -> str:
    t = datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"
    return f"{t}/{counter:04d}/{node}"


def _parse_ms(hlc: str) -> tuple[int, int]:
    t, counter, _ = hlc.split("/", 2)
    dt = datetime.strptime(t, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    return int(dt.timestamp() * 1000), int(counter)


def now(node: str) -> str:
    """A new timestamp for a local event."""
    global _last_ms, _counter
    with _lock:
        wall = int(datetime.now(UTC).timestamp() * 1000)
        if wall > _last_ms:
            _last_ms, _counter = wall, 0
        else:
            _counter += 1
        return _fmt(_last_ms, _counter, node)


def receive(remote: str | None) -> None:
    """Move the clock past a timestamp received from another node, so later local events sort after it."""
    global _last_ms, _counter
    if not remote:
        return
    try:
        ms, counter = _parse_ms(remote)
    except ValueError:
        return
    with _lock:
        if ms > _last_ms or (ms == _last_ms and counter > _counter):
            _last_ms, _counter = ms, counter

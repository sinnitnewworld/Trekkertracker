"""Structured JSON logs and Prometheus metrics (T-OPS-6).

Logs carry no request bodies or query strings, so no personal data reaches them (T-PRV-1).
`/metrics` answers on the machine itself, or to a caller with `TT_METRICS_TOKEN`.
"""
import json
import logging
import threading
import time
from collections import defaultdict
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse

_lock = threading.Lock()
_requests: dict[tuple[str, str, str], int] = defaultdict(int)
_duration: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0])  # sum, count
BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5)
_hist: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0] * len(BUCKETS))


class JsonFormatter(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        out = {"t": datetime.fromtimestamp(r.created, UTC).isoformat(), "level": r.levelname.lower(),
               "logger": r.name, "msg": r.getMessage()}
        for k in ("method", "route", "status", "duration_ms"):
            if hasattr(r, k):
                out[k] = getattr(r, k)
        if r.exc_info:
            out["error"] = self.formatException(r.exc_info)
        return json.dumps(out, default=str)


def setup_logging(fmt: str = "json", level: str = "INFO", *, keep_existing: bool = False) -> None:
    root = logging.getLogger()
    if keep_existing and root.handlers:
        return
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter() if fmt == "json" else logging.Formatter("%(asctime)s %(name)s %(message)s"))
    root.handlers[:] = [h]
    root.setLevel(level)
    for noisy in ("httpx", "httpcore"):  # full request URLs; our own request log has the route template instead
        logging.getLogger(noisy).setLevel(logging.WARNING)


log = logging.getLogger("tt.http")


def instrument(app: FastAPI) -> None:
    from .config import get_settings  # noqa: PLC0415

    setup_logging(get_settings().log_format, keep_existing=True)
    @app.middleware("http")
    async def timing(request: Request, call_next):
        t0 = time.perf_counter()
        status = 500
        try:
            resp = await call_next(request)
            status = resp.status_code
            return resp
        finally:
            dt = time.perf_counter() - t0
            route = getattr(request.scope.get("route"), "path", None) or "unmatched"  # template, never real ids
            with _lock:
                _requests[(request.method, route, str(status))] += 1
                d = _duration[(request.method, route)]
                d[0] += dt
                d[1] += 1
                hist = _hist[(request.method, route)]
                for i, b in enumerate(BUCKETS):
                    if dt <= b:
                        hist[i] += 1
            if route != "/metrics":
                log.info("request", extra={"method": request.method, "route": route, "status": status,
                                           "duration_ms": round(dt * 1000, 1)})

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request):
        from .api.deps import problem  # noqa: PLC0415
        from .config import get_settings  # noqa: PLC0415

        s = get_settings()
        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        local = request.client is not None and request.client.host in ("127.0.0.1", "::1", "testclient")
        import hmac  # noqa: PLC0415

        good = bool(s.metrics_token) and hmac.compare_digest(token.encode(), (s.metrics_token or "").encode())
        if not (good or (not s.metrics_token and local)):
            raise problem(403, "forbidden", "Metrics are available on the station itself or with the metrics token")
        return PlainTextResponse(render(), media_type="text/plain; version=0.0.4")


def _esc(v: str) -> str:
    return v.replace("\\", "\\\\").replace('"', '\\"')


def render() -> str:
    lines = ["# HELP tt_http_requests_total HTTP requests by route template and status.",
             "# TYPE tt_http_requests_total counter"]
    with _lock:
        for (m, r, st), n in sorted(_requests.items()):
            lines.append(f'tt_http_requests_total{{method="{m}",route="{_esc(r)}",status="{st}"}} {n}')
        lines += ["# HELP tt_http_request_duration_seconds Request time.",
                  "# TYPE tt_http_request_duration_seconds histogram"]
        for (m, r), (total, count) in sorted(_duration.items()):
            lab = f'method="{m}",route="{_esc(r)}"'
            for b, c in zip(BUCKETS, _hist[(m, r)], strict=True):
                lines.append(f'tt_http_request_duration_seconds_bucket{{{lab},le="{b}"}} {c}')
            lines.append(f'tt_http_request_duration_seconds_bucket{{{lab},le="+Inf"}} {count}')
            lines.append(f"tt_http_request_duration_seconds_sum{{{lab}}} {total:.6f}")
            lines.append(f"tt_http_request_duration_seconds_count{{{lab}}} {count}")
    lines += _station_gauges()
    return "\n".join(lines) + "\n"


def _station_gauges() -> list[str]:
    """Degradation level, sync queue and disk per site, from the same checks as the status banner."""
    from sqlalchemy import select  # noqa: PLC0415

    from .api.status import status  # noqa: PLC0415
    from .config import get_settings  # noqa: PLC0415
    from .db import get_session  # noqa: PLC0415
    from .models.platform import Site  # noqa: PLC0415

    out = ["# HELP tt_degradation_level 0 all working … 4 use paper and radio.", "# TYPE tt_degradation_level gauge",
           "# HELP tt_sync_queued Records and files waiting to sync.", "# TYPE tt_sync_queued gauge"]
    db = next(get_session())
    try:
        sid = get_settings().site_id
        ids = [sid] if sid else [str(i) for i in db.scalars(select(Site.id)).all()]
        for i in ids:
            import uuid  # noqa: PLC0415

            st = status(db, uuid.UUID(i))
            out.append(f'tt_degradation_level{{site_id="{i}"}} {st["level"][1]}')
            if st["sync"]:
                out.append(f'tt_sync_queued{{site_id="{i}"}} {st["sync"]["queued"]}')
    except Exception:  # metrics must never break; the HTTP counters above still answer
        logging.getLogger("tt.metrics").exception("station gauges failed")
    finally:
        db.close()
    return out

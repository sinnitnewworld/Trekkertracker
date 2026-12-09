"""Request hardening from the QA security review: body size limits and browser security headers.

Body size limits are enforced while the body is read.

Several endpoints read the whole body before checking its size. This middleware stops a request as soon as it goes
over the limit, so an oversized or endless body can't fill the server's memory:

- `/api/v1/...` (booking partners and tracker gateways, reachable from the internet): 1 MB
- everything else: 16 MB (pictures up to 10 MB, sync chunks of 4 MB, route files up to 5 MB)
- drone video uploads (`PATCH .../uploads/{id}`) are exempt: they stream to disk and check their declared length.
"""
import json
import re

PARTNER_LIMIT = 1 << 20
DEFAULT_LIMIT = 16 << 20
_STREAMED = re.compile(r"^/app/v1/sites/[^/]+/uploads/[^/]+$")


def limit_for(method: str, path: str) -> int | None:
    if method == "PATCH" and _STREAMED.match(path):
        return None
    return PARTNER_LIMIT if path.startswith("/api/v1/") else DEFAULT_LIMIT


class TooLarge(Exception):
    pass


def _is_too_large(e: BaseException) -> bool:
    if isinstance(e, TooLarge):
        return True
    return isinstance(e, BaseExceptionGroup) and e.subgroup(TooLarge) is not None


async def _reject(send, limit: int) -> None:
    body = json.dumps({"type": "https://docs.trekkertracker.example/errors/too_large", "status": 413,
                       "code": "too_large", "title": f"Request is larger than {limit >> 20} MB"}).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/problem+json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = limit_for(scope["method"], scope["path"])
        if limit is None:
            return await self.app(scope, receive, send)
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            return await _reject(send, limit)
        seen = 0
        started = False

        async def counted():
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    raise TooLarge
            return msg

        async def tracked(msg):
            nonlocal started
            if msg["type"] == "http.response.start":
                started = True
            await send(msg)

        try:
            await self.app(scope, counted, tracked)
        except BaseException as e:  # Starlette's middleware may wrap it in an exception group
            if not _is_too_large(e):
                raise
            if not started:
                await _reject(send, limit)


# Full content security policy (T-SEC-9). The screens load nothing from other sites: scripts and styles come from
# the station, live video is proxied through it (WHEP) and the map, its workers and its tiles are local. Inline
# styles are allowed (React style attributes and the map library); inline scripts and eval are not.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; child-src 'self' blob:; "
       "media-src 'self' blob:; manifest-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; "
       "form-action 'self'")
# The API explorer (/docs, /redoc) loads its scripts from a CDN, so it keeps the smaller policy.
CSP_API_EXPLORER = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
_BASE_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"geolocation=(self), camera=(self), microphone=()"),
]
SECURITY_HEADERS = [*_BASE_HEADERS, (b"content-security-policy", CSP.encode())]
_EXPLORER_HEADERS = [*_BASE_HEADERS, (b"content-security-policy", CSP_API_EXPLORER.encode())]


def headers_for(path: str) -> list[tuple[bytes, bytes]]:
    return _EXPLORER_HEADERS if path in ("/docs", "/redoc", "/docs/oauth2-redirect") else SECURITY_HEADERS


class SecurityHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        extra = headers_for(scope["path"])

        async def add(msg):
            if msg["type"] == "http.response.start":
                have = {k.lower() for k, _ in msg.get("headers", [])}
                msg["headers"] = list(msg.get("headers", [])) + [h for h in extra if h[0] not in have]
            await send(msg)

        await self.app(scope, receive, add)


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v):
    """A CSV cell that a spreadsheet won't run as a formula: text starting with = + - @ (or a tab or return) gets a
    leading apostrophe, which spreadsheets show as plain text. Numbers are left as they are."""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v

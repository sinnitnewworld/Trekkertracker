# Security review

Checked on 2026-12-04 against the code on branch `ccr-0764290e-nwsxvq`. A code review by the build team, not an outside penetration test. Get an independent test before a site goes live.

## What was checked

| Area | Result | Evidence |
|---|---|---|
| Every API route has a login, key or token check | Pass. A script listed every route without a permission dependency; each one either checks inside (video overlay WebSocket, satellite gateway, media server hook, `/metrics`) or is public by design (login, PIN login, Tracker App start with a wristband code, health, CSV template, upload discovery). | Route scan in this review |
| Records from another site can't be read or changed | Pass after fixes (below). Path ids are checked against the site, draft or company account. | `test_security.py`, `test_aerial.py`, `test_r3.py` |
| Passwords and codes | Argon2 hashes; username and password at login (D76; a station can also require the authenticator code there); wrong passwords, codes and PINs throttled; PIN locks after five wrong tries. | `test_auth_api.py`, `test_security.py` |
| Step-up for risky actions | Publishing the map, people and roles, exports, keys ask for the authenticator code again. Escalating an alert never does (a delay could cost a life). | `test_auth_api.py`, `test_roles.py` |
| Sessions and CSRF | Session cookie is `HttpOnly`, `SameSite=Strict`, `Secure` when configured. Strict same-site cookies are not sent from other sites, which also blocks cross-site WebSocket hijacking. No CORS: screens and API share one origin. | `api/session.py` |
| Booking partners | API keys hashed; rate limit per key; closed schema; personal data refused; idempotency keys. | `test_booking_checkin.py`, `test_security.py` |
| Audit | Hash-chained audit log; tampering is detected. | `test_audit.py` |
| Logs | JSON logs carry the route template only: no bodies, query strings, frames or positions. | `test_observability.py` |
| Dependencies | `pip-audit` and `npm audit` run in CI. `npm audit`: 0 known issues. `pip-audit`'s first CI run found 7 advisories in Starlette 0.41.3 (the web framework under FastAPI) and 1 in pytest 8.3.4; fixed by upgrading (row 6 below). | `.github/workflows/ci.yml` |

## Found and fixed in this review

| # | Problem | Risk | Fix | Test |
|---|---|---|---|---|
| 1 | Many endpoints read the whole request body into memory before checking its size. | One large or endless upload could use up the server's memory (denial of service), worst on the internet-facing booking API. | Body limit enforced while reading: 1 MB on `/api/v1` (partners, gateways), 16 MB elsewhere. Drone video uploads keep their own streamed length check. | `test_oversized_bodies_are_stopped_while_reading` |
| 2 | GPX and KML route files were parsed with the standard XML parser, which accepts DOCTYPEs and entities. A bad number in a point caused a server error. | Entity expansion ("billion laughs") could tie up the server; errors were not in plain words. | Files that declare a DOCTYPE or entities are refused; bad coordinates give a plain 422. | `test_xml_with_entities_or_bad_numbers_is_refused` |
| 3 | The video overlay WebSocket checked the user's permission for the site in the address, but not that the video belonged to that site. | An operator of one site could see another site's detection boxes (no pictures). | The video's patrol must belong to the site. | `test_overlay_websocket_refuses_without_permission` |
| 4 | A pasted or gateway-delivered satellite message was not checked against the site. | A gateway token or operator of one site could put messages into another site's camp record. | The camp in the message must belong to the gateway's or operator's site. | `test_lora_messages_fit_relay_once_and_satellite_counts_only` |
| 5 | No browser security headers. | The screens could be framed by another site (clickjacking). | Every response sends `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff`, `no-referrer`, and a permissions policy. | `test_security_headers_on_every_response` |
| 6 | Starlette 0.41.3 and pytest 8.3.4 had known vulnerabilities (pip-audit in CI). | Several Starlette advisories affect request handling on internet-facing servers. | FastAPI 0.165.1 with Starlette 1.10.0, pytest 9.2.0. All tests pass on the new versions. | CI `dependencies` job |

## Closed by the installer (4 Dec 2026, ADR-030)

- **TLS on the field LAN:** Caddy with the station's own certificate authority; plain HTTP only hands out the certificate and redirects.
- **Full content security policy:** set by the server on every screen; the browser tests fail if it blocks anything.
- **Disk encryption:** the installer refuses an unencrypted system disk (test machines can override).
- **Container image scanning:** Trivy in CI, high and critical findings fail the build.
- `/media/auth` and `/metrics` are not reachable through the HTTPS proxy.

## Still open

| Item | Why it matters | When |
|---|---|---|
| Field ↔ cloud uses a node token, not mutual TLS | A leaked token lets someone push data for that site until revoked. Revoke is built. | Before the cloud goes live |
| Station passwords in a root-only file | Anyone with root on the station laptop can read them; the disk is encrypted, so a stolen, powered-off laptop doesn't expose them. | Accepted |
| Independent penetration test | This review is by the team that built it. | Before the first live site |

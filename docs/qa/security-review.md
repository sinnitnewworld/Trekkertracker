# Security review

Code review 2026-12-04; attack test on a local copy 2026-12-09 (below). Both against the code on branch `ccr-0764290e-nwsxvq`. A code review by the build team, not an outside penetration test. Get an independent test before a site goes live.

## Attack test (VAPT) on a local copy, 9 December 2026

Done by the build team on a copy of the station running in the test machine, with demo data. Not an outside test. The Docker images could not be built here (the test machine's containers have no internet), so the app was run directly with the same code; the HTTPS proxy, open ports and the media server are checked on the real station (the Mac) separately.

**What was tried**

| Attack | Result |
|---|---|
| Every route that needs a login (232 routes), called with no login, as a site lead of another site, and as a guide | Pass. 726 calls: none answered to the wrong person and none crashed. Now a permanent test (`test_route_matrix.py`). |
| Broken ids in the address (`/sites/not-a-uuid/...`) | **Failed, fixed** (row 7). |
| Cross-site request forgery: a form or `text/plain` post from another site | Pass. Only JSON is accepted (422 otherwise) and the cookie is `SameSite=Strict`. |
| Session cookie | `HttpOnly`, `SameSite=Strict`, `Secure` on the station. A cookie stops working after logout. |
| Guessing passwords | Pass: locked after 8 wrong tries in 15 minutes. **But** the lock was per username only (row 8). |
| Finding which usernames exist from how long a login takes | About 2 ms difference; now the same work either way (row 9). |
| Path tricks to read files (`../`, `%2e%2e`, `//`) on the screens, map packs, recordings and uploads | Pass. Every file route uses a fixed list or a stored id; uploads are saved under a new id with a fixed content type and `nosniff`. |
| A 20 MB login body | Refused while reading (413). |
| Junk JSON to every token-based route (sync, devices, Tracker App, satellite, booking, PIN login, media check) | One crash, fixed (row 10). Everything else refused cleanly. |
| API explorer (`/docs`, `/openapi.json`) | Open to anyone on the station network: a full map of the API for an attacker (row 11). |
| What goes into the station image | A local `.env` file could have been copied in (row 12). The installers make new random passwords; the committed `try.env` is marked public and for trying only. |
| Secret comparisons | Metrics token, media read token and stream keys now compared in constant time (row 13). |

**Found and fixed**

| # | Problem | Risk | Fix | Test |
|---|---|---|---|---|
| 7 | A malformed site id in the address or `?site_id=` crashed the request (server error). | Noisy errors; a crash path an attacker can trigger at will. | Refused with a plain 404. | `test_route_matrix.py` |
| 8 | Wrong passwords locked the username for everyone. | Anyone on the site network could lock the site lead out for 15 minutes during an emergency. | The lock now counts per username **and** device address, plus a limit per address across all usernames (40 in 15 minutes) against guessing many names. | `test_wrong_logins_and_codes_are_throttled` |
| 9 | Unknown usernames skipped the password hash. | Small timing difference could reveal which usernames exist. | The same hashing work is done either way. | Measured: 108 ms vs 112 ms |
| 10 | The media server's sign-in check crashed on a JSON list or string. | Internal only (not reachable through HTTPS), but a crash path. | Refused with 400. | `test_media_auth_hook_publish_and_read` |
| 11 | The API explorer was on at the station. | Helps an attacker map the system. | `TT_API_DOCS=false` in the station's settings; still on for development. | `test_the_station_can_hide_the_api_explorer` |
| 12 | The image build could copy a local `.env` or demo login file. | Passwords baked into an image. | Excluded in `Dockerfile.dockerignore`. | Review |
| 13 | Tokens compared with `==`. | Theoretical timing leak. | `hmac.compare_digest`. | Existing tests |

**Checked and accepted**

- **No HSTS header.** Phones reach the station by IP address, and browsers ignore HSTS for IP addresses. Plain HTTP only hands out the certificate and redirects.
- **Logout can be triggered by another page.** Low: it only signs the user out.
- **Wristband codes are stored as they are** (not hashed). They are long random codes, and the Tracker App only sends positions for that one group.
- **The app trusts the proxy's address header from any container.** Only the station's own containers can reach the app's port; the HTTPS proxy replaces the header from outside.

## Network check of the real station (the Mac), 9 December 2026

Run on the station after updating it to e40d704, with `deploy/field-station/station-check.sh` (the report is kept on the station). **38 of 38 checks passed.** Re-run after updating to 79e32cb, with the SRT check added: **39 of 39 passed.**

| Area | Result |
|---|---|
| Ports | Open only where needed: 80, 443 (web), 1935, 8554, 8189 (video). Closed from the network: 8000 (app), 5432 (database), 8889, 9997, 9998 (media server web, API, metrics). |
| HTTPS | TLS 1.3, certificate trusted from the station's own authority; plain HTTP only hands out the certificate and redirects (308) to HTTPS. |
| Internal addresses | `/metrics` and `/media/auth` blocked through HTTPS in every spelling tried (case, double slash, trailing slash, encoded characters). A trailing slash got past the proxy's filter to the app, which refused it (405); the filter now also covers everything under those paths. |
| API explorer | Gone after the update (`/docs`, `/redoc`, `/openapi.json`). |
| Headers | Frame blocking, `nosniff`, full content security policy, no referrer. |
| Video | Watching (RTSP) without the station's password and sending (RTMP) without a stream key are both refused. Sending over SRT (UDP 8890, the drones' SRT input) without a key is refused too. |
| Passwords | Database password and media token are 48 random characters, not the public sample ones; the settings file is readable only by its owner (600). |

**Found on the way:** the router had moved the Mac from 192.168.0.112 to .118, so phones and the station's HTTPS name no longer matched. Fixed on the Mac with a manual address (DHCP with manual address, .112). In the product, `trekker-station status` now warns when this happens and `trekker-station address` moves the station to its new address.

## What was checked (code review, 4 December 2026)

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

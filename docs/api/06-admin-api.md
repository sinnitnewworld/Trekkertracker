# 6. Admin API (`/admin/v1`, cloud only)

For our own team (D15): setting up sites, staff, drones, permissions, partners and distribution. All endpoints need the `admin` permission. Every write is audited.

| Group | Method | Path | Purpose |
|---|---|---|---|
| **Sites** | GET/POST | `/sites` | List / create (name, timezone, UTM EPSG, bounding box) |
| | GET/PUT | `/sites/{id}/agencies` | Outside rescue agency contacts (D59) |
| | GET/PATCH | `/sites/{id}` | Read / update |
| | PUT | `/sites/{id}/retention` | `{routine_evidence_days, incident_evidence_days, raw_video_days, position_fix_days}`. Required before go-live (D23, TRD T-PRV-2). |
| | PUT | `/sites/{id}/settings` | e.g. `approved_relay_apps` (D63, check V2), `trail_mode` closed/open (D41), `billing_policy` (D49), `allow_auto_create_trek` (E-BK-4), attention timings (D32), alert threshold defaults |
| | POST | `/sites/{id}/activate` | Refused unless valid drone-ops and area-access permissions exist (D50) |
| | POST | `/sites/{id}/imports` | Upload a permit-portal export or configure a scheduled pull (D48); runs the PII screen; returns accepted/rejected rows |
| **Field stations** | POST | `/sites/{id}/field-stations/enrolment-codes` | One-time enrolment code (TRD T-SEC-3) |
| | GET | `/field-stations` | Fleet view: heartbeat, level, versions, sync lag, disk (DF-23) |
| | POST | `/field-stations/{id}/revoke` | Revoke node certificate |
| **Devices** | POST | `/sites/{id}/device-enrolment-codes` | Codes for Checkpoint / replica / pilot devices |
| | POST | `/devices/{id}/revoke` | Lost device (E-ID-5) |
| **Users and roles** | GET/POST | `/users` | Staff, company and authority users (`kind`) |
| | GET/POST/DELETE | `/users/{id}/roles` | Role assignments with scope and validity (D61, doc 11). Step-up required. |
| | GET/POST | `/authority-accounts` | Site authorities (forest division, temple board) |
| | POST | `/break-glass` · `/break-glass/{id}/approve` | Time-limited support access (T-ROLE-10) |
| | GET/POST | `/export-requests` · `/export-requests/{id}/approve` · `/execute` | Evidence export workflow (T-ROLE-8) |
| | PATCH | `/users/{id}` | Update, disable |
| | POST | `/users/{id}/reset-totp` | |
| | PUT | `/users/{id}/supervisor-pin` | Set PIN for check-in override (D28) |
| **Roster** | GET/PUT | `/sites/{id}/roster` | Team roster for SMS (role, phone) and duty roster for attention paging (D16, D32) |
| **Drones** | GET/POST | `/sites/{id}/drones` | Drone + capability profile + registration ref (UIN) |
| | PATCH | `/drones/{id}` | |
| **Pilots** | GET/POST | `/pilots` | Remote pilot certificate ref + validity |
| **Permissions** | GET/POST | `/sites/{id}/permissions` | Area access, drone ops: issuer, validity, document (D19) |
| **Partners** | GET/POST | `/operator-accounts` | Trekking companies (D17) and their allowed sites |
| | POST | `/operator-accounts/{id}/users` | Company-view users (D45), `company` role |
| | POST | `/operator-accounts/{id}/api-keys` | Issue key (shown once) |
| | DELETE | `/api-keys/{id}` | Revoke (E-BK-5) |
| | GET | `/operator-accounts/{id}/pii-rejections` | Count of PII rejections, for follow-up (E-BK-1) |
| **Packs** | POST | `/app/v1/sites/{id}/map-pack/build` | **As built (D72):** ask the field station to make the site's offline map pack (base map + terrain) for its routes and zones plus 3 km. `GET /app/v1/sites/{id}/map-pack` shows the pack and build status; tiles, fonts and icons are served under the same path (TRD T-UI-6) |
| **Trail catalogue** | GET | `/app/v1/sites/{id}/catalogue` | **As built (D73):** organisers (name, where based, kind, website or public event page) and their trails (facts, published points, sources), the route on this site's map each trail is linked to, and each trail's map pack |
| | PUT | `/app/v1/sites/{id}/catalogue/trails/{trail}/route` | `{route_id}` (a published route's stable id, or null to unlink); `config.publish`; audited. `422 unknown_route` |
| | POST | `/app/v1/sites/{id}/catalogue/trails/{trail}/map-pack/build` | Make the trail's offline map pack on the station (`config.publish`, audited as `map_pack.request`); `422 no_points` when the trail has no known points, `409 already_building` while one is being made |
| | GET | `/app/v1/sites/{id}/catalogue/trails/{trail}/map-pack` | The trail's pack and build status; tiles (`/tiles/{basemap|terrain}/{z}/{x}/{y}`), fonts and icons under the same path (`dashboard.view`). Unknown trail: `404` |
| | GET | `/sites/{id}/packs` | Versions + status |
| **Models** | POST | `/models` | Register a model manifest + upload (signed; licence recorded) |
| | GET | `/models` | Registry, eval reports |
| | PUT | `/sites/{id}/models` | Assign versions to a site; activates between treks |
| | GET | `/licence-allowlist` | Approved licences (Apache-2.0, MIT, BSD; D39) |
| **Releases** | POST | `/releases` | Signed field bundle |
| | PUT | `/sites/{id}/release` | Target release for a site (applied only when no trek is active) |
| **Billing** | GET | `/billing?operator_account_id=&from=&to=` | Billing counts, including override extras and unmatched provisional registrations |
| | GET | `/reconciliation?site_id=` | Provisional registrations, cancellations after check-in, override extras |
| | POST | `/reconciliation/provisional/{id}/match` | `{booking_ref}` manual match (D38) |
| **Privacy** | POST | `/erasure-requests` | Log a deletion request with time, place, description (E-REG-2) |
| | POST | `/erasure-requests/{id}/execute` | Delete or redact the located evidence. Respects incident holds. Audited. |
| **Audit** | GET | `/audit?site_id=&from=&to=&actor=` | Read the audit log, with chain verification status |

## 6.x As built (QA pass, December 2026)

The admin screens (`admin.html`) and the site lead's Setup page use these endpoints. They sit under the App API
(`/app/v1`) on both the cloud and the field station, rather than a separate `/admin/v1`. Every write is audited, and
every write marked ⚠️ asks for a fresh authenticator code (step-up, T-ROLE-4).

| Who | Method | Path | Purpose |
|---|---|---|---|
| Platform admin | GET/POST ⚠️ | `/app/v1/admin/sites` | List / create a site (name, UTM EPSG). Each site lists what still stops it going live (`missing`). |
| | PATCH ⚠️ | `/app/v1/admin/sites/{id}` | Name, permission to fly (`area_permission_ref`, `area_permission_valid_until`), power setup |
| | PUT ⚠️ | `/app/v1/admin/sites/{id}/retention` | Routine, incident, raw video, position fix and minors' evidence days. Incident days must be at least routine days. No defaults (O5). |
| | POST ⚠️ | `/app/v1/admin/sites/{id}/activate` | 409 `not_ready` until retention and a valid permission to fly are set (T-PRV-2, T-SITE-12) |
| | GET/POST ⚠️ | `/app/v1/admin/users` | People. Create returns the login **once**: temporary password, authenticator key, `otpauth` link and a QR picture (`qr_image`, SVG data URI). |
| | POST ⚠️ | `/app/v1/admin/users/{id}/reset` · `/pin` · `/disable` · `/enable` | New password and authenticator key (ends their sessions) · new 6-digit checkpoint PIN (shown once) · disable (ends sessions, removes roles; not yourself) · enable |
| | POST ⚠️ / DELETE ⚠️ | `/app/v1/admin/users/{id}/roles` · `/app/v1/admin/roles/{id}` | Give or remove a role. Scope checked against doc 11; break-glass is never given here. |
| | GET/POST ⚠️ | `/app/v1/admin/companies` · `/{id}/sites` | Trekking companies and the sites they book at |
| | POST ⚠️ / DELETE ⚠️ | `/app/v1/admin/companies/{id}/api-keys` · `/app/v1/admin/api-keys/{id}` | Booking API key (shown once) · revoke |
| Site lead | GET/POST ⚠️ | `/app/v1/sites/{id}/devices` | Checkpoint phones, read-only copies and GPS tracker gateways. The setup token is shown once; for a checkpoint phone also as `setup_link` (`<station>/checkpoint.html#device=<token>`) and `qr_image` (SVG) for the phone's camera (D75). |
| | POST ⚠️ | `/app/v1/sites/{id}/devices/{device}/revoke` | Lost or broken (E-ID-5): its sessions end too |
| | GET/PUT ⚠️/DELETE ⚠️ | `/app/v1/sites/{id}/agencies/{agency}` | Outside agencies (forest, police, fire, medical, rescue, other) with radio channel and phone (D59). Operators can read them. |
| | GET/POST ⚠️ | `/app/v1/sites/{id}/roster` · `/roster/{entry}/end` | Who is on duty (ground team, backup, pilot, control room). Only people with a role at the site. |

Not built yet from the table above: field station enrolment codes and fleet view (done with `tt-admin enrol-device`
for now), authority accounts, drone and pilot registration screens (drones are edited on the Drones page; pilots
with `tt-admin`), model publishing and erasure.

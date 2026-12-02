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
| **Packs** | POST | `/sites/{id}/packs` | Build offline pack (tiles + DEM) for the bounding box (TRD T-UI-6, TQ5) |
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

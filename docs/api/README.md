# Trekker Tracker — API design

| | |
|---|---|
| **Version** | v0.1 draft, 2 December 2026 |
| **Based on** | [PRD v0.3](../PRD.md), [TRD v0.2](../TRD.md), [Architecture](../architecture/README.md), [Data flows](../architecture/09-data-flows.md) |

---

## 1. API landscape

| # | API | Base path | Hosted on | Clients | Auth | Spec |
|---|---|---|---|---|---|---|
| 1 | **Booking (partner) API** | `/api/v1` | Cloud | Booking platforms | Partner API key | [01-booking-api.md](01-booking-api.md), [OpenAPI](booking-api.openapi.yaml) |
| 2 | **App API** | `/app/v1` | Field station (full); cloud (remote view, read-mostly) | Dashboard, Checkpoint App, Tracker App, replica | Staff session / device token / tracker session | [02-app-api.md](02-app-api.md) |
| 3 | **Realtime API** | `/ws/app`, `/ws/pilot` | Field station | Dashboard, replica, pilot web page (Pilot Companion in Phase 2) | Same as App API | [03-realtime-api.md](03-realtime-api.md) |
| 4 | **Device ingest API** | `/api/v1/devices`, MQTT `tt/…` | Field station + cloud | Wearable gateways, vendor clouds | Gateway credentials | [04-device-and-media-api.md](04-device-and-media-api.md) |
| 5 | **Media ingest** | `rtmp://…/live/{key}`, `/app/v1/uploads` | Field station | Pilot phone / controller | Per-patrol stream key, staff session | [04-device-and-media-api.md](04-device-and-media-api.md) |
| 6 | **Sync API** | `/sync/v1` | Cloud | Field station sync agent | mTLS node certificate | [05-sync-api.md](05-sync-api.md) |
| 7 | **Admin API** | `/admin/v1` | Cloud | Our admin console | Staff session with admin permission | [06-admin-api.md](06-admin-api.md) |
| 8 | **Internal events** | (in-process / Postgres) | Both | Server modules | — | [07-events.md](07-events.md) |

```mermaid
flowchart LR
  BP["Booking platforms"] -- "Booking API" --> CL["Cloud"]
  ADM["Admin console"] -- "Admin API" --> CL
  TAm["Tracker App (mobile data)"] -- "App API (tracker)" --> CL
  GWc["Vendor cloud"] -- "Device API" --> CL
  FS["Field station"] -- "Sync API (mTLS)" --> CL
  DB["Dashboard"] -- "App API + WS" --> FS
  CP["Checkpoint App"] -- "App API" --> FS
  TA["Tracker App (LAN)"] -- "App API" --> FS
  RP["Replica device"] -- "App API" --> FS
  PI["Pilot phone"] -- "RTMP + /ws/pilot" --> FS
  GW["Wearable gateway"] -- "MQTT / HTTP" --> FS
```

---

## 2. Common conventions

These apply to every HTTP API unless a spec says otherwise.

### 2.1 Format
- JSON (`application/json`, UTF-8). Field names in `snake_case`.
- Times are RFC 3339 in UTC with milliseconds (`2026-12-02T10:58:03.120Z`). Dates are `YYYY-MM-DD` in the site's timezone where marked `local_date`.
- IDs are UUIDv7 strings. Clients that create records (PWAs, field station) generate the IDs themselves.
- Coordinates are GeoJSON (`[lon, lat]`, WGS84). Geometries are GeoJSON objects.
- Distances in metres, durations in seconds unless the field name says otherwise (`_min`).

### 2.2 Errors — RFC 9457 problem details
```json
{
  "type": "https://docs.trekkertracker.example/errors/validation",
  "title": "Validation failed",
  "status": 422,
  "code": "validation_failed",
  "detail": "2 fields are invalid",
  "errors": [
    { "field": "booking_ref", "code": "pii_detected", "message": "Looks like a phone number" }
  ],
  "trace_id": "01J…"
}
```

| HTTP | `code` examples | Meaning |
|---|---|---|
| 400 | `bad_request` | Malformed JSON or headers |
| 401 | `unauthenticated` | Missing or invalid credentials |
| 403 | `forbidden`, `site_scope` | Authenticated but not allowed, or the wrong site |
| 404 | `not_found` | |
| 409 | `conflict`, `version_conflict`, `close_blocked`, `already_escalated` | State conflict; body says what to do |
| 412 | `precondition_failed` | `If-Match` version mismatch |
| 422 | `validation_failed`, `pii_detected`, `unknown_field`, `unknown_trek` | Content rejected |
| 423 | `trek_start_blocked`, `patrol_start_blocked` | Safety gate (readiness, clock, permissions, no-fly) |
| 426 | `update_required` | Client or node too old (sync N-2) |
| 429 | `rate_limited` | With `Retry-After` |
| 5xx | `internal`, `unavailable` | Retry with backoff |

### 2.3 Idempotency
- **Booking API and every create endpoint used by offline clients** require an `Idempotency-Key` header, or are idempotent by the client-generated `id`.
- A repeated key with the same body returns the original response. A repeated key with a different body returns `409 idempotency_mismatch`.
- Keys are kept for 7 days.

### 2.4 Concurrency
Mutable resources (incidents, configuration drafts, site settings) return an `ETag` holding the row version. Updates must send `If-Match`. A mismatch returns `412`, so two operators can't silently overwrite each other (E-ALT-4).

### 2.5 Pagination
Cursor-based: `?limit=…&cursor=…`. The response has `{ "items": [...], "next_cursor": "…" | null }`. Default limit 50, maximum 500. List endpoints that serve event tables also accept `since` (time) or `after_id` (UUIDv7).

### 2.6 Site scoping
- **As built (R1):** App API paths are **site-explicit everywhere**, on the field station and in the cloud: `/app/v1/sites/{site_id}/…`. The endpoint tables write paths without that prefix for brevity; add `/sites/{site_id}` after `/app/v1`. Exceptions: `/app/v1/session/*` (login) and `/app/v1/tracker/*` (Tracker App, scoped by its session).
- Every request is checked against the caller's site scope (staff `site_ids`, device enrolment, node certificate, partner's allowed sites).

### 2.7 Versioning
- The URL carries the major version (`/v1`). Changes within a version are additive only: new optional fields and new endpoints.
- Clients must ignore unknown response fields. Servers reject unknown request fields only on the Booking API (closed schema, TRD T-REG-1).
- A deprecated version is supported for at least 6 months, announced with `Deprecation` and `Sunset` headers.

### 2.8 Rate limits
| API | Limit (default, per credential) |
|---|---|
| Booking API | 20 req/s burst, 5 req/s sustained |
| Device ingest (HTTP) | 50 req/s per gateway |
| App API | Not limited on the LAN; 20 req/s per user in the cloud |
| Sync API | Concurrency 2 per node |

### 2.9 Permissions
Roles, scopes and the full permission list are in [architecture doc 11](../architecture/11-roles-and-permissions.md) (D61). The endpoint tables use short permission labels; they map to role permissions like this:

| Label in endpoint tables | Permission(s) | Roles that have it |
|---|---|---|
| `ops` | `dashboard.view`, `alert.handle`, `alert.escalate`, `incident.manage`, `stage.shift`, `shift.take`, `turnback.approve` (depending on the endpoint) | Operator, site lead |
| `ops.supervisor` | `checkin.override.approve`, `trekker.resolve`, `config.publish`, `site.settings`, `user.lock_local` | Site lead |
| `pilot` | `patrol.fly`, `noflight.set`, `video.view` (own patrol) | Pilot, site lead |
| `checkin` | `checkin.all` or `checkin.own_company` | Guide (all groups), company guide (own groups), operator, site lead |
| `company` | `company.view`, `company.users` | Company manager, company viewer |
| `authority` | `authority.view`, `evidence.export.request` (`evidence.export.approve` for approvers) | Authority viewer, authority approver |
| `admin` | `platform.admin`, `model.publish`, `release.deploy`, `fleet.view`, `billing.manage`, `audit.view`, `erasure.execute` (depending on the endpoint) | Platform admin, support engineer, finance, compliance officer |
| `replica` | Device scope, read-only snapshot | Enrolled replica devices with a staff login |
| `tracker` · `partner` · `device_gateway` · `node` | Machine scopes | Tracker App sessions, booking partners, wearable gateways, field stations and camp kits |

### 2.10 Observability headers
Each request may send `X-Request-Id`. Every response returns `X-Request-Id` and `trace_id` (in problem bodies), so a partner's or device's request can be found in our logs.

---

## 3. Endpoint index

| API | Group | Endpoints | Spec |
|---|---|---|---|
| Booking | sites, treks, registrations, webhooks, billing | 11 | [01](01-booking-api.md) |
| App: company and authority views | own bookings, groups, notices; site counts, incidents, events, export requests | 10 | [02 §2.17–2.18](02-app-api.md) |
| App: trek operations | turn back, roll calls, stages, control points, agency handovers | 9 | [02 §2.4b, §2.11](02-app-api.md) |
| App | session, config, treks & readiness, check-in, checkpoint, tracker, drones & patrols, uploads, observations & zones, alerts, incidents, attention, shifts, no-fly, reports, replica, health | ~70 | [02](02-app-api.md) |
| Realtime | `/ws/app` message types, `/ws/pilot` | 20 message types | [03](03-realtime-api.md) |
| Devices & media | device HTTP, MQTT topics, RTMP, uploads | 6 | [04](04-device-and-media-api.md) |
| Sync | handshake, push, pull, blobs, heartbeat | 7 | [05](05-sync-api.md) |
| Admin | sites, staff, roster, drones, pilots, permissions, enrolment, partners, keys, packs, models, retention, erasure, fleet | ~40 | [06](06-admin-api.md) |
| Events | domain events | ~40 | [07](07-events.md) |

## 4. Traceability

| Requirement area | APIs |
|---|---|
| F-MAP-* (map setup) | App `/config/*`, Admin `/packs` |
| F-REG-* (registration) | Booking API, App `/checkin/*` |
| F-TRK-* (tracking) | App `/checkpoint/*`, `/tracker/*`, Device ingest |
| F-DRN-* (drones) | App `/drones`, `/patrols/*`, `/uploads`, RTMP, `/ws/pilot` |
| F-AI-* (analysis) | App `/observations`, `/zones`, `/feedback`; events |
| F-ALT-* (alerts) | App `/alerts/*`, `/incidents/*`, `/notifications` |
| F-UI-* (dashboard) | App API + `/ws/app` |
| F-EDGE-* (D28–D38) | App `/checkin` (override, provisional, split), `/treks/{id}/close`, `/attention`, `/shifts`, `/no-fly`, `/readiness`, `/paper-pack`, `/replica` |
| PRD §10 offline | Sync API, idempotency rules (§2.3) |

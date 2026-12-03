# 1. Booking (partner) API

Machine-readable spec: [`booking-api.openapi.yaml`](booking-api.openapi.yaml) (OpenAPI 3.1). This page explains how to use it.

| | |
|---|---|
| **Who** | Booking platforms (D22, O6) |
| **Base** | `https://api.<domain>/api/v1` (India region, D20). Sandbox on staging. |
| **Auth** | `Authorization: Bearer <partner API key>` |
| **Data rule** | No personal data, ever (D12). Closed schema plus a PII screen. |
| **Flows** | DF-03, DF-17, DF-21 |

## 1.1 Endpoints

| Method | Path | Purpose | Notes |
|---|---|---|---|
| GET | `/sites` | Sites this partner may book | |
| GET | `/sites/{site_id}/routes` | Bookable routes | |
| GET | `/sites/{site_id}/treks?date=` | Scheduled treks on a local date | Helps avoid `unknown_trek` (E-BK-4) |
| POST | `/registrations` | Create or update (upsert by `booking_ref`) | `Idempotency-Key` required |
| GET | `/registrations?trek_date=&status=` | List | Cursor pagination |
| GET | `/registrations/{booking_ref}` | Status + counts | |
| POST | `/registrations/{booking_ref}/cancel` | Cancel | After check-in becomes `pending_reconciliation` (E-BK-3) |
| GET | `/webhooks` | List subscriptions | |
| POST | `/webhooks` | Subscribe | Secret shown once |
| DELETE | `/webhooks/{id}` | Unsubscribe | |
| GET | `/billing?from=&to=` | Per-trekker billing lines (D17) | Provisional registrations appear once matched (D38) |
| GET | `/reports/daily?site_id=&date=` | One day at one site for this company: each booking's status and counts, incidents involving its groups | Also sent as the opt-in `report.daily` webhook |

## 1.2 Example

```http
POST /api/v1/registrations
Authorization: Bearer tt_live_…
Idempotency-Key: 7f9c2b1e-booking-88231
Content-Type: application/json

{
  "booking_ref": "BK-88231",
  "site_id": "0192f0c2-1111-7000-8000-000000000001",
  "route_id": "0192f0c2-2222-7000-8000-000000000002",
  "trek_date": "2026-12-14",
  "start_time": "07:30",
  "participant_count": 6,
  "minors_present": false,
  "groups": [{ "label": "A", "size": 6 }]
}
```

```http
HTTP/1.1 201 Created
{
  "registration_id": "0192f0c3-…",
  "booking_ref": "BK-88231",
  "trek_id": "0192f0c3-…",
  "status": "booked",
  "checked_in_count": 0,
  "checked_out_count": 0,
  …
}
```

**Rejected because of personal data:**
```http
HTTP/1.1 422 Unprocessable Content
Content-Type: application/problem+json
{
  "type": "https://docs.trekkertracker.example/errors/validation",
  "title": "Validation failed", "status": 422, "code": "validation_failed",
  "errors": [
    { "field": "groups[0].label", "code": "pii_detected", "message": "Looks like a person's name" },
    { "field": "customer_phone", "code": "unknown_field", "message": "Field not allowed" }
  ]
}
```

## 1.3 Rules
| Rule | Detail |
|---|---|
| Upsert | Same `booking_ref` + partner updates the registration while it's `booked`. After check-in, count changes return `409 already_checked_in`. |
| Minors (D60) | `minors_present` is required. If true, `guardian_consent_confirmed` must be true, otherwise `422 consent_required`. No ages, names or documents. |
| Group sizes | If `groups` is given, sizes must add up to `participant_count` (`sum_mismatch`). |
| PII screen | Checks `booking_ref` and `label` for phone, email, Aadhaar/PAN-like patterns and name-like strings (TRD T-REG-2). |
| Status lifecycle | `booked → checked_in → on_trail → checked_out`, or `cancelled` (only before check-in). |
| Webhooks | `registration.checked_in`, `.on_trail`, `.checked_out`, `.cancelled`, `.reconciliation`, `.incident` (D46: sent after an operator escalates an incident involving the booking's group; carries group code, zone and incident status only). Signed `X-TT-Signature: t=…,v1=…` (HMAC-SHA256 over `t.body`). Retried for 24 h. |
| Freshness | Status reflects what the cloud has received. A site offline all day shows `booked` until it syncs. Webhooks then arrive in order, with `occurred_at` set to the real event time. |

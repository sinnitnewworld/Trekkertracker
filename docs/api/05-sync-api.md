# 5. Sync API (`/sync/v1`)

Used only by field station sync agents to talk to the cloud. Design: [architecture doc 2 §2.6](../architecture/02-data-architecture.md#26-sync-architecture). Flow: DF-16, DF-23.

| | |
|---|---|
| **Auth** | Mutual TLS with the field station's node certificate. The cloud gets `node_id` and `site_id` from the certificate and ignores any site claims in the body. |
| **Encoding** | JSON, gzip-compressed (`Content-Encoding: gzip`) |
| **Schema version** | Header `TT-Schema: <n>`. The cloud accepts n and n-1. Older gets `426 update_required` (E-SYN-5). |

> **As built in R1 step 9.** Differences from the design below, kept small on purpose:
> - Auth is the bearer token issued when the station is enrolled (`DeviceEnrolment` kind `field_station` or `camp_kit`); the site comes from the enrolment, never the body. mTLS can be added in front later without changing the API.
> - The schema version is the envelope's `schema_version` (and `schema_version` in the hello body); n and n−1 are accepted, older gets `426 update_required`.
> - Push response: `{accepted_seq, applied, rejected:[{id, seq, code, detail}]}`. Codes: `checksum`, `site_scope`, `update_required`, `unknown_entity`, `apply_failed`. Rejected records are parked on the receiving side and retried; registration conflicts are applied and parked as `reconciliation` items.
> - Pull: `GET /sync/v1/pull?cursor=<seq>` → `{records, cursor, more}`; the cursor is the cloud's outbox sequence number.
> - Blobs: `HEAD` returns `Upload-Offset` and `Upload-Complete`; `PATCH ?size=` appends at `Upload-Offset` (`409 offset_mismatch` tells you where to resume; `422 checksum` if the finished file doesn't match its hash). Downloading packs and models by blob is not built yet.
> - Payloads are whole rows (Postgres `to_jsonb`); geometry travels as hex EWKB.

## 5.1 Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/sync/v1/hello` | Handshake: node versions, schema, clock (`node_time`) → cloud time, accepted schema range, push/pull cursors, pending policy changes |
| POST | `/sync/v1/push` | Upload an outbox batch |
| GET | `/sync/v1/pull?cursor=&limit=` | Download changes for this site |
| HEAD | `/sync/v1/blobs/{sha256}` | Does the cloud already have this evidence file? |
| PATCH | `/sync/v1/blobs/{sha256}` | Resumable chunk upload (`Upload-Offset`, tus-style) |
| GET | `/sync/v1/blobs/{sha256}` | Download a pack or model blob (supports `Range`) |
| POST | `/sync/v1/heartbeat` | Every 30 s while online: level L0–L4, versions, disk, queue depth, clock offset, metric summaries (DF-23) |

## 5.2 Push

```json
POST /sync/v1/push
{
  "batch_id": "0192…",
  "from_seq": 50122, "to_seq": 50410,
  "records": [
    { "schema_version": 1, "id": "0192…", "site_id": "…", "origin_node": "field:site-ka-01",
      "hlc": "2026-12-02T10:58:03.120Z/0007/field:site-ka-01",
      "entity": "safety.alert", "op": "upsert",
      "payload": { … }, "payload_sha256": "…" }
  ]
}
```

Response:
```json
{ "max_seq_accepted": 50410,
  "rejected": [ { "id": "0192…", "code": "schema_invalid", "detail": "…" } ] }
```

- Records are applied idempotently by `id`. Rejected records are parked on the field station for review and don't block later records (E-SYN-4).
- Batch size ≤ 1 MB before compression. Ordering follows outbox sequence, with the priority classes in [DF-16](../architecture/09-data-flows.md#df-16--sync-priorities) applied by the agent.

## 5.3 Pull

```json
GET /sync/v1/pull?cursor=c_8812&limit=500
{
  "records": [ { "entity": "booking.registration", "op": "upsert", "id": "…", "payload": { … } },
               { "entity": "site_config.version", "op": "version", "id": "…", "payload": { … } },
               { "entity": "tracking.position_fix", "op": "insert", "id": "…", "payload": { … } },
               { "entity": "platform.retention_policy", "op": "upsert", … },
               { "entity": "platform.blob_available", "op": "insert",
                 "payload": { "kind": "model", "sha256": "…", "size": 41234567, "activate": "between_treks" } } ],
  "next_cursor": "c_9311",
  "more": false
}
```

**Entities pulled:** registrations (incl. cancellations and matches for provisional registrations), config versions published in the cloud, users and credential verifiers, duty roster, drones and pilots, permissions, retention policy, position fixes received in the cloud, blob availability (packs, models, signed bundles).

## 5.4 Entities pushed
Everything the single-writer map ([doc 2 §2.6.1](../architecture/02-data-architecture.md#261-who-writes-what-single-writer-map)) marks as written on the field: registration status and provisional registrations, trekkers, groups (incl. splits), credentials, device bindings, scans, position fixes, patrols, video sources, telemetry, observations, zone checks, evidence metadata, alerts and actions, incidents and transitions, notifications, attention pages, shifts, no-fly changes, config versions made on the field, audit events.

## 5.4b Camp kits

- **Before the trek:** a camp kit is enrolled as a node of the site and pulls the full trek dataset from the **base field station** over the base LAN, using the same `/sync/v1` protocol (the base acts as the sync server for camp nodes).
- **During the trek:** camp kits send compact messages over LoRa or satellite (architecture doc 10 §10.5); these are not Sync API calls.
- **After the trek:** back on the base LAN, the camp kit pushes everything to the base with `/sync/v1/push`; records already received as compact messages are deduplicated by ID. The base then syncs to the cloud as usual.
- New entities pushed: turn backs, roll calls, stage shifts, agency handovers, control-point heartbeats. New entities pulled: role assignments, agency contacts, duty roster, weather forecasts.

## 5.5 Errors
| Code | Meaning | Agent behaviour |
|---|---|---|
| `426 update_required` | Field schema too old | Stop pushing, keep working offline, show "update required" |
| `409 cursor_reset` | Cloud cursor invalid (e.g. after restore) | Run `hello`, then a full pull of reference data |
| `413` | Batch too large | Halve the batch size |
| `429` / `503` | Busy | Back off with jitter |

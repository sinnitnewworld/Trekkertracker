# 2. Data architecture

---

## 2.1 Data domains

The data is split into domains. Each domain is owned by one server module (see [01 §1.3](01-technical-architecture.md#13-components-of-the-server-c4-level-3)). Only that module writes to its domain's tables.

```mermaid
flowchart LR
  PLAT["Platform<br/>sites, users, nodes,<br/>operator accounts, API keys"]
  CFG["Site configuration<br/>routes, zones, checkpoints,<br/>restricted areas, rule params,<br/>offline packs"]
  BK["Booking<br/>registrations"]
  ID["Identity<br/>trekkers, groups,<br/>credentials, device bindings"]
  TRK["Tracking<br/>scans, position fixes"]
  AIR["Aerial ops<br/>drones, pilots, permissions,<br/>patrols"]
  PER["Perception<br/>video sources, telemetry,<br/>observations, zone checks,<br/>evidence"]
  SAF["Safety<br/>alerts, actions, incidents,<br/>transitions, projections"]
  NTF["Notification"]
  BIL["Billing"]
  AUD["Audit"]
  PLAT --> CFG --> SAF
  BK --> ID --> TRK --> SAF
  AIR --> PER --> SAF
  SAF --> NTF
  ID --> BIL
  SAF --> AUD
```

---

## 2.2 Logical model

```mermaid
erDiagram
  OPERATOR_ACCOUNT ||--o{ API_KEY : has
  OPERATOR_ACCOUNT ||--o{ REGISTRATION : books
  SITE ||--o{ ROUTE : has
  SITE ||--o{ RESTRICTED_AREA : has
  SITE ||--o{ DRONE : uses
  SITE ||--o{ PERMISSION : holds
  ROUTE ||--o{ ROUTE_SEGMENT : "split into"
  SITE ||--o{ ZONE : "divided into"
  ROUTE ||--o{ ROUTE_ZONE : "passes through"
  ZONE ||--o{ ROUTE_ZONE : "shared by"
  ROUTE ||--o{ ROUTE_POINT : "entries, exits, turnaround"
  ROUTE ||--o{ CHECKPOINT : has
  ROUTE ||--o{ TREK : "run as"
  TREK ||--o{ REGISTRATION : includes
  REGISTRATION ||--o{ TREK_GROUP : "travels as"
  TREK_GROUP ||--o{ TREKKER : "contains (trekkers and staff)"
  OPERATOR_ACCOUNT ||--o{ COMPANY_USER : "sees own bookings via"
  TREKKER ||--o{ CREDENTIAL : "identified by"
  TREKKER ||--o{ DEVICE : "bound to"
  TREKKER ||--o{ SCAN_EVENT : scanned
  TREKKER ||--o{ POSITION_FIX : reports
  TREK_GROUP ||--o{ POSITION_FIX : reports
  DRONE ||--o{ PATROL : flies
  PATROL ||--o{ VIDEO_SOURCE : produces
  VIDEO_SOURCE ||--o{ TELEMETRY_SAMPLE : carries
  VIDEO_SOURCE ||--o{ OBSERVATION : yields
  ZONE ||--o{ ZONE_CHECK : "checked by"
  OBSERVATION }o--|| EVIDENCE : "shown in"
  ALERT ||--o{ ALERT_ACTION : "acted on"
  ALERT ||--o| INCIDENT : "escalated to"
  INCIDENT ||--o{ INCIDENT_TRANSITION : moves
  INCIDENT ||--o{ NOTIFICATION : sends
  REGISTRATION ||--o| BILLING_COUNT : "billed as"
```

The full column list is in [TRD §4](../TRD.md#4-data-model). This document adds the rules around that model.

---

## 2.3 Data classification

Every table and file belongs to exactly one class. The class sets where the data may go, who may see it, and how long it's kept.

| Class | What | Examples | Personal data? | Leaves the site? | Retention |
|---|---|---|---|---|---|
| **C0 Public-ish config** | Geography and rules | routes, zones, checkpoints, restricted areas; the trail list (organisers' public business details and trail facts, D73) and a trek's plan (organiser, trail, group size) | No | Yes | Kept; versioned (the trail list changes with releases) |
| **C1 Operational, pseudonymous** | Facts about anonymous trekkers and groups | registration (booking_ref), trekker short code, scans, position fixes, billing counts | **Pseudonymous**: booking_ref can be linked to a person *by the booking platform* | Yes (sync) | Position fixes: `position_fix_days` (D23). Others: operational record |
| **C2 Sensitive imagery** | Pixels that may show people | raw video segments, evidence frames and clips | **Treated as personal data** (TRD T-PRV-5) | Evidence: yes (sync). Raw video: **no** by default | `raw_video_days`, `routine_evidence_days`, `incident_evidence_days` (D23) |
| **C3 Derived detections** | Numbers derived from imagery | observations (class, bbox, geo), zone checks | Low (no identity, no pixels) | Yes | Follows C1 |
| **C4 Safety record** | Decisions | alerts, actions, incidents, transitions, notifications | Low; free-text notes may contain anything, so treat as C1 | Yes | Operational record (≥ incident evidence period) |
| **C5 Staff & partners** | Our staff and team rosters | user display names, roster phone numbers, partner company names | **Yes (staff, not trekkers)** | Yes | While employed / contracted |
| **C6 Secrets** | Keys and credentials | API key hashes, node certificates, TOTP secrets | — | Only as needed | Rotated |

**Rule:** No trekker personal data exists in any class. This is enforced at intake (TRD T-REG-1/2) and by the schema test (T-PRV-1).

**Why raw video stays on site by default:** it's the largest and most sensitive data, and the safety record only needs evidence clips. This is an architecture choice made to support D23 and the DPDP posture. A customer could still be offered raw video upload later as a configuration option.

---

## 2.4 Storage architecture

```mermaid
flowchart TB
  subgraph F["Field station"]
    FPG[("Postgres<br/>C0, C1, C3, C4, C5<br/>day-partitioned event tables")]
    FEV[("Evidence store<br/>/data/evidence/sha256/ab/cd/…<br/>C2")]
    FSEG[("Video segment ring buffer<br/>/data/segments/{source}/…<br/>C2, quota-bounded")]
    FPK[("Packs<br/>PMTiles, DEM, model files")]
  end
  subgraph C["Cloud hub"]
    CPG[("Postgres HA<br/>all sites, month-partitioned")]
    COB[("Object storage<br/>evidence/ (C2)<br/>packs/ models/ backups/")]
  end
  FPG -- "outbox push" --> CPG
  CPG -- "pull: config, registrations,<br/>cloud GPS, retention" --> FPG
  FEV -- "resumable upload" --> COB
  COB -- "pack + model download" --> FPK
```

### 2.4.1 Postgres layout
- **Schemas by domain** (`site_config`, `booking`, `identity`, `tracking`, `aerial`, `perception`, `safety`, `notification`, `billing`, `platform`, `sync`). This makes module ownership visible and checkable.
- **Partitioning.** Append-only, high-volume tables (`position_fix`, `telemetry_sample`, `observation`, `scan_event`, `audit_event`) are range-partitioned by **day** on the field station and by **month** in the cloud. Retention then becomes `DROP PARTITION`, which is cheap.
- **Indexes.** Every table has `(site_id, …)` as its leading index column. Geometry columns get GiST indexes. Time columns get BRIN indexes on large partitions.
- **Projections** (derived, rebuildable): `safety.group_presence`, `safety.zone_status`, `safety.trekker_state`, `billing.running_count`. Each records the event cursor it was built to, so it can be dropped and rebuilt from events (P6).

### 2.4.2 Evidence store
- Files are **content-addressed** (`sha256`), so a file is never duplicated and can be verified after upload.
- A database row (`perception.evidence`) is the only reference to a file. A file without a row is garbage, and the retention job deletes it.
- Uploads to the cloud use the same hash as the object key, so retrying an upload is always safe.

### 2.4.3 Video segment ring buffer
- MediaMTX records in fixed-length segments (e.g. 60 s). The ring buffer has a **disk quota** (a share of free disk set at install) and is pruned by age (`raw_video_days`) and by quota, whichever comes first.
- Before a segment is pruned, any evidence clip that overlaps it must already be extracted. The evidence job runs on alert creation, long before pruning.

---

## 2.5 Volume and sizing estimates (per site, per trek day)

These are planning assumptions to size disks and plan partitions. Check them in the pilot.

| Data | Assumption | Per day (10 h) |
|---|---|---|
| Raw video | 1 stream, 1080p at ~6 Mbps, flying ~60 % of the time | ~16 GB |
| Thermal video (P1) | +1 stream at ~3 Mbps | ~8 GB |
| Observations | Persisted **per track at ≤ 1 Hz**, plus every observation tied to an alert. Not every frame. | ~50–200 k rows |
| Telemetry | 5 Hz while flying | ~110 k rows |
| Position fixes | 100 trekkers + wearables, 1 fix per 30 s | ~120 k rows |
| Scans | 100 trekkers × ~6 scans | ~600 rows |
| Evidence | ~50 alerts × (1 clip ~5 MB + 3 frames) | ~300 MB |

**Field disk:** with a 3-day raw video retention as an example (the real value depends on D23/O5), a site needs about 50–75 GB for video plus 20 GB for everything else. That points to **≥ 512 GB SSD** as the minimum field station spec, an input to O3.

**Why observations aren't stored per frame:** at 5 fps with tens of people in view, storing every frame would mean millions of rows a day with no extra safety value. The tracker already gives continuity. The live overlay uses the non-durable path, and the durable record keeps one sample per track per second, plus everything around alerts.

---

## 2.6 Sync architecture

### 2.6.1 Who writes what (single-writer map)

Conflicts are avoided mainly by giving each entity **one place where it is written**.

| Entity | Written at | Read at | Direction |
|---|---|---|---|
| operator_account, api_key | Cloud | Cloud | — |
| site, user, drone, pilot, permission | Cloud (admin) | Field | ↓ |
| route/zone/checkpoint/restricted area/rule params | **Either** (map editor in the dashboard) as **new versions** | Both | ↕ versioned |
| registration (create/cancel) | Cloud (booking API) | Field | ↓ |
| registration status (check-in progress) | Field | Cloud | ↑ |
| trekker, group, credential, device binding | Field (Checkpoint App via field) | Cloud | ↑ |
| scan_event | Checkpoint App → field | Cloud | ↑ |
| position_fix | Field (LAN/MQTT) **and** cloud (Tracker App over mobile data) | Both | ↕ append-only, deduplicated by id |
| patrol, video_source, telemetry, observation, zone_check, evidence | Field | Cloud | ↑ |
| alert, alert_action, incident, transition, notification | Field (cloud remote view is read-only in Phase 1) | Cloud | ↑ |
| billing_count | Cloud (from synced scans) | Cloud | — |
| retention policy | Cloud | Field | ↓ |
| model manifests, offline packs | Cloud | Field | ↓ |
| role assignments, users, agency contacts, duty roster | Cloud (admin); duty roster also on field | Field, camp kits | ↓ (roster ↕) |
| weather forecasts | Cloud | Field, camp kits | ↓ |
| turn backs, roll calls, stage shifts, agency handovers | The control point where they happen (base or camp kit) | Base, cloud | ↑ (camp → base → cloud) |

### 2.6.2 Envelope

Every synced record travels in a standard envelope:

```json
{
  "schema_version": 1,
  "id": "0192f0c2-…",            // UUIDv7 of the record
  "site_id": "…",
  "origin_node": "field:site-ka-01",
  "hlc": "2026-12-02T10:58:03.120Z/0007/field:site-ka-01",
  "entity": "safety.alert",
  "op": "insert | upsert | version",
  "payload": { … },
  "payload_sha256": "…"
}
```

### 2.6.3 Protocol

```mermaid
sequenceDiagram
  participant F as Field sync agent
  participant C as Cloud sync API
  loop while link up
    F->>C: POST /sync/v1/push [batch ≤ 1 MB, ordered by outbox seq]
    C->>C: verify node cert, site scope, sha256
    C->>C: apply idempotently by id (insert … on conflict do nothing / version rules)
    C-->>F: ack {max_seq_accepted, rejected:[{id, reason}]}
    F->>F: advance push cursor, park rejected rows for review
    F->>C: GET /sync/v1/pull?cursor=…
    C-->>F: changes since cursor (config versions, registrations, cloud GPS, policy)
    F->>F: apply, advance pull cursor
  end
  par lower priority
    F->>C: PUT /evidence/{sha256} (resumable chunks)
  end
```

### 2.6.4 Conflict rules (from TRD T-SYNC-4)
| Kind | Rule |
|---|---|
| Append-only facts | No conflicts possible. Duplicates removed by `id`. |
| Versioned config | Each edit creates a new version. **Newest by HLC becomes current**, and the losing version is kept and flagged on the dashboard ("configuration changed elsewhere"). Running treks stay pinned to the version they started on. |
| Registration status | Only moves forward: `booked → checked_in → on_trail → checked_out`. A cancellation from the cloud after a field check-in does **not** undo the check-in. It raises a reconciliation item (see doc 3, E-BK-3). |
| Incident state | Transitions are events, and state is recomputed in HLC order. If two transitions compete for the same step, the incident is flagged `needs_review`. |

### 2.6.5 Schema evolution
- The envelope's `schema_version` is per entity. The cloud accepts **current and previous** versions (N-1), so field stations can be updated later than the cloud (doc 7).
- Migrations are **expand → migrate → contract**: add the new column, have both versions write it, and remove the old one only once no field station is on N-1.
- If a field station is on N-2 or older, sync is refused with a clear "update required" status. It keeps operating offline in the meantime.

---

## 2.7 Data lifecycle

```mermaid
stateDiagram-v2
  [*] --> Captured: video frame / scan / fix / booking
  Captured --> Persisted: written in a transaction with an outbox row
  Persisted --> Synced: acknowledged by cloud
  Persisted --> Pruned_field: field retention reached\n(only if synced, or if C2 raw video)
  Synced --> Pruned_field
  Synced --> Pruned_cloud: cloud retention reached
  Persisted --> Held: linked to open incident
  Held --> Persisted: incident closed\n(incident retention starts)
  Pruned_field --> [*]
  Pruned_cloud --> [*]
```

**Field pruning rule:** C1, C3 and C4 data is only deleted on the field station **after the cloud has acknowledged it**, so offline periods never lose records. The only exception is raw video (C2), which never leaves the site by default and is pruned by age or quota.

Retention parameters (`site.retention_policy`, TRD T-PRV-2) are set per customer. The architecture has no defaults until O5 is decided.

---

## 2.8 Identity data flow (privacy by construction)

```mermaid
flowchart LR
  BP["Booking platform<br/>knows the person"] -- "booking_ref (opaque)<br/>+ counts only" --> REG["registration"]
  REG --> GRP["trek_group (G-12)"]
  GRP --> TK["trekker (T-1847)<br/>no other fields"]
  TK --> CR["credential<br/>random 128-bit token"]
  TK --> DV["device binding<br/>(time-bounded)"]
  CR --> SC["scan_event"]
  DV --> PF["position_fix"]
  OBS["observation<br/>(track_id, never linked<br/>to trekker)"] -. "matched to expected presence<br/>at group/zone level only" .-> GRP
```

- The only way to get from data to a person is through the **booking platform's** own records, using `booking_ref`. That link sits outside our system.
- `track_id` from vision is local to one video source and is **never** stored against a trekker.
- At check-out, credentials are revoked and device bindings closed (TRD T-ID-5), so a reused wristband or wearable can't be linked across days.

---

## 2.9 Data quality

| Risk | Control |
|---|---|
| Field laptop clock drift | HLC plus a recorded offset from GPS time and cloud time (TRD T-SYNC-5). Any offset over 2 s shows on the health page. |
| Bad GPS fixes | Drop fixes with `accuracy_m` above a threshold (configurable). Speed filter: ignore jumps faster than plausible walking or running. |
| Duplicate scans | Merged within 60 s (TRD T-ID-3). |
| Wrong zone tagging (Tier 1) | Zone tag is shown on the patrol instruction; the operator confirms. `coverage_fraction` is recorded for honesty. |
| Telemetry missing fields | `geo_quality` lowered and error radius widened (TRD T-GEO-2). Alerts respect the error radius. |
| Config edited mid-trek | Trek pinned to its config version. |

---

## 2.10 Analytics and reporting

- **Phase 1:** reports are built from cloud Postgres (per trek and per day: counts, alerts, incidents, zone coverage, billing). On the field station, reports come from the local database.
- **Phase 2:** a read replica or analytics store for cross-site, seasonal analysis (PRD Phase 2). Only C0, C1, C3 and C4 data feeds it; C2 imagery never does.

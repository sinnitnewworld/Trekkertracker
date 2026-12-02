# 9. Data flows

This document traces every path data takes through Trekker Tracker: where it starts, which API carries it, where it is stored, and what happens when the network is down.

- APIs are specified in [`docs/api/`](../api/README.md).
- Entities are defined in [TRD §4](../TRD.md#4-data-model).
- Data classes (C0–C6) are defined in [doc 2 §2.3](02-data-architecture.md#23-data-classification).
- Edge cases (`E-*`) are in [doc 3](03-edge-case-architecture.md).

---

## 9.1 Level-0 view

```mermaid
flowchart LR
  BP(["Booking platforms"])
  DR(["Drone + pilot"])
  GU(["Guides"])
  TK(["Trekkers / leaders"])
  WE(["Wearables"])
  OP(["Operators (staff)"])
  GT(["Ground team"])
  ADM(["Our admins"])
  TT[["Trekker Tracker"]]
  BP -- "registrations (no PII)" --> TT
  TT -- "status webhooks, billing counts" --> BP
  DR -- "video, telemetry" --> TT
  TT -- "patrol instructions, missions" --> DR
  GU -- "check-in, scans, splits" --> TT
  TK -- "GPS fixes" --> TT
  WE -- "positions, battery" --> TT
  TT -- "map, video, alerts, status" --> OP
  OP -- "decisions: ack, dismiss, escalate, incident updates" --> TT
  TT -- "radio script, briefing, SMS" --> GT
  ADM -- "sites, staff, drones, permissions, keys, packs, models" --> TT
```

## 9.2 Level-1 view (inside the system)

```mermaid
flowchart TB
  subgraph CLOUD["Cloud hub"]
    BAPI["Booking API<br/>/api/v1"]
    ADMIN["Admin API<br/>/admin/v1"]
    CSYNC["Sync API<br/>/sync/v1"]
    CDEV["Device + Tracker ingest<br/>(when phones have signal)"]
    CDB[("Cloud DB")]
    COBJ[("Object storage")]
    BILL["Billing + reports"]
    BAPI --> CDB
    ADMIN --> CDB
    CDEV --> CDB
    CSYNC <--> CDB
    CSYNC <--> COBJ
    CDB --> BILL
  end
  subgraph FIELD["Field station"]
    FAPP["App API<br/>/app/v1 + WebSocket"]
    FDEV["Device ingest<br/>HTTP + MQTT"]
    MEDIA["Media server"]
    VIS["Vision"]
    RULES["Rules"]
    ATT["Attention"]
    NOTI["Notification"]
    FSYNC["Sync agent"]
    FDB[("Field DB")]
    EVD[("Evidence + segments")]
    FAPP <--> FDB
    FDEV --> FDB
    MEDIA --> VIS
    MEDIA --> EVD
    VIS --> FDB
    VIS --> EVD
    FDB --> RULES --> FDB
    FDB --> ATT
    FDB --> NOTI
    FSYNC <--> FDB
    FSYNC --> EVD
  end
  FSYNC <-. "mTLS, when link exists" .-> CSYNC
  EVD -. "evidence upload" .-> COBJ
```

---

## 9.3 Flow catalogue

| ID | Flow | Trigger | Source → sink | APIs | Data written (class) | Works offline? |
|---|---|---|---|---|---|---|
| DF-01 | Site configuration | Admin or operator edits the map | Dashboard → field or cloud DB → sync → other side | `/app/v1/config/*`, `/sync/v1` | route, zone, checkpoint, restricted/allowed areas, rule params (C0), versioned | ✅ on whichever side is edited |
| DF-02 | Offline pack & model distribution | New pack/model published | Cloud object store → field | `/admin/v1/packs`, `/admin/v1/models`, `/sync/v1/pull`, `/sync/v1/blobs` | offline_pack, model files | Needs link before the trek |
| DF-03 | Booking intake | Partner books a trek | Partner → booking API → cloud DB → field | `/api/v1/registrations` | registration (C1) | Cloud side always on; field receives on next pull |
| DF-04 | Pre-trek readiness | Operator opens readiness / trek start | Field DB → dashboard; paper pack PDF | `/app/v1/treks/{id}/readiness`, `/paper-pack` | readiness result, paper pack | ✅ |
| DF-05 | Check-in & binding | Group arrives at an entry point | Checkpoint App → field | `/app/v1/checkin/*` | trekker, trek_group, credential, device binding, scan `base_in` (C1) | ✅ (App queues, field local) |
| DF-06 | Checkpoint scans | Guide scans on trail | Checkpoint App (offline) → field (later) | `/app/v1/checkpoint/batch` | scan_event (C1) | ✅ queued on phone |
| DF-07 | Tracker App GPS | Phone records a fix | Tracker App → field (LAN) or cloud (mobile data) → sync | `/app/v1/tracker/fixes` | position_fix (C1) | ✅ buffered on phone |
| DF-08 | Wearable data | Device or gateway reports | Gateway → MQTT/HTTP → field (or cloud) | MQTT `tt/{site}/dev/…`, `/api/v1/devices/{adapter}/readings` | position_fix, device last-seen (C1) | ✅ |
| DF-09 | Patrol planning | Planner tick / alert opened / pilot done | Field rules → planner → pilot | `/app/v1/patrols/*`, WS `planner.instruction`, `/ws/pilot` | patrol, instructions | ✅ |
| DF-10 | Live video → observations | Pilot starts streaming | Drone → phone → RTMP → vision → DB + overlay | RTMP, `/ws/app` overlay, `/ws/pilot` telemetry | telemetry_sample, observation, zone_check (C3), segments, evidence (C2) | ✅ |
| DF-11 | Upload analysis | Pilot uploads clip after landing | Upload → jobs → vision → DB | `/app/v1/uploads` (tus/resumable) | video_source, telemetry, observation, evidence | ✅ |
| DF-12 | Rules → alerts | New events (NOTIFY) or timer | DB → rules → DB → WS | internal; WS `alert.upsert`, `zone.status` | alert, projections (C4) | ✅ |
| DF-13 | Alert handling → incident → notification | Operator action | Dashboard → API → safety → notification | `/app/v1/alerts/{id}/*`, `/incidents/*` | alert_action, incident, transition, notification (C4) | ✅ radio/briefing; SMS queued |
| DF-14 | Attention paging | Alert unacknowledged past threshold | Rules timer → attention → staff phone | WS `attention.*`, push, SMS | attention_page (C4) | ✅ LAN push; SMS when signal |
| DF-15 | Shift handover | Operator takes over | Dashboard → API | `/app/v1/shifts/*` | shift, handover ack (audit) | ✅ |
| DF-16 | Field ↔ cloud sync | Link available | Outbox → cloud; cloud changes → field; evidence | `/sync/v1/*` | all synced entities | Waits for link |
| DF-17 | Check-out, trek close, billing | Group returns / day ends | Checkpoint App → field → sync → cloud billing → partner | `/app/v1/checkin/checkout`, `/treks/{id}/close`, `/api/v1/billing` | scan `base_out`, billing_count | ✅ close on field; billing in cloud |
| DF-18 | Retention & deletion | Daily job / deletion request | Policy → jobs → DB/objects | `/admin/v1/sites/{id}/retention`, `/admin/v1/erasure-requests` | deletions (audit counts only) | ✅ both sides independently |
| DF-19 | Reports & remote view | User opens report / remote dashboard | DB → API → browser | `/app/v1/reports/*` (field or cloud) | — | Field: ✅; cloud: stale with banner |
| DF-20 | Read-only replica | Replica device on LAN | Field → snapshot → staff phone | `/app/v1/replica/snapshot` | cached snapshot on device | Keeps last snapshot |
| DF-21 | Partner webhooks | Registration status changes | Cloud → partner | Partner's URL, signed | webhook_delivery | Cloud side |
| DF-22 | Audit | Every user action and decision | All modules → audit chain → sync | internal | audit_event (hash chain) | ✅ |
| DF-23 | Health & fleet telemetry | Every 30 s / on change | Field → sync → cloud fleet view | `/sync/v1/heartbeat` | heartbeat, metric summaries | Waits for link |
| DF-24 | Company view | Company user opens its view; incident escalated | Cloud DB (or field on LAN) → company view; webhook | `/app/v1/company/*`, webhook `registration.incident` | — (reads only its own account's data) | Cloud: stale with "as of"; field LAN: live |
| DF-25 | Registration import and on-site registration | File upload or scheduled pull; guide registers walk-ins | Permit portal → importer → registrations; Checkpoint App → field | `/admin/v1/sites/{id}/imports`, `/app/v1/checkin/batch` | registration (C1), `source` = import / onsite | Imports need a link; on-site registration works offline |
| DF-26 | Camp link | Roll call, alert, incident or heartbeat at a camp | Camp kit → LoRa / satellite → base (and cloud) | `CampLink` compact messages | Summaries only; full records on return | Designed for no internet |
| DF-27 | Turn back and roll calls | Guide records a turn back or roll call | Checkpoint App → control point → base → cloud; company view | `/app/v1/groups/{id}/turn-back`, `/camps/{id}/roll-call` | turn_back, scan_event (C1) | ✅ |
| DF-28 | Weather forecast | Hourly when the cloud is online | Provider → cloud → field and camp kits | `WeatherProvider`, `/sync/v1/pull` | forecast cache | Uses the last forecast offline |
| DF-29 | Agency handover | Operator brings in an outside agency | Field → radio / phone / SMS; record → sync | `/app/v1/incidents/{id}/handovers` | incident_handover (C4) | ✅ (SMS queued) |

---

## 9.4 Key flows in detail

### DF-03 + DF-16 — Booking reaches the field station

```mermaid
sequenceDiagram
  autonumber
  participant P as Booking partner
  participant B as Cloud /api/v1
  participant DB as Cloud DB
  participant S as Cloud /sync/v1
  participant F as Field sync agent
  participant FD as Field DB
  P->>B: POST /registrations (API key, Idempotency-Key)
  B->>B: closed schema + PII screen
  alt invalid / PII
    B-->>P: 422 problem+json (field errors)
  else valid
    B->>DB: upsert registration (+ outbox for site)
    B-->>P: 201 {registration_id, status: booked}
  end
  F->>S: GET /sync/v1/pull?cursor=c
  S-->>F: changes [registration…], next_cursor
  F->>FD: apply, advance cursor
  Note over FD: Readiness shows "registrations: 18/18 present"
```

**Offline:** the partner side never depends on the field station. If the field station is offline when the group arrives, it uses a provisional registration (DF-05b).

### DF-05 — Check-in (normal, override, provisional)

```mermaid
sequenceDiagram
  autonumber
  participant G as Checkpoint App
  participant F as Field /app/v1
  participant FD as Field DB
  G->>F: GET /checkin/registrations?trek_id (cached to device)
  alt booking found
    G->>G: select registration, count people
    opt more than booked (D28)
      G->>G: supervisor enters PIN (verified offline)
    end
  else booking not on station (D38)
    G->>G: create provisional registration (head count only)
  end
  G->>G: create trekkers (UUIDv7), bind QR/NFC + wearable
  G->>F: POST /checkin/batch {registration|onsite|provisional, groups, trekkers + staff, credentials, bindings, check_in scans}
  F->>FD: insert (idempotent by id) + outbox
  F-->>G: 200 {accepted, rejected[]}
  Note over G,F: If the LAN is down, the batch stays in IndexedDB and is retried
```

### DF-10 + DF-12 — Video to alert
See [doc 1 §1.4.1](01-technical-architecture.md#141-live-detection--alert-the-critical-path). Data written per step:

| Step | Writes | Rate |
|---|---|---|
| Media server records | segment files (C2) | continuous |
| Telemetry arrives | `telemetry_sample` | Per `.SRT` line on Avata 360 uploads; none live from the test drones (instruction-anchored pose instead); 5 Hz from the SDK app in Phase 2 |
| Vision | `observation` (C3) | ≤ 1 Hz per track + all around alerts |
| Vision | overlay messages (not stored) | every analysed frame |
| Rules | `zone_check`, projections | per scan / change |
| Rules | `alert` upsert (+ evidence job) | per candidate, deduplicated |
| Jobs | `evidence` clip/frames (C2) | per new alert |

### DF-13 — From alert to ground team

```mermaid
flowchart LR
  A["alert (open)"] -->|"ack"| B["alert (acknowledged)"]
  A -->|"dismiss + reason"| X["alert (dismissed)"]
  B -->|"dismiss + reason"| X
  A -->|"reinspect"| R["planner boost<br/>(no outward effect)"]
  B -->|"reinspect"| R
  A -->|"escalate (user)"| I["incident (open)"]
  B -->|"escalate (user)"| I
  I --> RS["radio_script built"]
  I --> OB["onsite_briefing built"]
  I --> SMS["sms queued (roster)"]
  RS -->|"operator: read out"| TN["incident: team_notified"]
  OB -->|"operator: shown"| TN
  SMS -->|"sent when signal"| TN
```

### DF-14 — Attention paging (staff only)

```mermaid
sequenceDiagram
  participant R as Rules timer
  participant AT as attention module
  participant UI as Dashboard
  participant BK as Backup staff phone
  R->>AT: alert high-severity, unacknowledged T+0
  AT->>UI: WS attention.level=1 (sound)
  R->>AT: T+1 min still unacknowledged
  AT->>UI: WS attention.level=2 (loud + full-screen)
  R->>AT: T+3 min still unacknowledged
  AT->>BK: push over LAN (or SMS if signal): "Unacknowledged alert, Site, Zone 4"
  UI->>AT: operator acknowledges → attention cleared, page marked resolved
```

The `attention` module can only address users on the site's duty roster ([ADR-015](08-decisions.md)).

### DF-16 — Sync priorities

When the link comes back after a long offline period, data goes in this order:

| Priority | Data | Reason |
|---|---|---|
| 1 | Heartbeat, clock offset | Cloud fleet view knows the site is alive |
| 2 | Pull: registrations, permission/user changes, retention policy | Needed for today's operations |
| 3 | Push: incidents, transitions, alerts, alert actions, notifications | Safety record |
| 4 | Push: scans, check-in data, position fixes, zone checks | Operational record, billing |
| 5 | Push: observations, telemetry | Bulk |
| 6 | Push: evidence files (resumable) | Largest |
| 7 | Pull: packs, models (only between treks) | Big downloads |

SMS sending (notifier) has its own connection and is never queued behind sync.

### DF-17 — End of day to invoice

```mermaid
sequenceDiagram
  autonumber
  participant G as Checkpoint App
  participant F as Field
  participant C as Cloud
  participant P as Partner
  G->>F: check_out scans at an exit (credentials revoked, devices unbound)
  F->>F: operator: POST /treks/{id}/close
  alt unresolved trekkers or open incidents (D31)
    F-->>F: 409 close_blocked {unresolved[], open_incidents[]}
  else all resolved
    F->>F: trek closed, billing_count drafted
  end
  F->>C: sync push (scans, trek closed)
  C->>C: finalise billing_count (provisional regs billed only once matched, D38)
  C-->>P: webhook registration.checked_out (signed)
  P->>C: GET /api/v1/billing?from&to
```

### DF-18 — Retention

```mermaid
flowchart LR
  POL["site.retention_policy<br/>(cloud, per customer, D23)"] -->|"sync pull"| FPOL["field copy"]
  FPOL --> FJ["field retention job (daily)"]
  POL --> CJ["cloud retention job (daily)"]
  FJ -->|"only if synced (except raw video)"| FDEL["drop partitions,<br/>delete evidence files"]
  CJ --> CDEL["drop partitions,<br/>object lifecycle"]
  FDEL --> AUD["audit: counts only"]
  CDEL --> AUD
  HOLD["open incident"] -. "holds evidence" .-> FJ
  HOLD -. "holds evidence" .-> CJ
```

---

## 9.5 Data movement rules (summary)

| Data class | Field → cloud | Cloud → field | To partners | To ground team |
|---|---|---|---|---|
| C0 config | ✅ versions | ✅ versions | Route list only | Map in briefing |
| C1 operational | ✅ | Registrations, cloud GPS | Aggregate counts and status only | Location of the incident subject |
| C2 imagery | Evidence only | — | ❌ | Evidence frame in briefing (on-site screen); not in SMS |
| C3 detections | ✅ | — | ❌ | — |
| C4 safety record | ✅ | — (read-only in cloud) | ❌ | Incident details |
| C5 staff | — | ✅ (users, roster) | ❌ | — |
| C6 secrets | — | Scoped tokens only | ❌ | — |

**SMS content** is limited to: incident id, site, coordinates, nearest landmark, a short description from a registered template. No images and no booking references.

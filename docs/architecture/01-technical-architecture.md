# 1. Technical architecture

This document uses the C4 model (context → containers → components) and then shows the most important runtime flows and the deployment.

---

## 1.1 System context (C4 level 1)

```mermaid
flowchart TB
  subgraph People
    OP["Control-room operator<br/>(our staff)"]
    PI["Drone pilot<br/>(our staff)"]
    GU["Guide at base / checkpoint"]
    TR["Trekker / group leader"]
    GT["Ground / rescue team"]
    VW["Viewers: trekking company,<br/>forest dept (same dashboard)"]
  end
  TT(["TREKKER TRACKER"])
  subgraph External["External systems"]
    BP["Booking platforms"]
    DR["Drones<br/>(any, tiers 1–5)"]
    WE["Wearables / trackers<br/>(device TBD, O2)"]
    SMS["SMS / push provider<br/>(TBD, TQ1)"]
    MAP["OpenStreetMap (Protomaps build)<br/>+ Copernicus GLO-30 terrain (D72)"]
    DS["Digital Sky / permits<br/>(reference only)"]
  end
  OP -- "monitors, verifies, escalates" --> TT
  PI -- "flies patrols, streams video" --> TT
  GU -- "checks in, scans" --> TT
  TR -- "shares GPS (optional)" --> TT
  VW -- "views status, reports" --> TT
  TT -- "radio script, briefing, SMS" --> GT
  BP -- "registrations via API" --> TT
  DR -- "video, telemetry" --> TT
  WE -- "positions, battery" --> TT
  TT -- "notifications" --> SMS
  MAP -- "offline packs" --> TT
  DS -. "permit numbers recorded" .-> TT
```

**What Trekker Tracker does not do:** fly drones on its own in Phase 1a (SDK-controlled flying is Phase 2, D64), identify faces, store personal data, or contact rescue services without an operator.

---

## 1.2 Containers (C4 level 2)

```mermaid
flowchart TB
  subgraph FIELD["FIELD STATION (one per site) — Docker Compose on any laptop or desktop (Linux, macOS, Windows)"]
    direction TB
    RP["Reverse proxy + local CA<br/>(Caddy, TLS on LAN, ADR-030)"]
    API["server: api<br/>FastAPI REST + overlay WebSocket"]
    VIS["vision workers<br/>(1 process per live stream)"]
    RUL["tt-worker: rules<br/>expected presence, A1–A12"]
    JOB["tt-worker: jobs<br/>uploads, evidence, retention, reports"]
    SYN["server: sync agent"]
    NOT["tt-worker: notifier<br/>SMS queue"]
    MTX["MediaMTX<br/>RTMP/RTSP in, WebRTC out"]
    MQ["Mosquitto (MQTT, after O2)"]
    PG[("Postgres + PostGIS<br/>data, job queue, NOTIFY bus")]
    FSO[("Evidence store<br/>content-addressed files")]
    PACK[("Models<br/>+ offline map pack (PMTiles + DEM)")]
    UI["Dashboard SPA (static)"]
  end
  subgraph CLOUDC["CLOUD HUB (India region)"]
    direction TB
    CAPI["server: api (role=cloud)<br/>booking API, sync API, remote view"]
    CJOB["server: jobs worker<br/>billing, packs, reports, retention"]
    CNOT["server: notifier"]
    CPG[("Managed Postgres + PostGIS")]
    COBJ[("Object storage<br/>evidence, packs, models, backups")]
  end
  PHONE["Pilot phone / controller<br/>(DJI Fly RTMP or a relay app)"]
  PWA1["Checkpoint App (PWA)"]
  PWA2["Tracker App (PWA)"]
  BROWSER["Operator browser"]
  WEAR["Wearables / gateway"]

  PHONE -- "RTMP/RTSP" --> MTX
  PILOTWEB["Pilot web page"] -- "pilot WS: instructions, Start scan" --> RP
  MTX -- "frames" --> VIS
  MTX -- "WebRTC" --> BROWSER
  VIS -- "observations" --> PG
  PG -- "every 15 s" --> RUL
  RUL -- "alerts, zone status" --> PG
  PG -- "NOTIFY (overlay boxes)" --> API
  BROWSER -- "polls (alerts every 2 s)" --> API
  API -- "overlay WebSocket" --> BROWSER
  BROWSER --> RP --> API
  UI -. served by .-> RP
  PWA1 --> RP
  PWA2 --> RP
  WEAR -- "MQTT" --> MQ --> API
  API --> PG
  JOB --> PG
  JOB --> FSO
  VIS --> FSO
  SYN --> PG
  SYN <-- "HTTPS (mTLS)" --> CAPI
  NOT --> PG
  NOT -. "when signal" .-> SMSX["SMS provider"]
  CAPI --> CPG
  CAPI --> COBJ
  CJOB --> CPG
  CNOT --> SMSX
  PWA2 -. "when signal" .-> CAPI
  BPX["Booking platforms"] -- "HTTPS + API key" --> CAPI
```

### Container responsibilities

> **As built (4 Dec 2026, ADR-024–028):** the rules, jobs, sync and notifier containers run as **one background process** (`tt-worker`, ADR-027); screens **poll** instead of one WebSocket (ADR-024); live streams are **not recorded in segments**, evidence pictures are kept instead (ADR-028); the map uses the site's **offline PMTiles + DEM pack**, made on the station (ADR-012 as amended, D72), with the plain map as the fallback (ADR-026). The reverse proxy, local CA, Docker Compose packaging and Mosquitto come with the installer (T-OPS-1) and the wearable choice (O2). The table below is the target layout, with these amendments marked.

| Container | Responsibility | Scales by | Fails how (see doc 3) |
|---|---|---|---|
| **Reverse proxy** | TLS termination with the site's local CA, routing, static dashboard files | — | Restarted by Docker; no state |
| **api** | REST for dashboard and PWAs (screens poll, ADR-024); WebSocket for the drone overlay only; booking API (cloud); device HTTP ingest; auth | Processes (uvicorn workers) | Stateless; restarts |
| **vision worker** | Decodes a stream, samples frames, runs detector + tracker + georeferencer, writes observations and evidence | 1 process per active stream; GPU shared | Drops frames under load (TRD T-VID-3); restart resumes from live edge |
| **rules worker** *(part of `tt-worker`, ADR-027)* | Expected-presence engine, A1–A12, zone staleness, alert dedup. Drone hazards and finished zone checks alert at once in the vision pipeline | Single active instance per site (leader lock in Postgres) | Restart replays from last processed event cursor |
| **jobs worker** *(part of `tt-worker`)* | Uploaded clip analysis, evidence clipping, retention, reports, pack download | Concurrency setting | Jobs are in Postgres; retried |
| **sync agent** *(`tt-sync`, or part of `tt-worker`)* | Outbox push, pull, evidence upload, clock offset | Single instance | Resumes from cursors; idempotent |
| **notifier** *(part of `tt-worker`)* | Sends queued SMS/push through the provider adapter when there is signal | Single instance | Queue survives; backoff |
| **MediaMTX** | Ingest RTMP/RTSP, WebRTC to browsers (no segment recording, ADR-028) | — | Restart; pilot re-pushes |
| **Mosquitto** | MQTT for wearable gateways (D25). *Added once the wearable is chosen (O2); HTTP ingest is built* | — | Restart; devices reconnect and buffer |
| **Postgres** | System of record on the site; job queue; LISTEN/NOTIFY bus | Vertical | WAL + fsync; see doc 3 power loss |
| **Camp kit** (multi-day treks) | The same containers in a `camp` role on lighter hardware, owning its camp's zones; links to the base by LoRa and satellite. See [doc 10](10-multi-day-and-turn-back.md). | One per camp | Runs offline for the whole trek; merges on return |
| **Company and authority views** | Read-only views served by the cloud API (and the field API on its LAN), filtered by role scope. See [doc 11](11-roles-and-permissions.md). | With the API | Show "as of" time when the site is offline |

---

## 1.3 Components of the server (C4 level 3)

One Python codebase organised as a **modular monolith**. Modules talk to each other only through their public service functions and domain events, never by reading another module's tables directly.

```mermaid
flowchart LR
  subgraph server["apps/server"]
    direction TB
    subgraph core["platform"]
      AUTH["auth & permissions"]
      AUD["audit (hash chain)"]
      BUS["event bus<br/>(outbox + NOTIFY)"]
      CLK["clock (HLC)"]
    end
    SITE["site_config<br/>routes, zones, checkpoints,<br/>restricted areas, rule params"]
    BOOK["booking<br/>API, PII screen, registrations"]
    IDN["identity<br/>trekkers, groups, credentials"]
    TRK["tracking<br/>scans, position fixes,<br/>device gateway + adapters"]
    AIR["aerial_ops<br/>drones, pilots, permissions,<br/>patrols, planner"]
    PER["perception (ingest side)<br/>video sources, telemetry,<br/>observations, zone checks"]
    SAF["safety<br/>expected presence, rules A1–A12,<br/>alerts, incidents"]
    NTF["notification<br/>radio script, briefing,<br/>SMS/push queue + providers"]
    BIL["billing<br/>per-trekker counts"]
    SYNC["sync<br/>push/pull, evidence upload"]
    RET["retention"]
    REP["reports"]
  end
  BOOK --> IDN
  IDN --> TRK
  SITE --> SAF
  TRK --> SAF
  PER --> SAF
  AIR --> PER
  SAF --> AIR
  SAF --> NTF
  IDN --> BIL
  SYNC --> BUS
  RET --> AUD
```

| Module | Owns tables (TRD §4) | Publishes events | Consumes |
|---|---|---|---|
| `site_config` | route, route_segment, zone, checkpoint, restricted_area, offline_pack, alert_rule_config | `config.version_published` | — |
| `booking` | registration (write), operator_account, api_key | `registration.upserted/cancelled` | — |
| `identity` | trekker, trek_group, credential | `trekker.created`, `credential.revoked` | registration events |
| `tracking` | scan_event, position_fix, device | `scan.recorded`, `position.batch` | credential events |
| `aerial_ops` | drone, pilot, permission, patrol | `patrol.started/ended`, `planner.instruction` | `alert.opened` (re-inspect) |
| `perception` | video_source, telemetry_sample, observation, zone_check | `observation.batch`, `zone.checked` | — |
| `safety` | alert, alert_action, incident, incident_transition, projections | `alert.upserted`, `incident.transitioned` | scans, positions, observations, zone checks, config |
| `notification` | notification | `notification.status` | `incident.transitioned` (user-originated only) |
| `billing` | billing_count | `billing.finalised` | scans, trek closed |
| `sync` | outbox, sync_cursor | — | all outbox rows |
| `platform/audit` | audit_event | — | every user action |

**Dependency rule:** an `attention` module (staff-only paging for unacknowledged alerts, D32, ADR-015) sits beside `notification` and may only address staff on the duty roster. `notification` accepts work only from `safety.incident` events whose originating actor is a *user* (P2). This is enforced in code and by an architecture test that imports the module graph and fails if any worker module calls `notification` directly.

---

## 1.4 Runtime flows

### 1.4.1 Live detection → alert (the critical path)

```mermaid
sequenceDiagram
  autonumber
  participant P as Pilot phone
  participant M as MediaMTX
  participant V as Vision worker
  participant DB as Postgres
  participant R as Rules worker
  participant A as API / WebSocket
  participant O as Operator dashboard
  P->>M: RTMP stream (+ SRT/telemetry if any)
  M->>V: decoded frames (RTSP pull)
  M-->>O: WebRTC video
  loop each sampled frame (default 1 fps on a processor, 5 with an NVIDIA GPU)
    V->>V: detect → track → georeference
    V->>DB: insert observation batch (≤1 Hz per track) + NOTIFY
    V-->>A: overlay message (low-latency path)
    A-->>O: overlay boxes (≤1 s)
  end
  DB-->>R: NOTIFY observation.batch
  R->>R: zone check, A1/A2/A7/A11, dedup
  R->>DB: upsert alert + evidence ref + NOTIFY
  DB-->>A: NOTIFY alert.upserted
  A-->>O: alert appears (≤5 s from detection)
```

There are **two paths** on purpose. The overlay path (vision → API → browser) is fast and lossy, because it only draws boxes. The alert path goes through the database, so it's durable and can be replayed. If the overlay path drops, no alert is lost.

### 1.4.2 Operator escalation → notification (human gate)

```mermaid
sequenceDiagram
  autonumber
  participant O as Operator
  participant A as API
  participant S as safety module
  participant N as notification module
  participant Q as Notifier
  participant G as Ground team
  O->>A: POST /alerts/{id}/escalate (session, TOTP-backed)
  A->>S: escalate(alert, actor=user)
  S->>S: create incident (status=open), audit
  S->>N: incident.transitioned (actor=user)
  N->>N: build radio script + on-site briefing
  N-->>O: full-screen radio script / briefing
  O->>G: reads script on handheld radio / briefs team in person
  O->>A: mark "read out" → status team_notified
  N->>Q: enqueue SMS (roster)
  alt signal available
    Q->>G: SMS sent
  else no signal
    Q->>Q: stays queued, backoff, dashboard shows "SMS pending"
  end
```

### 1.4.3 Booking → field station → check-in

```mermaid
sequenceDiagram
  autonumber
  participant B as Booking platform
  participant C as Cloud API
  participant F as Field sync agent
  participant FDB as Field Postgres
  participant CP as Checkpoint App
  B->>C: POST /registrations (API key, Idempotency-Key)
  C->>C: closed schema + PII screen → 201 / 422
  F->>C: GET /sync/v1/pull?cursor (when link exists)
  C-->>F: registrations, config versions
  F->>FDB: apply
  Note over FDB: Pre-trek readiness check turns green
  CP->>FDB: (on LAN) fetch credential list for today
  CP->>CP: offline: create trekkers, bind QR/NFC + wearable
  CP->>FDB: push scan_event + trekker rows (when on LAN)
  FDB-->>C: outbox push → billing counts
```

### 1.4.4 Assisted patrol loop

```mermaid
sequenceDiagram
  participant PL as Planner (aerial_ops)
  participant PI as Pilot (dashboard / phone)
  participant V as Vision
  participant S as Safety
  PL->>PI: Next: Zone 4, 40 m, −60°, 30 s, expect G-12 (6)
  PI->>PL: start scan
  V->>S: observations → zone_check(Zone 4, 6 people)
  PI->>PL: done
  S-->>PL: alert.opened in Zone 3 → boost priority
  PL->>PI: Next: Zone 3 (re-inspect)
```

### 1.4.5 Sync

Covered in [02-data-architecture.md §2.6](02-data-architecture.md#26-sync-architecture).

---

## 1.5 Internal communication choices

| Need | Mechanism | Why |
|---|---|---|
| Durable domain events on a site | Row insert + `outbox` row in the same transaction, then `NOTIFY` | Exactly-once from the database's point of view; works offline; no extra broker (P10) |
| Wake up consumers | ~~Postgres `LISTEN/NOTIFY`~~ The background process runs every 15 s; urgent drone alerts are raised where they are detected (ADR-027). `NOTIFY` is used only to carry overlay boxes from the vision process to the API | One process to supervise on a laptop |
| Background jobs | Postgres-backed queue | Same reason |
| Low-latency overlay | In-memory publish from vision worker to API over a local Unix socket | Lossy is fine; it isn't the record |
| Browser updates | ~~One WebSocket per client with typed messages + resume cursor~~ Screens poll: alerts every 2 s, other data 10–30 s; last answer cached on the device (ADR-024, D67) | Works on a weak site Wi-Fi; nothing to resume |
| Device ingest | MQTT (field) and HTTPS (field + cloud) | Fits common tracker gateways |
| Field ↔ cloud | HTTPS with mutual TLS, batch push/pull | Works through any NAT or mobile link; resumable |

---

## 1.6 Deployment architecture

### 1.6.1 Physical site kit

```mermaid
flowchart LR
  subgraph KIT["Control point kit"]
    UPS["UPS / power bank<br/>+ generator or solar"]
    FSHW["Field station<br/>(GPU laptop, edge box<br/>or CPU laptop — O3)"]
    RT["Wi-Fi router / hotspot<br/>(LAN for all devices)"]
    UP["Uplink when available<br/>(4G/5G modem, site Wi-Fi)"]
    SCR["Second screen (optional)"]
    RAD["Handheld radios"]
    GW["Wearable gateway<br/>(if device needs one, O2)"]
  end
  UPS --> FSHW
  UPS --> RT
  FSHW --- RT
  RT --- UP
  FSHW --- SCR
  GW --- RT
  PH["Pilot phone/controller"] -. Wi-Fi .- RT
  CPD["Checkpoint phones"] -. "Wi-Fi at base,<br/>offline on trail" .- RT
```

Checkpoints along the trail are usually **out of LAN range**. The Checkpoint App works fully offline and syncs when it comes back to base or gets any signal (see doc 3, E-ID-4).

### 1.6.2 Cloud deployment

| Element | Choice (baseline) | Note |
|---|---|---|
| Region | India (D20) | Provider open (TQ3) |
| Compute | Managed containers (api ×2+, jobs ×1+, notifier ×1) | Stateless; horizontal |
| Database | Managed Postgres 16 + PostGIS, HA pair, PITR | |
| Objects | Object storage with lifecycle rules per retention class | |
| Edge | Managed TLS / load balancer; WAF on booking API | |
| Environments | `dev`, `staging`, `prod`; plus a **field station simulator** in CI | |

### 1.6.3 Process supervision on the field station
All containers run with `restart: unless-stopped` and health checks. A watchdog (systemd unit) restarts the Compose stack if Docker itself fails. The stack starts automatically on boot, so the site recovers on its own after a power cut.

---

## 1.7 Technology map

| Concern | Baseline (TRD §3) |
|---|---|
| Language (server, vision) | Python 3.12 |
| Web framework | FastAPI, Pydantic v2 |
| ORM / migrations | SQLAlchemy 2, Alembic |
| Database | PostgreSQL 16 + PostGIS 3 (field and cloud) |
| Jobs | One background process with Postgres-held state (ADR-027) |
| Media | MediaMTX; FFmpeg/GStreamer |
| Inference | ONNX Runtime (CUDA, TensorRT, CPU) |
| Messaging (devices) | HTTP gateway endpoint; Mosquitto MQTT after O2 |
| Front end | React + TypeScript, Vite; MapLibre GL + PMTiles offline pack with hill shading and contours (D72); SVG site map as fallback (ADR-026) |
| PWAs | React + Workbox + IndexedDB; Web NFC |
| Live relay (P0) | Off-the-shelf relay apps and mirroring + OBS; no custom app (D63). DJI Mobile SDK app is Phase 2 (D64). |
| Packaging | Docker Compose (field), containers (cloud), infrastructure as code |

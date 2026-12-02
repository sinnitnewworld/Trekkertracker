# 8. Architecture decision records

Short records of the main architecture choices. Status values: **Accepted** (follows directly from PRD/TRD), **Proposed** (an architecture choice open to challenge), **Pending** (waiting on an open item).

---

### ADR-001 — Edge-first: field station runs the site on its own
- **Status:** Accepted (D9, PRD §10)
- **Context:** Trails often have no signal. Alerts can't depend on the cloud.
- **Decision:** All detection, rules, alerts and escalation run on the field station. The cloud aggregates, distributes configuration and handles bookings and billing.
- **Consequences:** Two deployments to operate. Sync is a core subsystem. Each site needs local hardware (O3).

### ADR-002 — Modular monolith, one codebase in two roles
- **Status:** Proposed (follows TRD §3)
- **Context:** Small team. Rules must behave identically at field and cloud.
- **Decision:** One Python server package with domain modules and enforced boundaries, started as `role=field` or `role=cloud`. Vision runs as separate processes from the same repo.
- **Alternatives:** Microservices (rejected: too heavy for a laptop at a site, more to fail); separate field and cloud codebases (rejected: logic drift).
- **Consequences:** Module boundaries need an architecture test to stay clean.

### ADR-003 — Postgres as database, job queue and event bus on the field station
- **Status:** Proposed
- **Context:** Fewer moving parts is better on a laptop in a forest (P10).
- **Decision:** Transactional outbox + `LISTEN/NOTIFY` + polling safety net + Postgres-backed jobs. No Kafka, RabbitMQ or Redis.
- **Consequences:** Throughput limits are far above site needs. If the cloud needs a stream platform later, it can be added there only.

### ADR-004 — Append-only facts, derived projections
- **Status:** Accepted (TRD §2.3)
- **Decision:** Scans, fixes, observations, alerts, actions and transitions are immutable. Current state lives in projections that can be rebuilt.
- **Consequences:** Simple sync and audit. Projections must store their cursor and be rebuildable (tested).

### ADR-005 — UUIDv7 IDs + hybrid logical clock
- **Status:** Accepted (TRD T-SYNC-5)
- **Decision:** IDs are created on whatever device makes the record, and are time-ordered. The HLC orders events across nodes with drifting clocks.
- **Consequences:** No central ID service. Dedup by id works across every path.

### ADR-006 — Single-writer ownership per entity
- **Status:** Proposed
- **Decision:** Each entity has one place where it is written (doc 2 §2.6.1). The only multi-writer data is versioned configuration and append-only position fixes.
- **Consequences:** Almost no merge logic. Cloud incident editing is read-only in Phase 1.

### ADR-007 — Two output paths from vision: lossy overlay, durable observations
- **Status:** Proposed
- **Decision:** Every frame goes to the overlay (in-memory, can be dropped). Observations are persisted at ≤ 1 Hz per track, plus all observations linked to alerts.
- **Consequences:** Meets the ≤ 1 s overlay target without database pressure. Per-frame history isn't kept (doc 2 §2.5 explains why).

### ADR-008 — Raw video stays on site by default
- **Status:** Proposed (supports D12, D23)
- **Decision:** Only evidence clips and frames sync to the cloud. Raw segments live in a quota-bounded ring buffer on the field station.
- **Consequences:** Low bandwidth and lower privacy exposure. A lost station loses its raw video, but the evidence for every alert is already extracted.

### ADR-009 — Human-gated notification enforced by architecture
- **Status:** Accepted (D10)
- **Decision:** `notification` only accepts user-originated incident events. An architecture test fails the build on any other path.
- **Consequences:** Some delay before outside notification, which the PRD accepts by design.
- **Amendment (D32):** paging a backup **staff member** about an unacknowledged alert is allowed, through a separate `attention` module (ADR-015). The architecture test covers both modules: `notification` accepts only user-escalated incidents, and `attention` can only address staff on the site's duty roster.

### ADR-015 — Staff-only attention paging, separate from notification
- **Status:** Accepted (D32)
- **Context:** An alert may go unacknowledged while the operator is away. The PRD requires a human before anything goes to rescue teams.
- **Decision:** A dedicated `attention` module escalates locally (sound, banner), then pages the on-duty backup staff member by LAN push or SMS. Its recipients come only from the staff duty roster, and its messages carry no evidence. It shares the SMS provider adapter with `notification`, but not its recipient lists.
- **Consequences:** A missed alert still gets human eyes on it quickly, and the human-gated rescue path stays intact.

### ADR-016 — Read-only dashboard replica on staff devices
- **Status:** Accepted (D37)
- **Decision:** The dashboard can be installed as a PWA in read-only replica mode. It caches a snapshot from the field station over the LAN every 30 s and keeps it if the station disappears.
- **Consequences:** The last-known picture survives a station failure. The replica is clearly marked "as of HH:MM" so stale data isn't mistaken for live.

### ADR-010 — Capability profiles instead of drone-model logic
- **Status:** Accepted (D5, D6)
- **Decision:** Features check capabilities (telemetry fields, thermal, SDK control, dock).
- **Consequences:** New drones are added as profiles, not code.

### ADR-011 — ONNX Runtime with a model registry and licence gate
- **Status:** Accepted for licence (D39: permissive only); model choice by benchmark; hardware pending O3
- **Decision:** All models are ONNX files behind the `Detector` interface, distributed signed through the registry, and activated only between treks. Release builds are blocked until an approved licence list exists.
- **Consequences:** Model choice can be made late without changing code.

### ADR-012 — Offline maps as PMTiles + DEM packs
- **Status:** Pending TQ5 (source and licence)
- **Decision:** A cloud-built pack per site, pulled during pre-trek readiness.

### ADR-013 — Radio script as a primary notification channel
- **Status:** Accepted (D16)
- **Decision:** The system generates a structured spoken message. SMS is secondary and queued.
- **Consequences:** Works with zero connectivity. Needs radio discipline in the runbooks.

### ADR-014 — Site scoping in the data layer
- **Status:** Accepted (D14)
- **Decision:** Every query is scoped by `site_id` through the data access layer. Node certificates carry the site.
- **Consequences:** Cross-site views (Phase 2) need an explicit, separately authorised path.

---

### ADR-017 — Zones belong to the site, not to a route
- **Status:** Accepted (D40)
- **Context:** Routes share trail sections, and groups from several companies walk the same zones. A drone check sees everyone in a zone.
- **Decision:** `zone` is site geography. Routes reference zones in order (`route_zone`). Expected presence is computed per group and summed per zone.
- **Consequences:** Zone counts are correct on shared sections. Route edits don't duplicate zones. The map editor draws zones once per site.

### ADR-018 — Company view enforced in the data layer
- **Status:** Accepted (D45, D46)
- **Decision:** A `company` role scoped to one operator account. Every query for that role is filtered by the account in the data access layer, the same way `site_id` is (ADR-014). The view never includes other accounts' groups, zone totals, raw alerts, observations, evidence or video. Incident notices reach it only after an operator escalates.
- **Consequences:** Pulls part of the Phase 2 role model into Phase 1. Companies see stale data while a site is offline, so the view always shows an "as of" time.

### ADR-019 — Open and closed trails
- **Status:** Accepted (D41, D42)
- **Decision:** A site-level `trail_mode`. On open trails, drone-only person alerts are off unless the operator starts a search on a zone; GPS and scans drive alerts for our people. Populated areas are excluded from counts and person alerts on every trail.
- **Consequences:** Far fewer false alerts on busy trails, at the cost of relying more on GPS devices there (raises the importance of O2).

### ADR-020 — Camp kits own their zones
- **Status:** Accepted (D55)
- **Decision:** Camp kits run the same field software in a `camp` role. Each zone belongs to exactly one control point, which runs its checks, rules and alerts. Groups are handed over by position. Every kit carries the full trek dataset so it can run offline for the whole trek.
- **Consequences:** More hardware and staff per multi-day site. No cross-node conflicts, because only one node writes each zone's results (extends ADR-006).

### ADR-021 — Constrained links carry summaries, full sync merges later
- **Status:** Accepted (D56; amends D16 for camps)
- **Decision:** LoRa and satellite carry a small, priority-queued message set that uses the same record IDs as the full data. Satellite carries counts and post-escalation incident summaries only. Full sync on return merges everything by ID.
- **Consequences:** The base knows each camp's state within minutes to hours, without video or evidence leaving the camp until it's back.

### ADR-022 — Off-the-shelf relay apps instead of an SDK or custom app in Phase 1
- **Status:** Accepted (D63, D64)
- **Context:** Neither test drone (Potensic Atom 2, DJI Avata 360) has a developer kit, and the Atom 2 has no built-in streaming. Many existing apps already relay a phone screen or a mirrored feed as a standard stream.
- **Decision:** The field station accepts any standard stream (RTMP, RTSP, SRT) and window capture, and masks each drone app's on-screen controls. Pilots use approved third-party relay apps. Start scan comes from the pilot web page or the dashboard. Detections from drones without live location data are placed at the instructed patrol point with a wide error radius. A custom relay app is built only if testing shows no existing app works.
- **Consequences:** No native app to build or maintain in Phase 1. Depends on third-party apps working with each drone app, which is checked (V2) and controlled by an approved list (local-only, no cloud, business licence). Placement stays approximate until `.SRT` uploads (Avata 360).

### ADR-023 — 360° video analysed as virtual perspective views
- **Status:** Accepted (D65), conversion pending TQ8
- **Decision:** 360° frames are cut into several ordinary views and run through the same detector, instead of training a 360° model.
- **Consequences:** No extra model or licence. More compute per frame, which is fine because 360° analysis runs after landing, not live. 360° footage is **not** treated as complete coverage: detail per direction is low and terrain blocks the view, so coverage is computed per zone from line of sight and measured detection range.

## Seams for open items

| Open item | Seam | Default until decided |
|---|---|---|
| O1 pilot trail | Site configuration + offline pack | Sample route in `data/samples` |
| O2 wearable | `DeviceAdapter` | `tracker-app` + `generic-json` adapters |
| O3 field hardware | ONNX Runtime execution providers; benchmark command | Run on whatever is available; CPU fallback |
| ~~O4~~ model licence | **Decided (D39):** permissive only; licence gate allows Apache-2.0, MIT, BSD | — |
| O5 price / retention defaults | `site.retention_policy`; billing counts | Wizard requires explicit values |
| O6 booking partners | Booking API + sandbox | Partner-agnostic API |
| TQ1 SMS provider | `NotificationProvider` | Fake provider; SMS stays queued |
| ~~TQ2~~ offline walk-ins | **Decided (D38):** provisional registration | — |
| TQ3 cloud provider | Infrastructure as code + `ObjectStore` interface | Any S3-compatible storage + managed Postgres |
| TQ4 test-drone live paths | `VideoSource` (DJI Fly RTMP, relay apps, window capture, upload) | Upload path always available |
| TQ8 Avata 360 `.OSV` | `OsvConverter` in the upload pipeline | Patrol in single-lens mode |
| TQ5 map source | `MapPackSource` | Developer tiles for samples only |
| TQ6 weather provider | `WeatherProvider` | No forecast; pilot enters conditions |
| TQ7 camp links | `CampLink` (LoRa, satellite) | Voice radio; full sync on return |

---

## Edge-case product decisions

Decided on 2 Dec 2026. Recorded in PRD D28–D38 and TRD §10.4.

| # | Question | Decision | PRD | TRD | Edge case |
|---|---|---|---|---|---|
| X1 | More people than booked | Supervisor override; extras tracked and flagged for billing | D28 | T-EDGE-1 | E-ID-1 |
| X2 | Planned group split | Guide splits in the app | D29 | T-EDGE-2 | E-ID-6 |
| X3 | Known off-trail spots | Allowed areas **with a time limit** | D30 | T-EDGE-3 | E-ID-7 |
| X4 | Closing with unresolved items | Blocked until resolved | D31 | T-EDGE-4 | E-ID-8, E-ALT-5 |
| X5 | Unacknowledged alert | Sound + banner, **then page a backup staff phone** (staff only) | D32 | T-EDGE-5 | E-ALT-2 |
| X6 | Shift handover | Required handover screen | D33 | T-EDGE-6 | E-ALT-7 |
| X7 | Flying not allowed | Site-wide no-fly flag | D34 | T-EDGE-7 | E-REG-3 |
| X8 | Wrong clock | Block trek start if > 60 s off | D35 | T-EDGE-8 | E-SYN-3 |
| X9 | Drone sees fewer than expected | Count-mismatch warning | D36 | T-EDGE-9 | E-AI-2 |
| X10 | Total station failure | **All three**: paper pack, read-only phone copy, spare station | D37 | T-EDGE-10 | §3.2 L4, E-HW-3 |
| TQ2 | Booking not on offline station | Provisional registration | D38 | T-EDGE-11 | E-NET-5 |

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

### ADR-010 — Capability profiles instead of drone-model logic
- **Status:** Accepted (D5, D6)
- **Decision:** Features check capabilities (telemetry fields, thermal, SDK control, dock).
- **Consequences:** New drones are added as profiles, not code.

### ADR-011 — ONNX Runtime with a model registry and licence gate
- **Status:** Pending O4 (model choice), O3 (hardware)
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

## Seams for open items

| Open item | Seam | Default until decided |
|---|---|---|
| O1 pilot trail | Site configuration + offline pack | Sample route in `data/samples` |
| O2 wearable | `DeviceAdapter` | `tracker-app` + `generic-json` adapters |
| O3 field hardware | ONNX Runtime execution providers; benchmark command | Run on whatever is available; CPU fallback |
| O4 model licence | `Detector` + registry + licence gate | Dev builds only; release blocked |
| O5 price / retention defaults | `site.retention_policy`; billing counts | Wizard requires explicit values |
| O6 booking partners | Booking API + sandbox | Partner-agnostic API |
| TQ1 SMS provider | `NotificationProvider` | Fake provider; SMS stays queued |
| TQ2 offline walk-ins | Site flag `allow_provisional_registration` | `false` (refuse) |
| TQ3 cloud provider | Infrastructure as code + `ObjectStore` interface | Any S3-compatible storage + managed Postgres |
| TQ4 Mini 3 RTMP | `VideoSource` (RTMP or upload) | Upload path always available |
| TQ5 map source | `MapPackSource` | Developer tiles for samples only |

---

## Behaviours in the edge-case architecture that go beyond the PRD

[Doc 3](03-edge-case-architecture.md) proposes some product behaviours that the PRD doesn't specify. They are **proposals for your sign-off**, not decisions. Each was added because a failure mode needed a defined response.

| # | Proposal | Edge case | Why |
|---|---|---|---|
| X1 | Supervisor override to check in more people than booked, flagged for billing | E-ID-1 | Otherwise extra people go untracked |
| X2 | Guide can split a group in the app | E-ID-6 | Groups legitimately separate; avoids constant A5 alerts |
| X3 | `allowed_area` polygons (viewpoints, toilets) where off-route doesn't alert | E-ID-7 | Reduces predictable false alerts |
| X4 | Treks can't be closed while trekkers are unresolved or incidents are open | E-ID-8, E-ALT-5 | Nobody is forgotten at the end of the day |
| X5 | Local escalating sound and full-screen banner for unacknowledged alerts | E-ALT-2 | Operator away from screen |
| X6 | Shift handover screen that must be acknowledged | E-ALT-7 | Continuity between operators |
| X7 | Site-wide "no flying" flag showing "aerial unavailable" | E-REG-3 | Distinguishes "not allowed" from "not checked" |
| X8 | Block trek start if the clock is off by more than 60 s | E-SYN-3 | Overdue rules depend on correct time |
| X9 | Count-mismatch warning when the drone sees fewer people than expected | E-AI-2 | Tree cover hides people; avoids false "clear" |
| X10 | L4 paper procedure with printed QR lists exported at readiness | §3.2 | Total station failure |

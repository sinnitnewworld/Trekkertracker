# Trekker Tracker — Architecture

| | |
|---|---|
| **Version** | v0.1 draft, 2 December 2026 |
| **Based on** | [PRD v0.3](../PRD.md), [TRD v0.2](../TRD.md) |
| **Diagrams** | Mermaid (renders on GitHub and in most Markdown viewers) |

This folder describes how Trekker Tracker is built. Each document covers one view of the same system:

| # | Document | Answers |
|---|---|---|
| 1 | [Technical architecture](01-technical-architecture.md) | What are the parts, how do they talk, where do they run? (context, containers, components, runtime flows, deployment) |
| 2 | [Data architecture](02-data-architecture.md) | What data exists, who owns it, where it lives, how it moves and syncs, how long it is kept |
| 3 | [Edge-case & resilience architecture](03-edge-case-architecture.md) | What happens when things go wrong: degradation levels, failure catalogue, fail-safe rules |
| 4 | [Security & privacy architecture](04-security-privacy-architecture.md) | Trust zones, identity, keys, threat model, privacy by design |
| 5 | [AI / vision architecture](05-ai-vision-architecture.md) | Video → detections → map → rules; model lifecycle and evaluation |
| 6 | [Integration architecture](06-integration-architecture.md) | Booking API, drones, wearables, SMS, maps: contracts and adapters |
| 7 | [Operations architecture](07-operations-architecture.md) | Install, update, observe, back up, recover, scale |
| 8 | [Architecture decision records](08-decisions.md) | Why each major choice was made, and what it costs |
| 9 | [Data flows](09-data-flows.md) | Every path data takes (DF-01–DF-29), with the APIs that carry it |
| 10 | [Trek types, multi-day and turning back](10-multi-day-and-turn-back.md) | Camps, stages, roll calls, camp kits, camp links, turning back |
| 11 | [User roles and permissions](11-roles-and-permissions.md) | Every role, its scope, what it can do, and the rules around access |
| 12 | [Test drones](12-test-drones.md) | Potensic Atom 2 and DJI Avata 360: capabilities, video paths, 360° analysis, checks to run |

API specifications are in [`docs/api/`](../api/README.md).

---

## The system in one picture

```mermaid
flowchart LR
  subgraph SITE["Trekking site (often no mobile signal)"]
    D["Drone + pilot phone"]
    CP["Checkpoint App<br/>(guides)"]
    TA["Tracker App / wearables<br/>(trekkers, leaders)"]
    FS["FIELD STATION<br/>video · AI · rules · alerts<br/>dashboard · local DB"]
    OPS["Operator + ground team<br/>(our service team)"]
    D -- "video + telemetry" --> FS
    CP -- "scans" --> FS
    TA -- "GPS / device data" --> FS
    FS -- "dashboard, radio script,<br/>on-site briefing" --> OPS
  end
  subgraph CLOUD["Cloud hub (India region)"]
    API["Booking API"]
    HUB["Sync · multi-site data<br/>billing · reports · backups"]
    NOTIF["SMS / push"]
  end
  BP["Booking platforms"] -- "registrations<br/>(no personal data)" --> API
  API --> HUB
  FS <-. "sync whenever<br/>any link exists" .-> HUB
  TA -. "GPS when signal" .-> HUB
  HUB --> NOTIF
  NOTIF -. "SMS" .-> OPS
```

## Architecture principles

These follow from the PRD decisions and the TRD. Every design choice in this folder should be checkable against them.

| # | Principle | Comes from | What it means in practice |
|---|---|---|---|
| P1 | **The site can run on its own** | D9, PRD §10 | The field station never needs the cloud to detect, alert or escalate. The cloud is for aggregation, not control. |
| P2 | **A human decides every escalation** | D10 | Only a logged-in operator's action can create an incident or send a notification. Automation may *suggest* or *re-inspect*, never *dispatch*. |
| P3 | **Absence of evidence is not evidence of safety** | PRD §7 (zone staleness), D7 | Unknown is shown as grey "Not checked" or amber "Check overdue", never as "clear". Missing data raises attention; it doesn't hide it. |
| P4 | **No personal data, by construction** | D12, D11 | Personal data is rejected when it arrives. The schema has no place to store it. Aerial video is still treated as sensitive. |
| P5 | **Capabilities, not models** | D5, D6, PRD §8 | Code branches on what a drone or device *can do*, never on brand or model name. |
| P6 | **Facts are append-only; state is derived** | TRD §2.3 | Scans, fixes, observations, alerts and transitions are immutable events. Current state is a projection that can be rebuilt. |
| P7 | **Everything belongs to a site** | D14 | Every row, file, key and metric carries `site_id`. One cloud serves many sites. |
| P8 | **Undecided things sit behind seams** | O2–O6, D26, TQ1–TQ5 | Model, wearable, SMS provider, cloud vendor and field hardware are all behind interfaces, so a later decision changes one adapter, not the system. |
| P9 | **One codebase, two roles** | TRD §3 | The same server code runs as `field` or `cloud`. This avoids two implementations of the same rules drifting apart. |
| P10 | **Boring, offline-friendly technology** | D9, D21 | Postgres for data *and* job queue *and* change notifications on the field station. No extra brokers that can fail on a laptop in a forest. |

## Status of decisions referenced here
- **Confirmed (PRD):** D1–D73 (D72: offline map pack; D73: trail list for planning treks, ADR-029; D67–D71: as-built choices, ADR-024–028; D66: delivery in releases R0–R4; D62–D65: test drones Potensic Atom 2 and DJI Avata 360; D61: user roles; D57–D60: weather, power, rescue agencies, minors; D51–D56: turning back and multi-day treks; D28–D38 edge cases, D39 AI model licences, D40–D50 scenario decisions; see [SCENARIOS.md](../SCENARIOS.md)).
- **Open (PRD):** O1 pilot trail · O2 wearable device · O3 field hardware · O5 price and default retention · O6 first booking partners.
- **Open (TRD):** TQ1 SMS provider · TQ6 weather provider · TQ3 cloud provider · TQ4 test-drone live paths · TQ7 camp links · TQ8 Avata 360 360° files. TQ5 (map source) closed by D72.

The architecture is designed so that **none of the open items blocks building**. Each one maps to a named adapter or configuration value (see [08-decisions.md](08-decisions.md), "Seams").

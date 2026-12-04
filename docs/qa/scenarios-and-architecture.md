# Scenarios and architecture check

Checked on 2026-12-04 against the code on branch `ccr-0764290e-nwsxvq`. Part of the QA pass; see [qa-report.md](qa-report.md).

## 1. Scenarios (docs/SCENARIOS.md)

Each of the 41 scenarios, checked against the decisions in SCENARIOS.md §0 and what is built.

| # | Scenario | Result | How it is handled now |
|---|---|---|---|
| S1 | Several companies on one trek | Handled | Shared trek, unique group codes per trek, company sees own bookings only (D45), details-free incident notice (D46). Zone counts add up across groups. |
| S2 | Trekkers booked directly with the forest department | Handled | Forest department as a registration source; billing set per site contract (D49). |
| S3 | Walk-ins with no booking | Handled | On-site registration as a normal flow (D48). |
| S4 | Government permit systems | Partly | CSV/permit import with the same validator (R4). No live integration with any specific portal; RFID pilgrim cards not read. |
| S5 | Solo trekker | Handled | Group of one. |
| S6 | Very large group | Partly | Several checkpoint phones in parallel, batch QR printing. Drone counts of dense clusters untested without footage (E-AI-3). |
| S7 | Guides, porters, cooks | Handled | Staff are anonymous group members with a role; counted, not billed (D43). |
| S8 | Minors | Handled | Minors flag, partner consent, shortest retention (D60). |
| S9 | Changes on the day | Handled | Supervisor approval for extras; no-shows not billed. |
| S10 | Trekker joins another group | Partly | Move between groups on the trail is built; moving between groups of different companies is refused, not defined. |
| S11 | Out-and-back | Handled | Turnaround point on the route (D47). |
| S12 | Loop | Handled | |
| S13 | One-way traverse | Handled | Several exits per route, check-out at any exit. |
| S14 | Shared trail sections | Handled | Zones are site geography; expected people add up across routes (D40). |
| S15 | Several entry points | Handled | Several entries per route. |
| S16 | Dense canopy | Not handled | No "not visible from the air" flag on zones. Out of scope with D50 (no site types); a canopy zone will turn amber when not checked. |
| S17 | Crossings, cliffs | Partly | Restricted and hazard areas on the map; no weather-dependent hazard state. |
| S18 | Landslide, trail blocked | Partly | Obstruction detection (A10), turn back with escort (D51). No zone closure or rerouting. |
| S19 | Villages, shrines, stalls | Handled | Populated areas: not counted, no person alerts (D42). |
| S20 | Multi-day with camps | Handled | Stages, camps, roll calls (D54). |
| S21 | Long route beyond drone range | Handled | Base plus camp kits (D55). |
| S22 | Night trek | Handled | Night limits for RGB drones from sun position. |
| S23 | Rain, fog, wind, cold | Handled | Limits per drone, forecast when online, cold battery factor (D57). Provider not chosen yet (TQ6). |
| S24 | Trek runs into the night | Handled | Treks keyed by id; site time zone. |
| S25 | Season closures and quotas | Not handled | No site calendar. Not part of D57; left as a gap. |
| S26 | Locals and pilgrims not on our list | Handled | Closed or open trail per site (D41). |
| S27 | Pack animals and dogs | Handled | Fixed dangerous-wildlife list; other animals ignored (D44). |
| S28 | Dangerous wildlife | Handled | A8 with nearby groups. |
| S29 | Turning back | Partly | Turn back with escort, return leg, health alert (D51, D52). The suggestion "Record a turn back?" from GPS separation is not built (T-TB-5). |
| S30 | Helicopter or mule evacuation | Partly | "Evacuated" as an outcome; helicopter as an outside agency. Our no-fly is set by hand, not linked to the evacuation. |
| S31 | Mass pilgrimage crowds | Out of scope | Crowd mode not now (D53). |
| S32 | Elderly or carried pilgrims | Handled | Group's own pace. |
| S33 | No signal for days | Partly | Offline first; satellite summaries per camp built, needs a real device (T-MD-8). |
| S34 | No grid power | Partly | Camp kit battery shown; station power is per-site setup (D58), no UPS reading. |
| S35 | Wearables without mobile network | Partly | Generic HTTP gateway built; LoRa radios need hardware; MQTT not built. |
| S36 | Radio dead zones | Not software | Site setup checklist item. |
| S37 | No drone flying allowed | Out of scope | D50: only drone-permitted sites. |
| S38 | Outside rescue agencies | Handled | Agencies per site, handover summary, record of who was told (D59). |
| S39 | Outside India | Out of scope for now | India-only hosting (D20). |
| S40 | Languages | Partly handled | The phone screens (guides, group leaders, pilots) are in English, Kannada and Hindi, with a language switch; the dashboard is English (T-UI-10). Translations need a native speaker's review. |
| S41 | Authority view | Handled | Authority viewer role with counts, incidents, 7-day report. |

**Totals:** 24 handled, 11 partly, 2 not handled (S16, S25), 1 site-setup task (S36), 3 out of scope by decision (S31, S37, S39).

## 2. Architecture (docs/architecture)

Where the build differs from the architecture documents. **Update, 4 Dec 2026:** the polling screens, plain map, single background process and evidence pictures were accepted and recorded as PRD D67–D71 and ADR-024–028; the architecture documents now describe them. **Update, later on 4 Dec 2026:** the offline map pack was built (D72, ADR-012 accepted). The installer, mutual TLS, MQTT, infrastructure as code and signed updates remain to be built (TRD open item LS1).

| Architecture says | Built | Effect | Doc |
|---|---|---|---|
| Field station as Docker Compose with a reverse proxy, local CA and TLS on the LAN | Python processes (`tt-server`, `tt-worker`) and Vite build; no Compose file, proxy or local CA | **Not installable on a site yet.** TLS on the field LAN, auto-start after a power cut and disk encryption are installation steps that do not exist. | 01 §1.2, §1.6 |
| One WebSocket per browser with typed messages | Each screen polls (2 s for the attention banner, 10–30 s elsewhere); video overlay does use a WebSocket | Data on most screens is up to 10 s old. Alert sound and banner come within 2 s. | 01 §1.5 |
| Rules worker woken by `LISTEN/NOTIFY` | Time-based rules (overdue, stationary, off-route) run every 15 s in `tt-worker`. Drone hazards and finished zone checks raise alerts at once, in the request that stores them | Drone-to-alert path is immediate on the server; GPS-based rules are up to 15 s late, against thresholds measured in minutes. | 01 §1.4.1, §1.5 |
| Separate containers for rules, jobs, notifier and sync | One worker process runs them all in turn | Simpler; one slow step delays the others. The status banner shows if the worker stops. | 01 §1.2 |
| Mosquitto (MQTT) for wearable gateways | HTTP gateway endpoint only | MQTT gateways can't connect until O2 picks a device. | 01 §1.2, 06 |
| Field ↔ cloud over mutual TLS | HTTPS with a per-node token (revocable) | Weaker than mTLS if the token leaks; revoke is built. | 01 §1.5, 04 |
| MapLibre GL with PMTiles and a DEM pack | **Closed by D72:** MapLibre over the site's offline pack (made on the station, not in the cloud); SVG map when there is no pack | Sightings placed on the terrain when a pack is present. Packs not signed yet. | 01 §1.7 |
| Video segment ring buffer | Evidence frames around alerts; no continuous segments | Footage before an alert is the frames kept, not video. | 01 §1.2 |
| Infrastructure as code, signed updates | Not built | Cloud is set up by hand; updates are not signed. | 07 |

Everything else in the architecture documents matched what was checked: outbox in the same transaction, hybrid logical clock, conflict rules, content-addressed evidence, retention job, hash-chained audit, roles and scopes, step-up, break-glass, device tokens with PIN, cached verifiers on kits, model registry with licence and hash checks, georeferencing with error radius, assisted patrol, human gate on every escalation.

## 3. Fixed during this check

- The attention banner polled every 5 s, which by itself could use the whole 5 s alert budget (T-ALT-2). Now 2 s.

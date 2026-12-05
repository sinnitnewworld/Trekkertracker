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
- **Status:** Accepted, amended by ADR-027 (no `LISTEN/NOTIFY` wake-up for rules; one background process)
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
- **Status:** Accepted (PRD D72, 4 Dec 2026; closes TQ5). Amended: built on the field station, not in the cloud.
- **Decision:** One pack per site in the station's data folder: `basemap.pmtiles` (Protomaps OpenStreetMap build cut to the site's area plus 3 km, zoom 9–15, no boundary layer), `terrain.pmtiles` (Terrarium tiles from Copernicus GLO-30, zoom 8–12), `dem.tif` (the same terrain for placing sightings), label fonts and icons, and `manifest.json` with sources and credits. Made once while online by the background process or `tt-admin map-pack`; served by the station's own API, so the map needs no internet. The readiness check shows whether the pack is real, sample or missing.
- **Consequences:** Roads, rivers, villages, hill shading and contours under the trail, offline. Sightings in steep valleys are placed on the terrain instead of flat ground. A pack is about 5–40 MB per site. Copernicus is a surface model, so heights in dense forest are tree tops; the error radius covers this. Packs are not signed yet (comes with signed updates, T-OPS-2).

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

---

## As-built decisions (4 Dec 2026)

Recorded after the QA pass, so the documents match the code. Each one replaces part of an earlier requirement; the TRD rows are marked "Amended by".

### ADR-024 — Screens poll the station; only the video overlay is pushed
- **Status:** Accepted (D67). Amends TRD T-UI-2, §1.5 "Browser updates".
- **Context:** One typed WebSocket per browser needs a resume cursor and reconnect logic on every screen, and is fragile on a weak site Wi-Fi.
- **Decision:** Each screen asks for its data on a timer: unacknowledged alerts every 2 s, other data every 10–30 s. The last good answer stays on the device and is shown "as of HH:MM" when the station is unreachable (the read-only copy, ADR-016). The drone overlay keeps its WebSocket (ADR-007).
- **Consequences:** Up to 30 s old on non-alert panels; more small requests (negligible on a LAN). The 5 s alert budget (T-ALT-2) is held by the 2 s alert poll. Revisit if a site needs faster panels.

### ADR-025 — Fixed responsive layouts instead of resizable panels
- **Status:** Accepted (D68). Amends PRD F-UI-1, TRD T-UI-1.
- **Decision:** One fixed layout per page, adapting to laptop, tablet and phone.
- **Consequences:** No per-operator layouts; every operator and every training guide sees the same screen.

### ADR-026 — Plain map from the site's own geometry until the map source is chosen
- **Status:** Accepted (D69); since D72 it is the fallback when a site has no map pack. Amends TRD T-UI-3; defers T-UI-6 and PRD F-MAP-5 until TQ5.
- **Decision:** The map is SVG drawn from routes, zones, points, areas, GPS fixes and sightings, in the site's projected coordinates. No base map tiles and no DEM.
- **Consequences:** Fully offline with nothing to download. No terrain, rivers or roads under the trail. Georeferencing assumes flat ground at the site's height, so sightings in steep valleys carry a larger error radius. ADR-012 is now built (D72); this map remains the fallback.

### ADR-027 — One background process on the station
- **Status:** Accepted (D70). Amends ADR-003 and §1.2 (separate rules, jobs, notifier and sync containers).
- **Decision:** `tt-worker` runs rules, attention paging, SMS delivery, stalled-video marking, upload analysis, retention, camp links, webhooks and daily reports in turn, every 15 s by default. Events that can't wait are handled where they happen: drone hazard detections and finished zone checks raise their alert in the request or pipeline step that stores them. The worker writes a heartbeat; if it is missing for more than a minute the status line on every screen goes to level 4.
- **Consequences:** Simpler to run on one laptop. One slow step delays the others in that pass; time-based rules (thresholds in minutes) can be up to 15 s late.

### ADR-028 — Evidence pictures instead of continuous video segments
- **Status:** Accepted (D71). Amends TRD T-VID-5 and the "video segment ring buffer" in §1.2.
- **Decision:** Pictures around each alert are kept as evidence, content-addressed. Files uploaded after landing are kept for the site's raw-video retention. Live streams are not recorded continuously.
- **Consequences:** Much less disk on the station. There is no live video from before an alert, only the evidence pictures.

### ADR-029 — The trail list is reference data shipped with the software
- **Status:** Accepted (D73). Adds PRD F-UI-11, TRD T-UI-11; extends T-UI-6 to one map pack per trail.
- **Context:** Planning a trek should start from the trails organisers actually run, with the trail's map, without typing a route by hand. Organisers' sites can't be reached from a field station, have no common format and change without notice.
- **Decision:** A hand-checked list (`catalogue/trails.json`) ships with the server and changes only with a release. Each trail's points come from a named published source and only centre the map and size its offline pack. The path is never made up: a trail is linked to a route on the site's published map (from GPX or OpenStreetMap). Drone permission is shown as not checked for every trail. A trek stores only the organiser, trail and group size.
- **Consequences:** Works offline and needs no scraping or partner agreements. The list goes out of date and must be re-checked each season (date in the file). Trails without reliable points need a GPX track before their map can be made. Organisers are listed from public pages and are not partners.

### ADR-030 — Field station packaging: Docker Compose, Caddy with its own certificate authority, local backups
- **Status:** Accepted (4 Dec 2026). Builds TRD T-OPS-1, T-SEC-4, T-SEC-9; refines §7.2 and the reverse proxy in doc 1.
- **Context:** A station must install on an ordinary laptop in a control room, work with no internet, serve phones over HTTPS on the site Wi-Fi and come back after a power cut.
- **Decision:** One image holds the screens, the server, the background process and MediaMTX (MediaMTX starts the analysis runners itself, so they share the image). Docker Compose runs it with Postgres/PostGIS and **Caddy**, whose internal certificate authority issues the station's certificate with no internet; phones install that authority's certificate once from `http://<station>/station-ca.crt`. Passwords are random, in a root-only file. A systemd unit starts the station at boot; containers restart themselves. A daily local backup (database and evidence files) is kept until the cloud copy (sync) is in use. The image is built on the station from the source the installer is run from, until signed bundles exist (T-OPS-2).
- **Consequences:** One install command; the same containers can be tried on any laptop with Docker Desktop (`try.env`). Each phone needs a one-time certificate install. Building on the station needs internet once (packages and base images). The CI builds the image, starts it, checks HTTPS and scans the image.

### ADR-031 — Person detection on any laptop: D-FINE small in tiles on ONNX Runtime; installers for Linux, macOS and Windows
- **Status:** Accepted (4 Dec 2026). Records PRD D74; builds TRD T-AI-1, T-OPS-1, T-OPS-3; amends ADR-030 (Ubuntu only) and §5.5 of doc 5.
- **Context:** The founder will start on a 2019 MacBook Pro 16-inch and wants the station to run on any standard laptop or desktop, not one make. Live cloud processing doesn't fit trails with no signal. Tests on the founder's drone photos and a sample race video showed off-the-shelf D-FINE and RT-DETR finding most people only when the frame is cut into tiles, and D-FINE small running at about 1 frame a second on an ordinary processor.
- **Decision:** The detector interface gains a DETR-style ONNX format with tiling. The pilot model is D-FINE small (Apache-2.0), downloaded once, pinned by revision and checksum, 6 tiles at 1 fps on the processor. ONNX Runtime is in the image for x86 and ARM; with an NVIDIA GPU the image is built with ONNX Runtime's GPU build (`TT_ACCEL=cuda`) and runs at 5 fps. Remote execution providers are excluded so video stays on the station. One installer per system does the same steps (checks, disk encryption, random passwords, build and start, model, start at boot or sign-in, daily backup, firewall where needed): `install.sh` (Linux), `install-mac.sh`, `install-windows.ps1`.
- **Consequences:** Any laptop or desktop with Docker can be a station; no special hardware for the pilot. On a processor, one look a second suits walking people, but tracking fast or tiny people is harder, and about a fifth of the hardest-to-see people that a much larger model finds are missed; a GPU or a model trained on our footage closes this. A Mac can't lend its graphics chip to Docker. The model's training data terms are to be confirmed, so the release model will be our own. The Mac and Windows installers are rehearsed in CI on real macOS and Windows machines (dry run), but their full install is first proven on the founder's Mac (UAT I1c, I1d).

### ADR-032 — A checkpoint phone is set up by scanning a QR code
- **Status:** Accepted (5 Dec 2026). Records PRD D75; refines TRD T-ROLE-5 and T-SEC-3 (device token unchanged).
- **Context:** In the first Android test, typing the 43-character device code on a phone was the hardest step. A short code would be easy to guess; the token must stay long.
- **Decision:** The device token is also given as a setup link, `https://<station>/checkpoint.html#device=<token>`, drawn as a QR code: on the dashboard when a site lead adds a phone, and in the terminal by `trekker-station add-phone` (`tt-admin enrol-device --link-base`). The token sits after `#`, so the browser never sends it to the station or the proxy logs; the Checkpoint page saves it and removes it from the address bar and history. Typing the code, or pasting the link, still works.
- **Consequences:** Setting up a phone is one scan. A photo of the QR code is as good as the code itself, so it is shown once, like the code, and a lost phone is revoked as before (E-ID-5). The phone must trust the station's certificate first, or the link opens on a warning page.

### ADR-033 — Staff log in with a password; the code is kept for risky actions
- **Status:** Accepted (5 Dec 2026). Records PRD D76; changes TRD T-SEC-1 (login) and keeps T-ROLE-4 (step-up) as is.
- **Context:** The station runs on its own Wi-Fi, mostly offline. Asking for an authenticator code at every login confused the first users and slows the start of a shift, while the actions that really need protecting already ask for a fresh code.
- **Decision:** `POST /session/login` needs username and password; `totp` is optional. If a right code is given, the session also counts as stepped up. Risky actions (the `STEP_UP` set) still need a code within the last 10 minutes; alerts and incidents never do. `login_code_required` (env `TT_LOGIN_CODE_REQUIRED`) brings back the code at every login; then a login without it gets `401 code_required` and the screen shows the code box.
- **Consequences:** A stolen password alone opens the dashboard view and alert handling, but not settings, people, exports or erasure. Wrong passwords are throttled as before. Every staff member still sets up the authenticator app, for the risky actions.

### Still to build before a live site (not changed by these records)
- Signed update bundles delivered through sync or USB (TRD T-OPS-2); today `trekker-station update` installs from a folder you trust.
- A client certificate for field ↔ cloud sync (TRD T-SEC-3), if the cloud is used. Today each station uses a revocable token.
- MQTT for wearables (TRD T-DEV-1), once the wearable is chosen (O2).

---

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
| Map source (D72, TQ5 closed) | Base map URL or local file (`tt-admin map-pack --basemap-url`) | Sample terrain for the demo (`--sample`), labelled as made up |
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

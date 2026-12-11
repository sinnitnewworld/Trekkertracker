# Requirements traceability

Every requirement ID in the PRD, the TRD and the edge-case architecture, with what was built and the evidence. Checked on 4 Dec 2026, rechecked on 9 Dec 2026 (full QA after D74–D81), against the code on branch `ccr-0764290e-nwsxvq`.

Evidence names the automated test file (`apps/server/tests/…`) or the browser test (`e2e`, in `apps/web/e2e/run.mjs`) that proves it. *Built and tested* means an automated test exercises it; it does not mean it has been tried with real drones, radios or footage.

Where the build differed from a requirement and you accepted the difference, the requirement was amended by a decision (PRD D67–D73, architecture ADR-012 and ADR-024–028) and is judged against the amended text.

## Summary

| Status | Count |
|---|---|
| Built and tested | 268 |
| Partly built | 40 |
| Built; needs hardware or footage to prove | 17 |
| Not built | 12 |
| Deferred by decision | 0 |
| Phase 2 by plan | 6 |
| **Total** | **343** |

| Document | Built and tested | Partly built | Built; needs hardware or footage to prove | Not built | Deferred by decision | Phase 2 by plan |
|---|---|---|---|---|---|---|
| PRD | 82 | 12 | 7 | 1 | 0 | 4 |
| TRD | 135 | 16 | 10 | 5 | 0 | 2 |
| Edge cases | 51 | 12 | 0 | 6 | 0 | 0 |

## Open items

Everything not fully built, in one list, so nothing is hidden in the tables below.

### Not built (12)

- **F-DRN-13** Analysis of 360° recordings after landing (Avata 360) as extra coverage near the drone; coverage counted only : 360° analysis waits for TQ8 (.OSV conversion). Upload gives a clear message
- **T-DRN-6** **Tier 5 dock:** a connector interface (`DroneFleetConnector`) is defined now and implemented in P2.: DroneFleetConnector interface not written (Phase 2 docks)
- **T-TB-5** Group separation (A5) that matches people moving backwards suggests "Record a turn back?" to the operator and : Suggesting 'Record a turn back?' from group separation is not built (P1)
- **T-TD-5** **360° analysis (D65):** convert `.OSV` to equirectangular frames (TQ8), cut each sampled frame into 6–8 virtu: 360° analysis waits for TQ8
- **T-OPS-2** Signed updates are delivered through sync or a USB bundle. They **never apply during an active trek**. Each up: No signed updates
- **T-OPS-5** Cloud infrastructure is defined as code. It has separate staging and production environments, with daily backu: No infrastructure as code
- **E-PWR-2** UPS battery low: No UPS reading
- **E-HW-4** Overheating (sun, enclosed space): No temperature reading
- **E-VID-4** Pilot streams the wrong camera or points at the sky: No 'camera not facing the ground' warning
- **E-VID-5** Drone flies over a zone without the pilot pressing "start scan": Zone counted only when the pilot presses start scan; neither test drone gives live telemetry
- **E-MS-2** Field station moved to a different site: Moving a field station to another site is not built
- **E-REG-2** Person asks to have imagery of them deleted: No erasure-request workflow; retention deletes on schedule

### Partly built (40)

- **F-MAP-2** Split the route into zones automatically (by length) or by hand: Auto-split by length built (e2e 'map'). Drawing zones by hand only via the API, not on screen
- **F-MAP-4** Draw restricted areas and hazard areas: Restricted/hazard/allowed/populated areas from a KML or GeoJSON polygon file; no drawing on the map
- **F-TRK-3** Link a wearable to each Trekker ID at check-in and ingest its data through a **generic device adapter** (posit: generic-json adapter over HTTP, binding at check-in, last heard + battery (test_devices). MQTT and a vendor adapter wait for O2
- **F-DRN-14** Per-drone profiles for both test drones: flight time, weather limits, lens, regulatory class, FPV observer rul: Profiles for both drones shipped; values need confirming in V1–V7 field checks
- **F-AI-4** Detections A4, A5, A8: A4/A5/A8 rules built and tested (test_r4); A4 fall model built (D78, gdino-tiny, test_grounding; detection-check-2); no animal model chosen
- **F-AI-5** Detections A9, A10, A12: A9/A10/A12 rules built; A10 uses reference pictures; smoke tested and rejected (D78); no model chosen
- **F-AI-6** Project detections to map coordinates using telemetry and terrain: Telemetry and nadir placement built (georef); terrain is flat until a DEM is loaded (no DEM source yet)
- **F-ALT-6** Notify ground teams through: (a) a **radio script** shown to the operator (location, grid reference, landmark,: Radio script and SMS queue built; SMS provider not chosen (TQ1), logs instead of sending
- **F-OPS-2** Live weather forecast when online, cached for offline use; pilot enters conditions when offline (D57): Forecast adapter built and cached; real provider not chosen (TQ6), sample provider in demo
- **F-OPS-3** Battery level of each control point and camp kit shown, with a low-battery warning; power setup decided per si: Camp kit and control point battery shown; field station power is recorded as setup text, no live UPS reading
- **F-UI-2** **Map panel**: route, corridor, zones coloured by status, checkpoints, restricted areas, drones, detections, G: Map panel drawn from site geometry (SVG, no tiles): route, zones by status, checkpoints, areas, groups, sightings. No drone camera footprints
- **F-UI-9** Daily and per-trek reports (export PDF/CSV): Reports as CSV and printable page (print to PDF); no server-made PDF
- **T-SYNC-10** Sync is authenticated with a per-node certificate or token issued when the node is enrolled (§13).: Per-node token (revocable). No certificates
- **T-DRN-5** **Tier 4 thermal:** a second video source is linked to the same patrol (`has_thermal = true`) and runs the the: has_thermal on sources; thermal analysis needs a thermal model
- **T-AI-7** **Evaluation harness:** an offline script computes precision and recall per class on a labelled clip set, and : Labels export as CSV; the precision/recall script needs labelled footage
- **T-ALT-2** Detection-to-alert latency ≤ 5 s at the 95th percentile on the field station (PRD §11).: tt-admin benchmark measures analysis latency per frame; end-to-end ≤ 5 s p95 not measured on field hardware
- **T-DEV-1** Ingest over **HTTP POST** (field station and cloud) and **MQTT** (field station). Each adapter turns raw messa: HTTP POST built (test_devices). MQTT not built (waits for O2 gateway)
- **T-WX-3** `WeatherProvider` adapter (provider open: TQ6). When online, the cloud fetches forecasts for each site's area : Adapter and cache built; provider not chosen (TQ6)
- **T-PWR-1** Every node reports its power source and battery level (laptop/edge battery, UPS or power bank where readable).: Camp kits report battery; the field station's own power is setup text only
- **T-TD-1** Ship capability profiles for both drones (doc 12 §12.2): tier, video paths, telemetry, placement, camera type,: Profiles for both drones shipped; to be confirmed in V1–V7
- **T-UI-5** Map editor: draw or import GPX/KML/GeoJSON routes; auto-split zones by length; checkpoints; restricted polygon: Map page: import GPX/KML/GeoJSON, auto-split, points, checkpoints, areas from files, publish. No drawing; no per-segment width on screen
- **T-UI-8** Reports: per-trek and daily summaries (counts, alerts, incidents, zone coverage, billing count) exported as CS: CSV and printable page; no server PDF
- **T-UI-9** Remote view in the cloud: the same dashboard, read-only, showing synced data with a "data as of" banner.: Cloud serves the same screens with synced data; the read-only 'data as of' banner is shown on cached data, not a separate cloud mode
- **T-UI-10** Strings are kept in locale files: English first, ready for Kannada and Hindi (PRD §11).: Built for the phone screens (checkpoint, tracker, pilot): locale files with Kannada and Hindi, a language switch, bundled fonts, a CI check that every text is translated, e2e in both languages. The dashboard and the server's error messages are English; the translations need a native speaker's review
- **T-PRV-5** A record of processing activities is kept for compliance with the DPDP Act 2023 (data categories, purposes, re: Draft record of processing in docs/compliance; needs legal review
- **T-OPS-4** Health page: services, disk space, GPU, media server, MQTT, sync lag, clock offset. Warns when disk is above 8: Status banner + Station health (worker, disk, GPU, media server, drones, cloud, clock). No MQTT check (no MQTT)
- **T-OPS-6** Structured JSON logs and metrics (Prometheus format) on both field station and cloud. Field metrics sync as su: JSON logs and /metrics on both (test_observability); field metrics not synced as summaries
- **E-NET-4** Field LAN router fails: Phones queue scans offline (e2e); LAN redundancy is a hardware/installation item
- **E-PWR-1** Power cut on the field station: the station starts at boot and restarts itself; a UPS is a hardware item
- **E-HW-3** Field station laptop dies completely: install.sh on the spare, then restore the daily backup; not yet rehearsed on real hardware
- **E-GEO-3** SRT and video out of sync: SRT matched by time with clock offset; manual offset correction not on screen
- **E-AI-2** False negatives (people under trees): Rules rely on presence counts, not detections alone; the detector itself is not chosen yet
- **E-AI-3** Crowds (pilgrimage routes) cause tracker ID switches: Tracker built; untested on crowd footage
- **E-AI-7** Animal detected that's actually a person (or the reverse): Operator feedback labels; no model to test yet
- **E-ID-5** Checkpoint phone lost or broken with unsynced scans: Unsynced scans on a lost phone are lost; device token can be revoked (test_admin). Paper pack is the backup
- **E-DEV-3** Tracker App killed by phone OS / battery saver: Tracker App queues and resumes; OS battery-saver behaviour not testable here
- **E-SYN-5** Field station on an old schema version (N-2): Accepts schema N and N-1; N-2 refused with a message, no migration path
- **E-ALT-5** Incident is never closed: Open incidents carried in the shift handover; no reminder after N hours
- **E-ALT-6** SMS fails permanently (bad number, provider down): Retries with backoff; after 10 minutes the incident page says to use radio. No permanent-failure state
- **T-SEC-5** Field station disk is fully encrypted. Cloud storage is encrypted at rest. API keys are stored hashed.: the installer refuses an unencrypted disk; cloud storage encryption comes with T-OPS-5

### Built; needs hardware or footage to prove (17)

- **F-DRN-2** Ingest live video over RTMP/RTSP: RTMP/RTSP/SRT through MediaMTX; keys and auth hook built and tested; real stream from the drones not tested
- **F-DRN-11** **Live video through off-the-shelf relay apps** (screen broadcast or mirroring): field station accepts RTMP/RT: Relay-app path and window capture built; needs V2 check with real relay apps
- **F-AI-1** Live analysis of incoming video at a configurable frame rate: Live analysis pipeline built; the installers download D-FINE small (D74, pilot only); not yet proven on your own trail footage
- **F-AI-3** Detections A1, A2, A3, A6, A7, A11: Rules built and tested with scripted detections; people found by D-FINE small (D74), not yet measured on your own trail footage
- **F-MD-5** Camp kits running the field software, each covering assigned zones, with group handover (D55): Camp kit role and sync built and tested (test_r3); not run on real camp hardware
- **F-MD-6** LoRa data link and satellite status/SOS from camps (D56): LoRa serial adapter and satellite message set built; not proven with real radios
- **F-UI-3** **Live video panel** with AI overlays (boxes, labels, confidence): WebRTC video with AI boxes (e2e with the test feed); not with a real drone feed
- **T-DRN-2** **Tier 1 (video only):** RTMP/RTSP push to the field station media server, or file upload. The pilot or operat: Media server path built; needs real drone stream
- **T-VID-1** The media server accepts RTMP and RTSP. Each stream key maps to a `video_source`, so the pilot app pushes to `: Stream keys to video sources and auth hook built; MediaMTX not run here
- **T-AI-3** **Model families** (one or more implementations of each): `person` (RGB, A1), `person-thermal` (A12), `posture: Detector interface for every family; only test-marker loaded until models are chosen on footage
- **T-GEO-4** During pilot setup, accuracy is checked against surveyed ground markers. Results are recorded per drone.: Ground-marker accuracy check is a field step
- **T-MD-7** LoRa link: a compact message set (roll call, scan batch, group status, turn back, alert summary, incident summ: LoRa message set and serial adapter; needs real radios
- **T-MD-8** Satellite: a status summary every N hours (counts only) and an incident summary only after a human escalation.: Satellite summaries; needs a real device and plan
- **T-TD-2** **Live relay without a custom app (D63):** the media server accepts RTMP, RTSP and SRT, and the field station : Relay without custom app: needs V2 with real apps
- **T-TD-11** Fallback: if testing (V2) finds no relay app that works with a drone app, a custom relay app is scoped then. N: Only if V2 finds no relay app: decided after field test
- **T-TD-9** The device checks V1–V7 (doc 12 §12.7) are run and their results recorded before build step 6; profiles and li: V1–V7 device checks are field steps
- **T-UI-4** Video arrives over WebRTC from the media server. The overlay is drawn on a canvas and matched to the video by : WebRTC with canvas overlay (e2e with test feed); latency on real feed not measured

### Deferred by decision (0)


### Phase 2 by plan (6)

- **F-REG-4** Connectors for specific booking platforms (to be named): Phase 2: platform connectors not named yet
- **F-DRN-6** Android companion app using DJI Mobile SDK for Tier 3 drones (telemetry, video, waypoint patrols): Phase 2 (D64)
- **F-DRN-8** Drone speaker / spotlight control where hardware supports it: Phase 2
- **F-DRN-9** Enterprise and dock integrations (e.g. DJI Cloud API / FlightHub, Skydio): Phase 2
- **T-DRN-4** **Tier 3 (SDK, Phase 2, D64):** the Pilot Companion streams video and telemetry at ≥ 5 Hz to the field station: Phase 2 (D64)
- **T-PAT-5** **Autonomous mode (Tier 3, Phase 2, D64):** turns the next N zones into a waypoint mission for the Pilot Compa: Phase 2 (D64)

## PRD (docs/PRD.md)

| ID | Requirement | Status | Evidence or note |
|---|---|---|---|
| F-MAP-1 | Draw or import a route (GPX/KML/GeoJSON) and set a corridor width | Built and tested | Map page: import GPX/KML/GeoJSON, path width (MapSetup.tsx; test_config_api gpx/kml; e2e 'map') |
| F-MAP-2 | Split the route into zones automatically (by length) or by hand | Partly built | Auto-split by length built (e2e 'map'). Drawing zones by hand only via the API, not on screen |
| F-MAP-3 | Place checkpoints with expected travel times between them | Built and tested | Checkpoints with expected minutes and tolerance placed by distance along the route (Map page, e2e) |
| F-MAP-4 | Draw restricted areas and hazard areas | Partly built | Restricted/hazard/allowed/populated areas from a KML or GeoJSON polygon file; no drawing on the map |
| F-MAP-5 | Download map tiles and terrain for offline use (as D72) | Built and tested | Map pack made on the station, served offline (test_map_pack, e2e). Real Copernicus download checked; the real Protomaps download could not be tried from the build environment (host blocked), so try it once on the station |
| F-MAP-6 | Store reference imagery per zone for change detection (A10) | Built and tested | Zone reference pictures (Setup page; test_r4) |
| F-MAP-7 | Support multiple routes per site | Built and tested | Several routes per site sharing zones (demo: Ridge trail + Valley trail; test_config_api) |
| F-MAP-8 | Support multiple sites, each with its own routes, staff, drones and field station (D14) | Built and tested | Sites, staff, drones per site; site scoping tests (test_roles, test_security) |
| F-REG-1 | **Booking API**: authenticated REST endpoint and webhook that booking platforms push registrations to, with a  | Built and tested | Booking API with idempotency, webhooks (test_booking_checkin, test_partner_ops) |
| F-REG-2 | Reject any field that looks like personal data (name, phone, email, ID numbers) | Built and tested | PII screen on booking_ref/labels; unknown fields refused (test_booking_checkin) |
| F-REG-3 | CSV upload as a fallback for partners not yet on the API | Built and tested | CSV import, dry run first (Setup page; test_r4; e2e) |
| F-REG-4 | Connectors for specific booking platforms (to be named) | Phase 2 by plan | Phase 2: platform connectors not named yet |
| F-REG-5 | Generate anonymous Trekker IDs and Group IDs at check-in | Built and tested | Anonymous T-/G- codes at check-in (test_booking_checkin) |
| F-REG-6 | Print or display QR codes for wristbands; register NFC tags | Built and tested | QR on screen and in paper pack, NFC tap on Android Chrome (CodeField, paper_pack) |
| F-REG-7 | Count trekkers per trek per operator for **per-trekker billing** (D17) | Built and tested | Billing count per trek per company (test_rules trek close, reports) |
| F-TRK-1 | QR/NFC scan at checkpoints from a phone or tablet, working offline | Built and tested | Checkpoint App offline outbox (e2e offline scans) |
| F-TRK-2 | Optional lightweight GPS sharing for trekkers or group leaders (installable web app; no account, no personal d | Built and tested | Tracker App (e2e tracker) |
| F-TRK-3 | Link a wearable to each Trekker ID at check-in and ingest its data through a **generic device adapter** (posit | Partly built | generic-json adapter over HTTP, binding at check-in, last heard + battery (test_devices). MQTT and a vendor adapter wait for O2 |
| F-TRK-4 | Compute each trekker's or group's expected position and arrival window | Built and tested | Expected presence and arrival windows (test_rules) |
| F-TRK-5 | Flag overdue at checkpoint, no GPS update, off-corridor GPS | Built and tested | Overdue, no GPS, off-corridor rules (test_rules) |
| F-TRK-6 | Reconcile counts: registered vs checked in vs seen vs checked out | Built and tested | Counts reconciled at trek close; reports (test_rules, test_r2) |
| F-DRN-1 | Register drones with a capability profile (Section 8) | Built and tested | Drones with capability profiles (Drones page; test_aerial) |
| F-DRN-2 | Ingest live video over RTMP/RTSP | Built; needs hardware or footage to prove | RTMP/RTSP/SRT through MediaMTX; keys and auth hook built and tested; real stream from the drones not tested |
| F-DRN-3 | Upload recorded video/images and flight logs for periodic analysis | Built and tested | Uploads with SRT sidecars analysed in a queue (test_aerial) |
| F-DRN-4 | Patrol planner: zone order, interval (e.g. every 3–5 min), altitude, camera angle, scan duration | Built and tested | Patrol planner (test_aerial) |
| F-DRN-5 | Assisted mode: next-zone instructions and coverage tracking for the pilot | Built and tested | Pilot page next zone and coverage (e2e pilot) |
| F-DRN-6 | Android companion app using DJI Mobile SDK for Tier 3 drones (telemetry, video, waypoint patrols) | Phase 2 by plan | Phase 2 (D64) |
| F-DRN-7 | Battery and flight-time planning per patrol | Built and tested | Battery planning with cold factor (test_r4; e2e pilot) |
| F-DRN-8 | Drone speaker / spotlight control where hardware supports it | Phase 2 by plan | Phase 2 |
| F-DRN-9 | Enterprise and dock integrations (e.g. DJI Cloud API / FlightHub, Skydio) | Phase 2 by plan | Phase 2 |
| F-DRN-10 | Multiple drones on one site | Built and tested | Several drones, planner splits zones (test_r2) |
| F-DRN-11 | **Live video through off-the-shelf relay apps** (screen broadcast or mirroring): field station accepts RTMP/RT | Built; needs hardware or footage to prove | Relay-app path and window capture built; needs V2 check with real relay apps |
| F-DRN-12 | Approximate placement of detections at the instructed patrol point for drones without live location data (D63) | Built and tested | Instruction-anchored placement (test_aerial georef) |
| F-DRN-13 | Analysis of 360° recordings after landing (Avata 360) as extra coverage near the drone; coverage counted only  | Not built | 360° analysis waits for TQ8 (.OSV conversion). Upload gives a clear message |
| F-DRN-14 | Per-drone profiles for both test drones: flight time, weather limits, lens, regulatory class, FPV observer rul | Partly built | Profiles for both drones shipped; values need confirming in V1–V7 field checks |
| F-DRN-15 | **Pilot web page**: next patrol instruction, Start scan and I'm elsewhere, on any phone, tablet or laptop; the | Built and tested | Pilot web page (e2e pilot) |
| F-AI-1 | Live analysis of incoming video at a configurable frame rate | Built; checked on one real clip | D-FINE small checked on the owner's sample clip (a road race, not a trek): clear people found, double boxes fixed ([detection check 1](detection-check-1.md)); still to prove on trek footage |
| F-AI-2 | Periodic analysis of uploaded clips and images, queued | Built and tested | Queued upload analysis (test_aerial) |
| F-AI-3 | Detections A1, A2, A3, A6, A7, A11 | Built; needs hardware or footage to prove | Rules built and tested with scripted detections; people found by D-FINE small (D74), not yet measured on your own trail footage |
| F-AI-4 | Detections A4, A5, A8 | Partly built | A4/A5/A8 rules built and tested (test_r4); A4 fall model built and checked on photos (D78, test_grounding, detection-check-2); no animal model chosen |
| F-AI-5 | Detections A9, A10, A12 | Partly built | A9/A10/A12 rules built; A10 uses reference pictures; smoke tested and rejected (D78, detection-check-2); no model chosen |
| F-AI-6 | Project detections to map coordinates using telemetry and terrain | Partly built | Telemetry and nadir placement built (georef); terrain is flat until a DEM is loaded (no DEM source yet) |
| F-AI-7 | Each observation stores class, confidence, location, timestamp, evidence frame and model version | Built and tested | Observation stores class, confidence, location, time, evidence, model id and version (test_aerial) |
| F-AI-8 | Run on a local field machine without internet (Section 10) | Built and tested | Runs on the field station without internet |
| F-AI-9 | Operators can mark detections as correct/incorrect to build an evaluation set | Built and tested | Right/Wrong/Not sure feedback (e2e; test_r4) |
| F-ALT-1 | Alert rules with thresholds per site (e.g. off-route distance, stationary minutes) | Built and tested | Rule thresholds per site in config (test_rules) |
| F-ALT-2 | Each alert shows location, evidence clip or frame, confidence, related trek or group | Built and tested | Alert card with location, evidence, confidence, group (e2e) |
| F-ALT-3 | Operator actions: dismiss (with reason), request closer drone inspection, escalate to incident | Built and tested | Dismiss with reason, re-inspect, escalate (e2e) |
| F-ALT-4 | **No escalation to ground or rescue teams without an operator's confirmation** | Built and tested | Notifications only for incidents (test_incidents) |
| F-ALT-5 | Incident lifecycle: Open → Team notified → Team en route → On scene → Resolved / False alarm | Built and tested | Incident lifecycle (test_incidents; e2e) |
| F-ALT-6 | Notify ground teams through: (a) a **radio script** shown to the operator (location, grid reference, landmark, | Partly built | Radio script and SMS queue built; SMS provider not chosen (TQ1), logs instead of sending |
| F-ALT-7 | Automatic re-inspection request: when an alert fires, the patrol planner puts that zone next | Built and tested | Auto re-inspection (test_r4) |
| F-ALT-8 | Alert de-duplication so the same person does not create repeated alerts | Built and tested | Dedup keys (test_rules) |
| F-EDGE-1 | Supervisor override to check in more people than booked; extras tracked and flagged for billing reconciliation | Built and tested | Supervisor override (e2e; test_booking_checkin) |
| F-EDGE-2 | Guide can split a group in the Checkpoint App; sub-group linked to parent with its own expected position (D29) | Built and tested | Split and join (e2e) |
| F-EDGE-3 | Allowed areas drawn on the map, each with a time limit; inside them no off-route alert, but a stationary alert | Built and tested | Allowed areas with time limit (test_rules) |
| F-EDGE-4 | Trek close is blocked while any trekker is unaccounted for or any incident is open (D31) | Built and tested | Trek close blocked (e2e; test_rules) |
| F-EDGE-5 | Unacknowledged high-severity alerts: escalating sound, full-screen banner, then a page to a backup staff membe | Built and tested | Sound, banner, page backup (test_operations; e2e) |
| F-EDGE-6 | Required shift handover screen, acknowledged by the incoming operator (D33) | Built and tested | Shift handover (e2e) |
| F-EDGE-7 | Site-wide no-fly flag with reason; zones show "aerial unavailable" (D34) | Built and tested | No-fly flag (e2e; test_operations) |
| F-EDGE-8 | Trek start blocked if the field station clock is off by more than 60 s (D35) | Built and tested | Clock check blocks trek start (test_operations) |
| F-EDGE-9 | Count-mismatch warning when the drone sees fewer people than expected in a zone (D36) | Built and tested | Count mismatch warning (test_operations) |
| F-EDGE-10 | Backup for total field station failure: printable paper pack, read-only phone/tablet copy, spare station resto | Built and tested | Paper pack, read-only replica, cached last view (e2e paper pack; test_sync) |
| F-EDGE-11 | Provisional registration at check-in when the booking hasn't reached the field station, matched on sync (D38) | Built and tested | Provisional registration (test_booking_checkin) |
| F-SITE-1 | Zones are drawn per site; routes list the zones they pass through, in order. Expected presence per zone sums e | Built and tested | Zones per site, ordered per route (test_config_api) |
| F-SITE-2 | Site setting: closed or open trail (D41) | Built and tested | Closed or open trail (test_r2) |
| F-SITE-3 | Populated areas on the map; people inside are not counted and raise no off-route or stationary alerts (D42) | Built and tested | Populated areas excluded (test_rules) |
| F-SITE-4 | Staff (guide, porter, cook, handler) added to groups at check-in with role and wristband; counted, not billed  | Built and tested | Staff in groups, not billed (e2e check-in) |
| F-SITE-5 | Wildlife alerts only for a fixed list of dangerous animals; other animals ignored (D44) | Built and tested | Dangerous wildlife list (Setup page; test_r4) |
| F-SITE-6 | Per-company view: own bookings, groups, progress and incident notices only (D45) | Built and tested | Company view (e2e company) |
| F-SITE-7 | Incident notice to the company after escalation, in its view and by webhook, without evidence (D46) | Built and tested | Incident notice to company, no evidence (test_r2) |
| F-SITE-8 | Routes with several entry and exit points and an optional turnaround point (D47) | Built and tested | Several entries/exits, turnaround (test_config_api) |
| F-SITE-9 | On-site registration as a normal check-in flow; import adapters for permit portals per site (D48) | Built and tested | On-site registration; permit portal import (test_r4) |
| F-SITE-10 | Billing payer for trekkers without a company set per site (D49) | Built and tested | Billing policy per site (test_r2) |
| F-SITE-11 | Group codes (G-12) are generated by the system and unique per trek; a company's own label is kept only as a no | Built and tested | System group codes unique per trek (test_booking_checkin) |
| F-SITE-12 | Site onboarding requires a valid drone permission (D50) | Built and tested | Site can't go live without a valid permission to fly (Admin; test_admin) |
| F-MD-1 | Turn back action with reason, escort and exit; operator approval without escort (D51) | Built and tested | Turn back with escort/approval (e2e) |
| F-MD-2 | Unwell or injured turn-backs raise an alert (D52) | Built and tested | Unwell/injured raises alert (test_rules) |
| F-MD-3 | Multi-day itinerary of stages and camps, per group, shiftable for delays (D54) | Built and tested | Stages, shift for delays (e2e camps) |
| F-MD-4 | Camp roll calls on arrival and departure; missed roll call = overdue (D54) | Built and tested | Roll calls (e2e) |
| F-MD-5 | Camp kits running the field software, each covering assigned zones, with group handover (D55) | Built; needs hardware or footage to prove | Camp kit role and sync built and tested (test_r3); not run on real camp hardware |
| F-MD-6 | LoRa data link and satellite status/SOS from camps (D56) | Built; needs hardware or footage to prove | LoRa serial adapter and satellite message set built; not proven with real radios |
| F-MD-7 | Night: aerial checks marked unreliable after dark without a thermal camera | Built and tested | Night marks aerial unreliable without thermal (test_r3) |
| F-OPS-1 | Weather limits (rain, wind, temperature) stored per drone; patrol blocked outside limits; cold shortens batter | Built and tested | Weather limits per drone block patrols (e2e pilot) |
| F-OPS-2 | Live weather forecast when online, cached for offline use; pilot enters conditions when offline (D57) | Partly built | Forecast adapter built and cached; real provider not chosen (TQ6), sample provider in demo |
| F-OPS-3 | Battery level of each control point and camp kit shown, with a low-battery warning; power setup decided per si | Partly built | Camp kit and control point battery shown; field station power is recorded as setup text, no live UPS reading |
| F-OPS-4 | Outside agency contacts per site; after escalation, a handover summary and a record of who was told and when ( | Built and tested | Agencies (Setup page), handover summary (e2e incident) |
| F-OPS-5 | Bookings say whether minors are present; partner confirms parental consent; shortest evidence retention for th | Built and tested | Minors flag, consent, shorter evidence retention (test_partner_ops) |
| F-ROLE-1 | Roles and scopes as in architecture doc 11, enforced in the data layer | Built and tested | Roles and scopes per request (test_roles, test_security) |
| F-ROLE-2 | Company guides can act only on their own company's groups | Built and tested | Company guides limited to own groups (test_booking_checkin) |
| F-ROLE-3 | Authority view: zone counts, escalated incidents, hazards, wildlife, restricted-area events, reports | Built and tested | Authority view (e2e) |
| F-ROLE-4 | Step-up second-factor check for configuration, users, keys, retention and evidence exports; never for escalati | Built and tested | Step-up for settings, people, keys, retention, exports (test_admin; e2e) |
| F-ROLE-5 | Guide PIN sessions on shared Checkpoint phones | Built and tested | Guide PIN on shared phones (e2e) |
| F-ROLE-6 | Evidence export: request, approval and execution by different roles, with chain of custody | Built and tested | Evidence export workflow (test_r2) |
| F-ROLE-7 | Break-glass access for support, time-limited and visible | Built and tested | Break-glass (e2e) |
| F-UI-1 | Single all-in-one screen with configurable, resizable panels; layout saved per site | Built and tested | Fixed layout per page that adapts to laptop, tablet and phone, as amended by D68 (e2e layouts) |
| F-UI-2 | **Map panel**: route, corridor, zones coloured by status, checkpoints, restricted areas, drones, detections, G | Partly built | Map panel drawn from site geometry (SVG, no tiles): route, zones by status, checkpoints, areas, groups, sightings. No drone camera footprints |
| F-UI-3 | **Live video panel** with AI overlays (boxes, labels, confidence) | Built; needs hardware or footage to prove | WebRTC video with AI boxes (e2e with the test feed); not with a real drone feed |
| F-UI-4 | **Zone status panel**: per zone, people seen, last confirmed time, status (Clear / Warning / No confirmation) | Built and tested | Zone status (e2e) |
| F-UI-5 | **Trek and group panel**: expected vs actual, overdue, counts | Built and tested | Treks and groups (e2e) |
| F-UI-6 | **Alerts and incidents panel** with the actions in 9.6 | Built and tested | Alerts and incidents (e2e) |
| F-UI-7 | **Drone panel**: connection, battery, mode, current patrol | Built and tested | Drones page (e2e) |
| F-UI-8 | Sync status indicator (online / offline / items waiting to sync) | Built and tested | Sync chip and status banner |
| F-UI-9 | Daily and per-trek reports (export PDF/CSV) | Partly built | Reports as CSV and printable page (print to PDF); no server-made PDF |
| F-UI-10 | Works on a laptop in the control room; usable on a tablet in the field | Built and tested | Laptop, tablet and phone layouts checked (e2e, no sideways scroll) |
| F-UI-11 | Plan a trek from the trail list: organiser, trail, group size, date and time; trail facts and map (D73) | Built and tested | Plan card on the Treks page (test_map_pack: catalogue and planning; e2e: plan from the trail list) |

## TRD (docs/TRD.md)

| ID | Requirement | Status | Evidence or note |
|---|---|---|---|
| T-SYNC-1 | Every write on the field station also writes an `outbox` row in the same transaction, recording the entity typ | Built and tested | Outbox captured in the same transaction (test_sync) |
| T-SYNC-2 | **Push.** When the cloud is reachable, the field station sends outbox batches to `POST /sync/v1/push` (up to 1 | Built and tested | Push in batches (test_sync) |
| T-SYNC-3 | **Pull.** The field station calls `GET /sync/v1/pull?site_id&cursor` to receive configuration versions, regist | Built and tested | Pull by cursor (test_sync) |
| T-SYNC-4 | **Conflict rules.** (a) Append-only tables never conflict. (b) Configuration is versioned and the newest versi | Built and tested | Conflict rules: append-only, last writer wins, status only forward (test_sync) |
| T-SYNC-5 | Ordering uses a **hybrid logical clock**. The field station also records its offset from the device clock, pho | Built and tested | Hybrid logical clock, clock offset recorded (test_sync) |
| T-SYNC-6 | Evidence files upload separately (resumable, chunked) with lower priority than event data. | Built and tested | Resumable evidence upload by hash (test_sync) |
| T-SYNC-7 | **Pre-trek readiness check.** Before a trek starts, the dashboard shows whether its registrations, configurati | Built and tested | Pre-trek readiness (e2e treks) |
| T-SYNC-8 | The dashboard shows the sync state (online / offline / N items queued / oldest unsent age) (F-UI-8). | Built and tested | Sync state in the header and banner |
| T-SYNC-9 | **Checkpoint App and Tracker App** keep their own IndexedDB outbox and use the same protocol. They push to the | Built and tested | Checkpoint and Tracker outboxes (e2e offline) |
| T-SYNC-10 | Sync is authenticated with a per-node certificate or token issued when the node is enrolled (§13). | Partly built | Per-node token (revocable). No certificates |
| T-DRN-1 | Features are turned on by capability, not by drone model. Map placement of detections (A2, A7, A10) needs `tel | Built and tested | Features by capability profile (test_aerial) |
| T-DRN-2 | **Tier 1 (video only):** RTMP/RTSP push to the field station media server, or file upload. The pilot or operat | Built; needs hardware or footage to prove | Media server path built; needs real drone stream |
| T-DRN-3 | **Tier 2 (video + telemetry):** read telemetry from (a) sidecar `.SRT` subtitle files that many DJI models rec | Built and tested | SRT sidecar telemetry (test_aerial) |
| T-DRN-4 | **Tier 3 (SDK, Phase 2, D64):** the Pilot Companion streams video and telemetry at ≥ 5 Hz to the field station | Phase 2 by plan | Phase 2 (D64) |
| T-DRN-5 | **Tier 4 thermal:** a second video source is linked to the same patrol (`has_thermal = true`) and runs the the | Partly built | has_thermal on sources; thermal analysis needs a thermal model |
| T-DRN-6 | **Tier 5 dock:** a connector interface (`DroneFleetConnector`) is defined now and implemented in P2. | Not built | DroneFleetConnector interface not written (Phase 2 docks) |
| T-DRN-7 | No patrol can start unless the drone's registration, the pilot's certificate and the site's area permission ar | Built and tested | Patrol refused without registration, certificate, permission (test_aerial) |
| T-DRN-8 | Multiple drones per site: each patrol is independent, and the planner assigns zones without overlap. | Built and tested | Several drones (test_r2) |
| T-VID-1 | The media server accepts RTMP and RTSP. Each stream key maps to a `video_source`, so the pilot app pushes to ` | Built; needs hardware or footage to prove | Stream keys to video sources and auth hook built; MediaMTX not run here |
| T-VID-2 | The pipeline decodes and samples frames at a configurable rate (default 1 fps for live on a laptop processor a | Built and tested | Frame sampling at a set rate (test_aerial) |
| T-VID-3 | Frames go to the detector in batches. If the hardware can't keep up, the pipeline **drops frames rather than l | Built and tested | Newest frame only for live sources (frames.py) |
| T-VID-4 | AI results go back to the dashboard over WebSocket as overlay data (boxes, labels, confidence, track ids) tied | Built and tested | Overlay over WebSocket (aerial.py; e2e drones page) |
| T-VID-5 | (Amended by D71, then D80) Live video recorded in one-minute pieces, deleted after retention. Clips around alerts (default −10 s/+20 s) are saved as eviden | Built and tested | Evidence pictures around alerts; uploaded files kept for raw-video retention. As amended by D71 |
| T-VID-6 | Periodic analysis: uploaded clips, images and their sidecar files are queued as jobs, and results enter the sa | Built and tested | Upload queue (test_aerial) |
| T-VID-7 | **Second look (D80):** re-analyses the recording of each scan and every 3 min; one verdict | Built and tested; speed on a Mac untested | second_look.py, vision.py `second-look`; test_second_look |
| T-VID-8 | **Search detail (D81):** recordings and uploads analysed at their own size, in smaller tiles | Built and tested; speed on a Mac untested | search.py, detector.py `tile_px`; test_search |
| T-AI-1 | Models are loaded from a **model registry** manifest (id, version, ONNX file, input size, classes, licence, sh | Built and tested | Model registry manifest, YOLO- and DETR-style formats, tiling, pinned model install, no remote providers (detector.py, models.py; test_aerial, test_detr; CI installs D-FINE small in the station and runs the benchmark) |
| T-AI-2 | The release build fails if any loaded model's `licence` is not on an approved list. **Approved list (D39): Apa | Built and tested | Release refuses non-permissive licences (test_aerial) |
| T-AI-3 | **Model families** (one or more implementations of each): `person` (RGB, A1), `person-thermal` (A12), `posture | Built; needs hardware or footage to prove | Detector interface for every family; only test-marker loaded until models are chosen on footage |
| T-AI-4 | **Tracking and confirmation (D79):** a tracker that takes away the camera's movement; one frame never counts | Built and tested | tracker.py, pipeline.py; test_trust, test_aerial; measured on 11 drone clips (detection-check-3) |
| T-AI-4b | **Different people (D82):** "about N different people tracked, at least M seen together"; duplicate and stone boxes dropped; a person lost for a few seconds keeps their id | Built and tested; measured on 8 trek videos and one unseen montage | tracker.py, checks.py, uploads.py, second_look.py, review.py, App.tsx (pilot), Review.tsx; test_trust, test_second_look, test_search (detection-check-4) |
| T-AI-5 | Every observation records `model_id`, `model_version` and confidence (F-AI-7). | Built and tested | model_id, version, confidence on each observation |
| T-AI-6 | **Feedback:** operators can mark an observation correct or incorrect. Those labels and evidence frames are exp | Built and tested | Feedback labels (test_r4) |
| T-AI-6a | **Review queue (D80):** snapshots to confirm; "Not a person" recounts | Built and tested | api/review.py, dashboard Review page; test_second_look, e2e "review page" |
| T-AI-6b | **Controlled retraining (D80):** export answers, compare models, never auto-switch | Built and tested on test data | learning.py, cli.py; test_second_look |
| T-AI-6c | **Look here and marks (D81):** weak sightings with movement, a second opinion from close-ups, half-speed replay, Person here raises an alert, a drawn box becomes a missed-person training example | Built and tested (synthetic movement and video; stand-in models) | search.py, review.py, learning.py, Review.tsx; test_search, e2e review |
| T-AI-6d | **Uploads replay and aerial training kit (D81):** the drone's own recordings get the replay, places and marks; a kit trains an aerial person model and `model add` registers it without switching | Built and tested: uploads replay (server test, e2e with stand-in video); kit run end to end on CPU with made-up pictures, never on a GPU or HERIDAL | uploads.py, review.py, learning.py, models.py, cli.py, Review.tsx, tools/training; test_search, test_detr, e2e review |
| T-AI-7 | **Evaluation harness:** an offline script computes precision and recall per class on a labelled clip set, and  | Partly built | Labels export as CSV; the precision/recall script needs labelled footage |
| T-AI-8 | No face detection, face crops or re-identification embeddings are computed or stored. | Built and tested | No face detection or embeddings anywhere (code review) |
| T-GEO-1 | For each detection with telemetry: take the bottom-centre pixel of the box, cast a ray using the camera intrin | Built and tested | Ray cast with lens profile (georef; test_aerial) |
| T-GEO-2 | If yaw or gimbal angles are missing, fall back to a **nadir assumption** (camera pointing straight down) with  | Built and tested | Nadir fallback (georef) |
| T-GEO-3 | Each observation stores an estimated error radius. Off-route (A2) and restricted-zone (A7) alerts fire only wh | Built and tested | Error radius used by rules (test_rules) |
| T-GEO-4 | During pilot setup, accuracy is checked against surveyed ground markers. Results are recorded per drone. | Built; needs hardware or footage to prove | Ground-marker accuracy check is a field step |
| T-PAT-1 | Keeps a priority queue of zones. Priority = staleness (time since last check ÷ interval) + boost for zones wit | Built and tested | Priority by staleness (test_aerial) |
| T-PAT-2 | **Assisted mode:** shows the next instruction: zone, target point, altitude, camera angle, scan duration, and  | Built and tested | Assisted mode on the pilot page (e2e) |
| T-PAT-3 | When an alert opens, its zone jumps to the front of the queue automatically (re-inspection, F-ALT-7). This is  | Built and tested | Alert zone first (test_r4) |
| T-PAT-4 | **Battery planning:** estimates flight time per instruction from distance and scan time, and warns when remain | Built and tested | Battery planning (test_r4) |
| T-PAT-5 | **Autonomous mode (Tier 3, Phase 2, D64):** turns the next N zones into a waypoint mission for the Pilot Compa | Phase 2 by plan | Phase 2 (D64) |
| T-ALT-1 | Rules emit *candidates*. A candidate whose `dedup_key` (rule + subject, or rule + 30 m grid cell + zone) match | Built and tested | Candidates and dedup (test_rules) |
| T-ALT-2 | Detection-to-alert latency ≤ 5 s at the 95th percentile on the field station (PRD §11). | Partly built | tt-admin benchmark measures analysis latency per frame; end-to-end ≤ 5 s p95 not measured on field hardware |
| T-ALT-3 | An alert carries its location, the zone, the related trek or group where known, confidence and at least one ev | Built and tested | Alert carries location, zone, group, evidence (e2e) |
| T-ALT-4 | Operator actions are `ack`, `dismiss` (reason required), `reinspect` and `escalate`. Each is recorded in `aler | Built and tested | ack, dismiss, reinspect, escalate (e2e) |
| T-ALT-5 | The notification service **only accepts work for an `incident`**. An incident can only be created by a logged- | Built and tested | Notifications only for incidents (test_incidents) |
| T-REG-1 | The schema is **closed** (`additionalProperties: false`). An unknown field is rejected with `422`, never silen | Built and tested | Closed schema, unknown fields refused (test_booking_checkin) |
| T-REG-2 | **Personal-data screen:** `booking_ref` and `label` are rejected if they match patterns for phone numbers, ema | Built and tested | PII screen (test_booking_checkin) |
| T-REG-3 | Rate limit per API key. All requests logged without bodies. | Built and tested | Rate limit per key; logs have no bodies (test_security; observability.py) |
| T-REG-4 | The CSV fallback uses the same schema and validator (F-REG-3). | Built and tested | CSV uses the same validator (test_r4) |
| T-REG-5 | Registrations flow to the field station by sync pull (T-SYNC-3). The readiness check (T-SYNC-7) flags treks wh | Built and tested | Registrations reach the station by pull; readiness shows bookings (test_sync) |
| T-REG-6 | **Billing:** `billing_count` is the number of distinct `trekker`s with role `trekker` (staff excluded, D43) an | Built and tested | Billing count (test_rules) |
| T-ID-1 | At check-in, the Checkpoint App creates `trekker` rows (and groups, if they weren't supplied) for a registrati | Built and tested | Trekker rows at check-in (test_booking_checkin) |
| T-ID-2 | QR credentials carry only a random token (no meaning, no personal data), encoded as `TT1:<site>:<token>`. NFC  | Built and tested | Random tokens only (CheckIn.tsx newWristbandCode) |
| T-ID-3 | Scans are validated offline against the local credential list and recorded as a `scan_event`. Duplicate scans  | Built and tested | Offline validation on the phone, server re-checks (e2e) |
| T-ID-4 | Supports printing QR wristband sheets and showing a QR on screen. | Built and tested | QR in paper pack and on screen |
| T-ID-5 | Check-out (`check_out` at any exit, D47) closes the trekker's trek. It unbinds the device (`unbound_at`) and r | Built and tested | Check-out ends wristband and unbinds trackers (test_booking_checkin, test_devices) |
| T-DEV-1 | Ingest over **HTTP POST** (field station and cloud) and **MQTT** (field station). Each adapter turns raw messa | Partly built | HTTP POST built (test_devices). MQTT not built (waits for O2 gateway) |
| T-DEV-2 | Binding happens at check-in by scanning the device's code or entering its id. Readings from an unbound device  | Built and tested | Binding at check-in; unbound readings kept 24 h (test_devices) |
| T-DEV-3 | Ships with the `tracker-app` adapter (C5) and a documented `generic-json` adapter. A vendor-specific adapter i | Built and tested | tracker-app and generic-json adapters (test_devices; doc 04 §4.3) |
| T-DEV-4 | The dashboard shows each device's last-seen time and battery. | Built and tested | Last heard and battery on the Treks page (test_devices) |
| T-TRK-1 | **Tracker App:** no account and no personal fields. A session is created by scanning any group member's wristb | Built and tested | Tracker App without account (e2e) |
| T-EDGE-1 | Check-in beyond `participant_count` needs a supervisor credential (a staff user with the `supervisor` permissi | Built and tested | Supervisor credential (e2e) |
| T-EDGE-2 | Group split: the Checkpoint App picks trekkers into a new `trek_group` with `parent_group_id`. The expected-pr | Built and tested | Group split (e2e) |
| T-EDGE-3 | `restricted_area.kind = allowed` suppresses A2 for points inside it. A3 still applies, with `max_dwell_min` as | Built and tested | Allowed areas (test_rules) |
| T-EDGE-4 | Trek close is refused while any trekker is not `checked_out`/`closed_manual` or any incident is open. Manual c | Built and tested | Trek close refused (e2e) |
| T-EDGE-5 | Attention escalation for unacknowledged high-severity alerts: sound at T+0, louder sound and full-screen banne | Built and tested | Attention escalation (test_operations) |
| T-EDGE-6 | Handover: a "take over shift" action shows open alerts, open incidents, stale zones, unsynced devices and queu | Built and tested | Handover (e2e) |
| T-EDGE-7 | Site no-fly flag (reason, set by, from, until). While set, zone status is `aerial_unavailable`, patrol start i | Built and tested | No-fly (e2e) |
| T-EDGE-8 | Trek start is refused if the field station's clock offset versus GPS or cloud time is over 60 s. If no referen | Built and tested | Clock offset blocks start (test_operations) |
| T-EDGE-9 | When expected presence for a zone exceeds the visual count of a valid check, the zone becomes `warning` with r | Built and tested | Count mismatch (test_operations) |
| T-EDGE-10 | Total-failure backups (D37): (a) **paper pack**: PDF generated at pre-trek readiness with the route map and zo | Built and tested | Paper pack, replica (e2e; test_sync) |
| T-EDGE-11 | Provisional registration (D38): a guide creates a registration on the field station with head count and group  | Built and tested | Provisional registration (test_booking_checkin) |
| T-SITE-1 | `zone` belongs to `site` (not route). `route_zone(route_id, zone_id, seq)` orders a route's zones. Zone checks | Built and tested | Zones per site (test_config_api) |
| T-SITE-2 | `site.trail_mode = closed | Built and tested | Trail mode (test_r2) |
| T-SITE-3 | `restricted_area.kind = populated` (D42): observations inside are excluded from zone counts and from A2/A3/A11 | Built and tested | Populated areas (test_rules) |
| T-SITE-4 | `trekker.role = trekker | Built and tested | Roles on trekker rows |
| T-SITE-5 | A8 alerts only for the global dangerous-wildlife list (elephant, leopard, tiger, bear, gaur), maintained by ou | Built and tested | Wildlife list (test_r4) |
| T-SITE-6 | **Company view** (D45): a `company` role scoped to one `operator_account`. Served from the cloud (with an "as  | Built and tested | Company role (e2e) |
| T-SITE-7 | Incident notice (D46): when an incident is opened by escalation and its alert is linked to a group, the compan | Built and tested | Incident notice (test_r2) |
| T-SITE-8 | `route_point(route_id, kind: entry | Built and tested | Route points (test_config_api) |
| T-SITE-9 | `registration.source = api | Built and tested | Registration sources (test_booking_checkin) |
| T-SITE-10 | `site.billing_policy` (D49): payer for registrations without a company (`site_authority`, `onsite_fee`, `none` | Built and tested | Billing policy (test_r2) |
| T-SITE-11 | Group codes `G-<n>` are generated per trek, unique across all companies; a partner's `label` is stored as `par | Built and tested | Group codes (test_booking_checkin) |
| T-SITE-12 | A site can't be activated without at least one valid `permission` of type `drone_ops` and `area_access` (D50,  | Built and tested | Activation needs permission (test_admin) |
| T-TB-1 | `turn_back(id, group_id, trekker_ids[], reason: tired | Built and tested | Turn back record (test_rules) |
| T-TB-2 | Escort required (D51): if no trekker with a staff role is scanned into the returning group, the app requests a | Built and tested | Escort or approval (test_rules; e2e) |
| T-TB-3 | Expected presence for a `return` group runs backwards along the route from the turn-back position, at the grou | Built and tested | Return leg expected presence (test_rules) |
| T-TB-4 | Reason `unwell` or `injured` creates a warning alert (`rule = turn_back_health`) at the group's position (D52) | Built and tested | Health alert (test_rules) |
| T-TB-5 | Group separation (A5) that matches people moving backwards suggests "Record a turn back?" to the operator and  | Not built | Suggesting 'Record a turn back?' from group separation is not built (P1) |
| T-MD-1 | `trek` gains `start_date`, `end_date`. `route_point.kind` adds `camp` (with an area polygon). `trek_stage(trek | Built and tested | Multi-day treks, camps (test_r3) |
| T-MD-2 | Roll calls: `scan_event.kind` adds `camp_in` and `camp_out`. Everyone in the group, staff included, must be sc | Built and tested | Roll calls (test_r3; e2e) |
| T-MD-3 | Between `camp_in` and `camp_out` the group is "at camp": A3 is suspended inside the camp area; A2 uses the cam | Built and tested | At camp suspends A3 (test_r3) |
| T-MD-4 | Stage shift: operator or camp operator moves one group's or all groups' stage times (weather hold, early stop) | Built and tested | Stage shift (e2e) |
| T-MD-5 | `control_point(site_id, kind: base | Built and tested | Control points (test_r3) |
| T-MD-6 | A camp kit is the field software in role `camp`. Before the trek it receives the full trek dataset from the ba | Built and tested | Camp kit role (test_r3) |
| T-MD-7 | LoRa link: a compact message set (roll call, scan batch, group status, turn back, alert summary, incident summ | Built; needs hardware or footage to prove | LoRa message set and serial adapter; needs real radios |
| T-MD-8 | Satellite: a status summary every N hours (counts only) and an incident summary only after a human escalation. | Built; needs hardware or footage to prove | Satellite summaries; needs a real device and plan |
| T-MD-9 | Night: after local dusk, a control point with no thermal source marks aerial checks unreliable; affected zones | Built and tested | Night rule per control point (test_r3) |
| T-MD-10 | Base dashboard shows each camp: last heard, groups present and expected, open alerts and incidents. A camp not | Built and tested | Camps on the base dashboard (e2e) |
| T-WX-1 | Drone capability profile gains `limits: {rain: none | Built and tested | Limits per drone (test_r4) |
| T-WX-2 | Battery estimates (T-PAT-4) are reduced below 10 °C using a per-drone cold factor. | Built and tested | Cold factor (test_r4) |
| T-WX-3 | `WeatherProvider` adapter (provider open: TQ6). When online, the cloud fetches forecasts for each site's area  | Partly built | Adapter and cache built; provider not chosen (TQ6) |
| T-WX-4 | While weather blocks flying, affected zones show "No drone check (weather)" (neutral), not "Check overdue". | Built and tested | No drone check (weather) (test_operations) |
| T-PWR-1 | Every node reports its power source and battery level (laptop/edge battery, UPS or power bank where readable). | Partly built | Camp kits report battery; the field station's own power is setup text only |
| T-RES-1 | `site_agency(site_id, name, role: forest | Built and tested | Agencies (test_admin; Setup page) |
| T-RES-2 | On an open incident, the operator can choose agencies to involve. The system generates a **handover summary**  | Built and tested | Handover summary (test_incidents) |
| T-RES-3 | Each handover is recorded as `incident_handover(incident_id, agency_id, channel, by, at)` and shown in the inc | Built and tested | Handover record (test_incidents) |
| T-MIN-1 | Booking schema gains `minors_present: boolean` (required) and `guardian_consent_confirmed: boolean` (required  | Built and tested | Minors flag and consent (test_booking_checkin) |
| T-MIN-2 | Evidence linked (by zone and time) to a group with minors uses `routine_evidence_days` set to the site's minim | Built and tested | Shorter retention near minors (retention.py) |
| T-ROLE-1 | `role_assignment(user_id, role, scope_type, scope_id, operator_account_id?, valid_from, valid_until, granted_b | Built and tested | Role assignments with scope and validity (test_roles) |
| T-ROLE-2 | Every query is filtered by the caller's scopes in the data access layer: site (ADR-014), control point, and op | Built and tested | Scope checks per request (test_roles, test_security) |
| T-ROLE-3 | `alert.escalate` and `incident.manage` exist only in the operator and site lead roles. The architecture test f | Built and tested | Escalate only operator and site lead (test_roles) |
| T-ROLE-4 | Step-up: actions marked ⚠️ in doc 11 require a TOTP code verified within the last 10 minutes. Escalation, aler | Built and tested | Step-up (test_admin, test_security) |
| T-ROLE-5 | Shared Checkpoint devices: device token plus a personal 6-digit guide PIN (Argon2id hash, verified offline), 1 | Built and tested | Device token + PIN (e2e); set up by scanning a QR code or typing the code (D75: e2e, test_admin, test_cli) |
| T-ROLE-6 | Company guide sessions see and act on registrations of their own operator account only; other wristbands are r | Built and tested | Company guide scope (test_booking_checkin) |
| T-ROLE-7 | Authority view endpoints return zone counts, incidents after escalation, hazard/wildlife/restricted events and | Built and tested | Authority endpoints (e2e) |
| T-ROLE-8 | Evidence export workflow: `export_request` (requested_by, scope, reason) → approval (site lead or authority ap | Built and tested | Evidence export (test_r2) |
| T-ROLE-9 | Offline: field stations and camp kits cache verifiers and role assignments for their site; changes apply on sy | Built and tested | Cached verifiers on stations and kits (test_r3) |
| T-ROLE-10 | Break-glass: `break_glass_grant` (max 4 h), approved by site lead or platform admin, shown on the site dashboa | Built and tested | Break-glass (e2e) |
| T-TD-1 | Ship capability profiles for both drones (doc 12 §12.2): tier, video paths, telemetry, placement, camera type, | Partly built | Profiles for both drones shipped; to be confirmed in V1–V7 |
| T-TD-2 | **Live relay without a custom app (D63):** the media server accepts RTMP, RTSP and SRT, and the field station  | Built; needs hardware or footage to prove | Relay without custom app: needs V2 with real apps |
| T-TD-3 | **Instruction-anchored placement:** for video sources without telemetry, **Start scan** (pressed on the pilot  | Built and tested | Start scan anchors placement (e2e pilot) |
| T-TD-10 | **Pilot web page** (part of C3, permission `pilot`): next instruction, expected groups, Start scan, I'm elsewh | Built and tested | Pilot page (e2e) |
| T-TD-11 | Fallback: if testing (V2) finds no relay app that works with a drone app, a custom relay app is scoped then. N | Built; needs hardware or footage to prove | Only if V2 finds no relay app: decided after field test |
| T-TD-4 | Avata 360 live RTMP carries no telemetry: live detections use T-TD-3; when the `.SRT` and recording are upload | Built and tested | Avata live without telemetry; post-flight SRT upload (test_aerial) |
| T-TD-5 | **360° analysis (D65):** convert `.OSV` to equirectangular frames (TQ8), cut each sampled frame into 6–8 virtu | Not built | 360° analysis waits for TQ8 |
| T-TD-6 | Per-drone lens profiles (field of view, distortion) are used for georeferencing; wide-angle Avata single-lens  | Built and tested | Lens profiles in placement (test_aerial) |
| T-TD-7 | No live battery feed from either drone: the pilot enters the battery level at patrol start; the planner estima | Built and tested | Pilot enters battery (e2e pilot) |
| T-TD-8 | Patrol readiness for the Avata 360 flown with goggles requires a named visual observer; for micro-class drones | Built and tested | Observer required for goggles (test_aerial) |
| T-TD-9 | The device checks V1–V7 (doc 12 §12.7) are run and their results recorded before build step 6; profiles and li | Built; needs hardware or footage to prove | V1–V7 device checks are field steps |
| T-UI-1 | Panel layout uses a grid where panels can be resized and moved: Map, Live Video, Zone Status, Treks & Groups,  | Built and tested | Fixed responsive layouts per page, as amended by D68 (e2e: no sideways scroll on tablet and phone) |
| T-UI-2 | Live updates come over one WebSocket carrying typed messages (`observation.batch`, `zone.status`, `alert.upser | Built and tested | Screens poll: alerts every 2 s, other data 10–30 s, last answer cached; overlay over WebSocket. As amended by D67 |
| T-UI-3 | The map draws route, corridor, zones coloured by status, checkpoints, areas, groups and sightings; MapLibre over the offline pack, SVG when there is none (as D69, D72) | Built and tested | MapLibre map over the offline pack with hill shading and contours; SVG map without a pack (e2e: detailed map and plain map) |
| T-UI-4 | Video arrives over WebRTC from the media server. The overlay is drawn on a canvas and matched to the video by  | Built; needs hardware or footage to prove | WebRTC with canvas overlay (e2e with test feed); latency on real feed not measured |
| T-UI-5 | Map editor: draw or import GPX/KML/GeoJSON routes; auto-split zones by length; checkpoints; restricted polygon | Partly built | Map page: import GPX/KML/GeoJSON, auto-split, points, checkpoints, areas from files, publish. No drawing; no per-segment width on screen |
| T-UI-6 | **Offline pack builder** on the field station: OpenStreetMap base map and Copernicus GLO-30 terrain for the site's area (as D72) | Built and tested | Cut-out by range requests, terrain tiles, manifest, build requests, failed build keeps the old pack (test_map_pack). Protomaps download to be tried on the station. Trail packs for the catalogue (D73): test_map_pack, e2e |
| T-UI-7 | Works on a laptop screen (≥ 1366×768) and a tablet (≥ 1024 px wide, touch) (F-UI-10). | Built and tested | Laptop and tablet layouts (e2e) |
| T-UI-8 | Reports: per-trek and daily summaries (counts, alerts, incidents, zone coverage, billing count) exported as CS | Partly built | CSV and printable page; no server PDF |
| T-UI-9 | Remote view in the cloud: the same dashboard, read-only, showing synced data with a "data as of" banner. | Partly built | Cloud serves the same screens with synced data; the read-only 'data as of' banner is shown on cached data, not a separate cloud mode |
| T-UI-10 | Strings are kept in locale files: English first, ready for Kannada and Hindi (PRD §11). | Partly built | Built for the phone screens (checkpoint, tracker, pilot): locale files with Kannada and Hindi, a language switch, bundled fonts, a CI check that every text is translated, e2e in both languages. The dashboard and the server's error messages are English; the translations need a native speaker's review |
| T-UI-11 | Trail list shipped as reference data; link a trail to a route; trek stores organiser, trail and group size (D73) | Built and tested | test_catalogue_is_sound (every point sourced and inside India, every organiser has a source and a trail), test_plan_a_trek_from_the_catalogue; e2e |
| T-PRV-1 | No table has a column for a trekker's name, phone, email, government ID, photo or face data. A schema test fai | Built and tested | No personal columns (test_schema) |
| T-PRV-2 | Retention is set per customer and site (`site.retention_policy`): `routine_evidence_days`, `incident_evidence_ | Built and tested | Retention per site, required to go live (test_admin) |
| T-PRV-3 | A retention job runs every day on both field station and cloud. It deletes expired objects and rows, and recor | Built and tested | Daily retention job (test_partner_ops) |
| T-PRV-4 | Logs, crash reports and telemetry exports must not contain video frames or position fixes. | Built and tested | JSON logs carry route templates only, no bodies, frames or positions (observability.py) |
| T-PRV-5 | A record of processing activities is kept for compliance with the DPDP Act 2023 (data categories, purposes, re | Partly built | Draft record of processing in docs/compliance; needs legal review |
| T-SEC-1 | Staff log in with a password; TOTP for risky actions (D76). Field station sessions work offline using locally cached, hashed creden | Built and tested | Password login, code on step-up or if the station requires it; offline sessions (test_auth_api) |
| T-SEC-2 | Every endpoint passes through a permission check against the caller's role assignments and scopes (D61, §10.8) | Built and tested | Every endpoint has a permission dependency (QA code review) |
| T-SEC-3 | **Node enrolment:** each field station, Checkpoint App and Tracker App session is enrolled with a one-time cod | Built and tested | Node enrolment tokens (test_sync) |
| T-SEC-4 | All traffic uses TLS, including on the field LAN (the field station's local CA is installed on enrolled device | Built and tested | Caddy with the station's own certificate authority; phones install it from /station-ca.crt (CI: station job). RTMP per-stream keys (test_aerial) |
| T-SEC-5 | Field station disk is fully encrypted. Cloud storage is encrypted at rest. API keys are stored hashed. | Partly built | Installers refuse an unencrypted system disk (install.sh: LUKS; install-mac.sh: FileVault; install-windows.ps1: BitLocker); API keys hashed. Cloud storage encryption comes with the cloud infrastructure (T-OPS-5) |
| T-SEC-6 | The audit log is append-only with a hash chain (`prev_hash`). The chain is checked during sync, and a broken c | Built and tested | Hash-chained audit (test_audit) |
| T-SEC-7 | Dependency scanning and container image scanning run in CI. | Built and tested | pip-audit and npm audit; the station image is scanned with Trivy in CI (high and critical) |
| T-SEC-8 | Request body limits and safe XML parsing | Built and tested | Body size limits while reading; DOCTYPE/entity XML refused (test_security) |
| T-SEC-9 | Browser security headers | Built and tested | Full content security policy on every screen (test_security); e2e fails if the policy blocks anything on any page |
| T-OPS-1 | The field station installs with one command (Docker Compose) on Linux, macOS or Windows (D74), picking up CUDA | Built and tested | install.sh (Linux), install-mac.sh, install-windows.ps1 and trekker-station(.ps1) (ADR-030, ADR-031); CI builds the image, starts the containers, checks HTTPS, the certificate download and the security policy, loads the demo, installs and runs the person model, builds the NVIDIA image, and rehearses the Mac and Windows installers on real macOS and Windows machines. The full Mac and Windows install, and GPU use, are proven on real machines (UAT I1c–I1e) |
| T-OPS-2 | Signed updates are delivered through sync or a USB bundle. They **never apply during an active trek**. Each up | Not built | No signed updates |
| T-OPS-3 | A hardware benchmark command reports the fps and latency each model achieves on that machine, to inform O3. | Built and tested | tt-admin benchmark (test_cli); runs the D-FINE model in the station image in CI (D74); README part E |
| T-OPS-4 | Health page: services, disk space, GPU, media server, MQTT, sync lag, clock offset. Warns when disk is above 8 | Partly built | Status banner + Station health (worker, disk, GPU, media server, drones, cloud, clock). No MQTT check (no MQTT) |
| T-OPS-5 | Cloud infrastructure is defined as code. It has separate staging and production environments, with daily backu | Not built | No infrastructure as code |
| T-OPS-6 | Structured JSON logs and metrics (Prometheus format) on both field station and cloud. Field metrics sync as su | Partly built | JSON logs and /metrics on both (test_observability); field metrics not synced as summaries |

## Edge cases (docs/architecture/03-edge-case-architecture.md)

| ID | Requirement | Status | Evidence or note |
|---|---|---|---|
| E-NET-1 | No uplink for the whole trek | Built and tested | Field station runs fully offline; sync queue grows (test_sync; e2e banner 'Cloud link not set up') |
| E-NET-2 | Uplink flaps every few seconds | Built and tested | Sync is idempotent and resumable by cursor (test_sync) |
| E-NET-3 | Uplink back after days offline | Built and tested | Push and pull in batches until caught up (test_sync) |
| E-NET-4 | Field LAN router fails | Partly built | Phones queue scans offline (e2e); LAN redundancy is a hardware/installation item |
| E-NET-5 | A booking arrives after the field station went offline | Built and tested | Provisional registration at the gate (test_booking_checkin) |
| E-PWR-1 | Power cut on the field station | Partly built | Postgres is crash-safe; the station starts at boot and restarts itself (install.sh). A UPS is a hardware item |
| E-PWR-2 | UPS battery low | Not built | No UPS reading |
| E-HW-1 | GPU missing or driver fault | Built and tested | Status shows GPU missing; detector falls back to CPU (status.py, test_status) |
| E-HW-2 | Disk nearly full | Built and tested | Disk under 20% warns, under 3% is L4 (status.py, test_status) |
| E-HW-3 | Field station laptop dies completely | Partly built | Cloud copy and paper pack (test_sync; e2e). A replacement laptop: install.sh, then restore the daily backup (trekker-station restore) |
| E-HW-4 | Overheating (sun, enclosed space) | Not built | No temperature reading |
| E-VID-1 | Live stream stalls or drops | Built and tested | Stalled video marked and shown (test_aerial; status L2) |
| E-VID-2 | Stream is high latency (DJI Fly RTMP, seconds of delay) | Built and tested | Latency is shown; nothing safety-critical waits on video |
| E-VID-3 | Drone can't stream at all (unsupported model, TQ4) | Built and tested | Post-flight upload path (test_aerial) |
| E-VID-4 | Pilot streams the wrong camera or points at the sky | Not built | No 'camera not facing the ground' warning |
| E-VID-5 | Drone flies over a zone without the pilot pressing "start scan" | Not built | Zone counted only when the pilot presses start scan; neither test drone gives live telemetry |
| E-VID-6 | Battery low mid-patrol | Built and tested | Battery planning tells the pilot to return (test_r4) |
| E-VID-7 | Two drones over the same zone | Built and tested | Planner does not offer a zone another patrol is scanning (planner.py; test_r2) |
| E-VID-8 | Drone permission or pilot certificate expired | Built and tested | Patrol refused when the permission or certificate has expired (test_aerial) |
| E-GEO-1 | No telemetry (Tier 1) | Built and tested | Zone from start scan; detections shown on the zone (test_aerial) |
| E-GEO-2 | Position but no heading or gimbal pitch | Built and tested | Nadir fallback with larger error (test_aerial) |
| E-GEO-3 | SRT and video out of sync | Partly built | SRT matched by time with clock offset; manual offset correction not on screen |
| E-GEO-4 | DEM missing or wrong (steep valleys) | Built and tested | Sightings placed on the pack's terrain (test_map_pack hillside test); flat ground when there is no pack |
| E-GEO-5 | GPS on drone weak (canyon, tree cover) | Built and tested | Error radius grows; rules use it (test_rules) |
| E-AI-1 | False positives (rocks, bushes look like people) | Built and tested | Confidence threshold per class, operator feedback (test_r4) |
| E-AI-2 | False negatives (people under trees) | Partly built | Rules rely on presence counts, not detections alone; the detector itself is not chosen yet |
| E-AI-3 | Crowds (pilgrimage routes) cause tracker ID switches | Partly built | Tracker built; untested on crowd footage |
| E-AI-4 | Night with an RGB-only drone | Built and tested | Night limits for RGB drones (sun.py; test_aerial) |
| E-AI-5 | Model file missing or corrupt | Built and tested | Model refused if missing or its sha256 differs; pre-trek readiness fails with the reinstall command; install switches only after a verified download (detector.py, models.py; test_aerial, test_detr, test_operations) |
| E-AI-6 | Inference can't keep up | Built and tested | Newest frame only (frames.py) |
| E-AI-7 | Animal detected that's actually a person (or the reverse) | Partly built | Operator feedback labels; no model to test yet |
| E-ID-1 | More people turn up than booked | Built and tested | Supervisor approval (e2e) |
| E-ID-2 | Fewer people turn up | Built and tested | Count mismatch (test_operations) |
| E-ID-3 | Wristband lost or damaged on trail | Built and tested | Replace wristband, old one stops (test_booking_checkin; e2e tab) |
| E-ID-4 | Checkpoint phone offline for hours | Built and tested | Offline queue (e2e) |
| E-ID-5 | Checkpoint phone lost or broken with unsynced scans | Partly built | Unsynced scans on a lost phone are lost; device token can be revoked (test_admin). Paper pack is the backup |
| E-ID-6 | Group splits on purpose (faster and slower walkers) | Built and tested | Group split (e2e) |
| E-ID-7 | Trekker leaves the trail legitimately (toilet, viewpoint) | Built and tested | Path width and off-path tolerance (test_config_api; test_rules) |
| E-ID-8 | Trekker exits by another route or vehicle and never checks out | Built and tested | Overdue at exit alert (rules/engine.py; test_rules) |
| E-ID-9 | Wristband reused on another day | Built and tested | Codes are single use; checked-out wristbands refused (e2e tracker) |
| E-DEV-1 | Wearable battery dies | Built and tested | Last heard and battery shown (test_devices) |
| E-DEV-2 | Wearable reports from another site or an unbound device | Built and tested | Readings checked by site; unbound kept 24 h then deleted (test_devices) |
| E-DEV-3 | Tracker App killed by phone OS / battery saver | Partly built | Tracker App queues and resumes; OS battery-saver behaviour not testable here |
| E-BK-1 | Partner sends personal data | Built and tested | PII screen refuses (test_booking_checkin) |
| E-BK-2 | Partner retries the same request | Built and tested | Idempotency key (test_booking_checkin) |
| E-BK-3 | Cancellation arrives after check-in | Built and tested | Cancellation after check-in handled (test_partner_ops) |
| E-BK-4 | Booking for a route or date with no trek | Built and tested | Refused with the reason (test_booking_checkin) |
| E-BK-5 | Partner API key leaked | Built and tested | Key revoke (test_admin; admin page) |
| E-BK-6 | Partner floods the API | Built and tested | Rate limit 429 (test_security) |
| E-SYN-1 | The same config edited on field and cloud while offline | Built and tested | Config is versioned; drafts publish one version (test_config_api, test_sync) |
| E-SYN-2 | Incident updated on field and viewed in the cloud | Built and tested | Field is the source; cloud read-only (test_sync) |
| E-SYN-3 | Field station clock wrong by hours | Built and tested | Clock offset blocks trek start; HLC (test_operations, test_sync) |
| E-SYN-4 | Cloud rejects some records (schema) | Built and tested | Rejected records reported back (test_sync) |
| E-SYN-5 | Field station on an old schema version (N-2) | Partly built | Accepts schema N and N-1; N-2 refused with a message, no migration path |
| E-SYN-6 | Same position fix arrives via field and cloud | Built and tested | Dedup by id (test_sync) |
| E-ALT-1 | Alert storm (many alerts at once) | Built and tested | Storm banner at 5+ alerts (Alerts.tsx; e2e) |
| E-ALT-2 | Operator away from the screen | Built and tested | Escalation when not acknowledged (test_operations) |
| E-ALT-3 | Operator escalates by mistake | Built and tested | Cancel waiting SMS (test_incidents) |
| E-ALT-4 | Two operators act on the same alert | Built and tested | Second action gets 409: version check (If-Match) or already escalated as INC-n (test_incidents) |
| E-ALT-5 | Incident is never closed | Partly built | Open incidents carried in the shift handover; no reminder after N hours |
| E-ALT-6 | SMS fails permanently (bad number, provider down) | Partly built | Retries with backoff; after 10 minutes the incident page says to use radio. No permanent-failure state |
| E-ALT-7 | Shift change | Built and tested | Shift handover (e2e) |
| E-TIM-1 | Trek runs past midnight | Built and tested | Times in the site's time zone, multi-day treks (test_r3) |
| E-TIM-2 | Site in a different timezone from the cloud | Built and tested | Site time zone used for expected times (rules/engine.py; test_aerial) |
| E-MS-1 | Staff member works at two sites | Built and tested | Role assignments per site (test_roles) |
| E-MS-2 | Field station moved to a different site | Not built | Moving a field station to another site is not built |
| E-REG-1 | Authority asks for footage | Built and tested | Evidence export with audit (test_r2) |
| E-REG-2 | Person asks to have imagery of them deleted | Not built | No erasure-request workflow; retention deletes on schedule |
| E-REG-3 | Drone ops temporarily prohibited (weather, VIP movement, NOTAM) | Built and tested | No-fly (e2e) |

# Trekker Tracker — Technical Requirements Document

| | |
|---|---|
| **Product** | Trekker Tracker |
| **Document** | Technical Requirements Document (TRD), v0.7 draft |
| **Date** | 2 December 2026 |
| **Based on** | [PRD v0.9](PRD.md) (decisions D1–D73, requirements F-*, open items O1–O6) |
| **Status** | Draft. Wherever the PRD leaves something open, this TRD leaves it open too and defines an interface so the choice can be made later without rework. |

---

## 0. How to read this document

- **PRD references.** Every technical requirement points back to the PRD: decisions (`D14`), functional requirements (`F-AI-3`), AI capabilities (`A2`) and open items (`O3`).
- **Technical requirement IDs.** These have the form `T-<AREA>-<n>`. Each one is a "must" unless it is marked *(should)*.
- **Priority and release.** Each requirement inherits its PRD priority (**P0** Phase 1a, **P1** Phase 1b, **P2** Phase 2) and is delivered in the release shown in PRD §13 (R1–R4, D66).
- **Baseline stack.** The technology choices in Section 3 adopt the stack the PRD *suggested* in §16. PRD §16 is a recommendation, not a decision, so these choices are marked **baseline**. Changing one only affects the component it belongs to.
- **No new product scope.** If a technical gap would need a new product decision, it is listed in Section 20 rather than decided here.

---

## 1. Scope

**In scope:** All P0 and P1 requirements from PRD §9 and §11, the offline-first architecture in PRD §10, and the extension points needed for P2. P2 items are not specified in detail.

**Out of scope** (matching PRD §3.2):
- Facial recognition or any biometric matching
- Storing personal data
- Long-endurance aircraft (D24)
- Satellite communications at the base (D16). Camps use a satellite messenger for status and SOS (D56).
- Escalation to rescue teams without operator confirmation (D10)
- Drone hardware

---

## 2. System architecture

### 2.1 Components

| # | Component | Runs on | Purpose | PRD |
|---|---|---|---|---|
| C1 | **Field Station** | One per site: GPU laptop, edge AI box or CPU laptop (O3) | Everything a site needs to operate with no internet: video ingest, AI, rules, alerts, dashboard, local data, sync | §10, D9, D21 |
| C2 | **Cloud Hub** | Cloud, India region | Multi-site source of record, booking API, billing counts, backups, remote view, distributing configuration | D14, D20, D22 |
| C3 | **Command-Centre Dashboard** | Browser; served by C1 (and by C2 for remote view) | All-in-one UI with a fixed layout per page (D68) | F-UI-*, D13 |
| C4 | **Checkpoint App** | Installable web app (PWA) on a guide's phone or tablet | QR/NFC check-in, checkpoint scans and check-out; works offline | F-TRK-1, F-REG-6 |
| C5 | **Tracker App** | PWA on a group leader's or trekker's phone | Anonymous GPS sharing, buffers points while offline | F-TRK-2 |
| C6 | **Device Gateway** | Process on C1 (and an endpoint on C2) | Generic adapter for wearables and leader trackers | F-TRK-3, D25 |
| C7 | **Relay apps + pilot web page** (P0) | Third-party relay apps on the pilot's phone, or mirroring to a laptop/iPad with OBS; the **pilot web page** is part of the dashboard (C3) | Relay apps stream the drone app's live view to the field station (no custom app, D63). The pilot web page shows the next instruction and records Start scan / I'm elsewhere. The DJI SDK **Pilot Companion** is Phase 2 (D64). | F-DRN-11, F-DRN-12, F-DRN-15 |
| C8 | **Enterprise/Dock Connectors** (P2) | Service on C2 | DJI Cloud API / FlightHub, Skydio | F-DRN-9 |
| C9 | **Camp Kit** | One per camp on multi-day treks: edge box or laptop, drone, tablet, radio, LoRa radio, satellite messenger | The field station software in a `camp` role, owning the zones near its camp (D55, architecture doc 10) | F-MD-5 |
| C10 | **Company View** | Served by C2 (and C1 on its LAN) | Read-only view of one trekking company's own bookings and groups (D45, D46) | F-SITE-6, F-SITE-7 |
| C11 | **Authority View** | Served by C2 (and C1 on its LAN) | Read-only site view for forest departments and similar (D61) | F-ROLE-3 |

### 2.2 Topology

```
                        ┌──────────────────────── CLOUD HUB (India region) ────────────────────────┐
 Booking platforms ───► │ Booking API ─► Registrations ─┐                                           │
   (HTTPS, API key)     │ Billing counts                ├─► Sync service ◄──► Postgres/PostGIS       │
                        │ Remote dashboard (read-only)  │   Object storage (evidence, video, tiles) │
 Tracker App (when ───► │ GPS ingest / Device ingest ───┘   Notification service (SMS/push)          │
  signal) / wearables   └───────────────────────────────▲──────────────────────────────────────────┘
                                                         │ HTTPS sync, whenever any link exists
 ┌──────────────────────────── FIELD STATION (per site) ─┴──────────────────────────────────────────┐
 │ Media server (RTMP/RTSP) ─► Video pipeline ─► Detector ─► Tracker ─► Georeferencer ─► Rules engine│
 │ Upload ingest (clips, images, SRT/flight logs) ─┘                                       │         │
 │ Device gateway (HTTP/MQTT) ─────────────────────────────────────────────────────────────┤         │
 │ Checkpoint scans (LAN) ─────────────────────────────────────────────────────────────────┤         │
 │                                                       Alerts/Incidents ◄────────────────┘         │
 │ Postgres/PostGIS · evidence store · offline tiles + DEM · event outbox · local API + WebSocket    │
 │ Dashboard (served locally) · Notification queue (SMS when signal; radio script; on-site briefing) │
 └───────────────────────────────────────────────────────────────────────────────────────────────────┘
        ▲ Wi-Fi LAN (field station hotspot or router)
   Pilot phone/controller (DJI Fly RTMP or a relay app) · pilot web page · Checkpoint App · Tracker App (on LAN)
```

### 2.3 Architectural principles
1. **The field station can run the site on its own.** Every P0 function works with the cloud unreachable (PRD §10). The cloud is never in the path that raises an alert.
2. **Everything is scoped to a site.** Every record carries `site_id` (D14).
3. **Facts are stored as append-only events.** Observations, scans, GPS points, alerts and incident transitions are immutable events. Current state is derived from them. This makes sync and audit simple.
4. **IDs are generated where the record is created.** IDs are UUIDv7, so any device can create records offline without collisions, and the IDs sort by time.
5. **Capabilities, not models.** Code checks a drone's capability profile ("has telemetry", "has thermal"), never its make or model (PRD §8).
6. **Swappable seams.** The detector model (D26/O4), wearable device (D25/O2), SMS provider and field hardware (O3) each sit behind an interface.
7. **No personal data enters the system at all** (D12). It is rejected at the edge, not cleaned up afterwards.

---

## 3. Technology baseline (from PRD §16)

| Layer | Baseline | Notes |
|---|---|---|
| Backend services (C1, C2) | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic | Same code base for field and cloud, with role switched by configuration |
| Database | PostgreSQL 16 + PostGIS 3 | Same on field and cloud. SQLite/SpatiaLite is not used in Phase 1, to keep one code path |
| Background jobs | Postgres-backed job queue (e.g. `procrastinate`) | No extra broker on the field station |
| Media server | MediaMTX (RTMP/RTSP/WebRTC in; WebRTC/HLS out to dashboard) | Single binary that runs offline |
| Video decoding | FFmpeg / GStreamer (hardware decode where available) | |
| AI runtime | ONNX Runtime (CUDA / TensorRT / CPU execution providers) | The same model file runs on all three hardware options (O3) |
| CV utilities | OpenCV, NumPy, Shapely, pyproj | |
| Device messaging | MQTT broker (Mosquitto) on the field station, plus an HTTP ingest endpoint | For wearables (D25) |
| Dashboard | React + TypeScript, Vite. MapLibre GL JS with the site's offline PMTiles pack, hill shading and contours (D72); SVG map from the site's own geometry when there is no pack (D69) | Built from the design system in `packages/ui` (tokens + components) |
| PWAs (C4, C5) | React + TypeScript, Workbox, IndexedDB | Web NFC on Android Chrome; QR via camera |
| Live relay (P0) | Off-the-shelf relay apps (RTMP/SRT screen broadcast; AirPlay/Miracast/scrcpy mirroring + OBS); MediaMTX accepts RTMP, RTSP and SRT; FFmpeg window capture on the field station | No custom app in Phase 1 (D63). Pilot Companion with DJI Mobile SDK v5 is Phase 2 (D64). |
| Packaging | Docker Compose (field station); containers on a managed service (cloud) | |
| Cloud | Managed Postgres + object storage + container hosting in an India region | Provider not fixed; region is (D20) |

---

## 4. Data model

All tables have `id UUIDv7 PK`, `site_id` (except global tables), `created_at` and `updated_at` (except append-only tables). Geometry columns use SRID 4326. Distance calculations project to the site's local UTM zone (`site.utm_epsg`).

### 4.1 Global tables (cloud-owned)
| Table | Key columns |
|---|---|
| `operator_account` | name (company name, not a person), status, billing_terms_ref |
| `api_key` | operator_account_id, hashed_key, scopes, revoked_at |
| `site` | name, utm_epsg, timezone, retention_policy (JSON, D23), field_station_id, trail_mode (`closed`/`open`, D41), billing_policy (JSON, D49) |
| `user` | kind (`staff`/`company`/`authority`), display_name (staff and contacts only), auth fields (password, TOTP, guide PIN hashes), disabled_at. Roles are in `role_assignment` (§10.8, D61). |
| `drone` | site_id, label, capability_profile (JSON, §6.1), registration_ref (Digital Sky UIN), permission_valid_until |
| `pilot` | user_id, rpc_ref (remote pilot certificate), valid_until |
| `permission` | site_id, type (`area_access`, `drone_ops`, …), issuer, valid_from, valid_until, document_ref (D19) |

### 4.2 Site configuration (versioned)
| Table | Key columns |
|---|---|
| `route` | name, geom LINESTRING, version |
| `route_segment` | route_id, seq, geom, corridor_width_m (F-MAP-1: width per segment) |
| `zone` | **site_id** (shared by routes, D40), label, geom POLYGON, patrol_interval_s, reference_image_ids[] (F-MAP-6) |
| `route_zone` | route_id, zone_id, seq (order of zones along a route) |
| `route_point` | route_id, kind (`entry`/`exit`/`turnaround`), geom POINT, label (D47) |
| `checkpoint` | route_id, seq, label, geom POINT, expected_offset_min, tolerance_min (F-MAP-3) |
| `restricted_area` | label, kind (`restricted`/`hazard`/`allowed`/`populated`), geom POLYGON, max_dwell_min (for `allowed`, D30) |
| `offline_pack` | site_id, pmtiles_uri, dem_uri, bbox, built_at (F-MAP-5) |
| `alert_rule_config` | site_id, rule (A1–A12), params JSON, enabled (F-ALT-1) |

Configuration is edited as whole versions. An edit creates a new `version`, and running treks keep the version they started with.

### 4.3 Treks and identity
| Table | Key columns |
|---|---|
| `trek` | route_id, route_version, start_date, end_date (multi-day, T-MD-1), start_time, expected_duration_min, status, plan (JSON `{organiser_id, trail_id, group_size}` when planned from the trail list, T-UI-11) |
| `registration` | operator_account_id, booking_ref (opaque, unique per operator; null while provisional), trek_id, participant_count, group_size, source (`api`/`import`/`onsite`, D48), provisional (bool, D38), override_extra_count (D28), status (`booked`/`checked_in`/`on_trail`/`checked_out`/`cancelled`) |
| `trek_group` | registration_id, parent_group_id (split or turn back, D29/D51), code (system `G-<n>`, T-SITE-11), partner_label, direction (`outbound`/`return`), exit_target_point_id, expected_size, leader_device_id |
| `trekker` | group_id, short_code (e.g. `T-1847`), role (`trekker`/`guide`/`porter`/`cook`/`handler`, D43), status. **No other columns.** |
| `credential` | trekker_id, kind (`qr`/`nfc`), token (random, 128-bit), issued_at, revoked_at |
| `device` | kind (`tracker_app`/`wearable`/`leader_tracker`), adapter, external_id, bound_trekker_id or bound_group_id, bound_at, unbound_at |

### 4.4 Operations (append-only event tables)
| Table | Key columns |
|---|---|
| `scan_event` | trekker_id, kind (`check_in`/`checkpoint`/`camp_in`/`camp_out`/`check_out`), point_id (entry, exit, checkpoint or camp, D47/D54), credential_kind, device_id, scanned_at |
| `position_fix` | subject (trekker or group), source (`tracker_app`/`wearable`/`leader`), geom, accuracy_m, battery, fixed_at, received_at |
| `patrol` | drone_id, pilot_id, mode (`manual`/`assisted`/`autonomous`), zone_ids[], status, started_at, ended_at, permission_ids[] |
| `video_source` | patrol_id, kind (`live_rtmp`/`live_rtsp`/`sdk`/`upload`), uri, has_telemetry, has_thermal |
| `telemetry_sample` | video_source_id, t, lat, lon, alt_rel_m, alt_abs_m, yaw_deg, gimbal_pitch_deg, gimbal_yaw_deg, focal_mm |
| `observation` | video_source_id, frame_t, class, confidence, bbox_px, track_id, geom POINT (nullable), geo_quality (`none`/`coarse`/`fine`), zone_id, model_id, model_version, evidence_id |
| `zone_check` | zone_id, patrol_id, checked_at, people_count, coverage_fraction |
| `evidence` | kind (`frame`/`clip`), object_uri, sha256, captured_at, retention_class (`routine`/`incident`) |
| `alert` | rule, severity, status (`open`/`acknowledged`/`dismissed`/`escalated`), geom, zone_id, subject refs, confidence, dedup_key, first_seen, last_seen, evidence_ids[] |
| `alert_action` | alert_id, user_id, action (`ack`/`dismiss`/`reinspect`/`escalate`), reason, at |
| `incident` | alert_id, status (§9.3), opened_by, opened_at, resolved_at, outcome |
| `incident_transition` | incident_id, from, to, user_id, note, at |
| `notification` | incident_id, channel (`radio_script`/`sms`/`push`/`onsite_briefing`), payload, status (`queued`/`sent`/`failed`/`shown`), queued_at, sent_at |
| `audit_event` | actor, action, entity, entity_id, payload_hash, prev_hash, at |
| `billing_count` | operator_account_id, trek_id, registration_id, trekkers_checked_in, finalised_at (F-REG-7) |

---

## 5. Sync protocol (offline-first) — D9, PRD §10

| ID | Requirement | Priority |
|---|---|---|
| T-SYNC-1 | Every write on the field station also writes an `outbox` row in the same transaction, recording the entity type, id, operation and payload. | P0 |
| T-SYNC-2 | **Push.** When the cloud is reachable, the field station sends outbox batches to `POST /sync/v1/push` (up to 1 MB per batch, ordered). The cloud applies each one **idempotently by id** and returns the highest sequence number it accepted. | P0 |
| T-SYNC-3 | **Pull.** The field station calls `GET /sync/v1/pull?site_id&cursor` to receive configuration versions, registrations, cloud-received GPS fixes and device data, and retention-policy updates. | P0 |
| T-SYNC-4 | **Conflict rules.** (a) Append-only tables never conflict. (b) Configuration is versioned and the newest version wins; older versions are kept. (c) Incident transitions are events. If two transitions conflict, the state is recomputed in timestamp order and the incident is flagged `needs_review`. (d) Registration status only moves forward (`booked → checked_in → on_trail → checked_out`). | P0 |
| T-SYNC-5 | Ordering uses a **hybrid logical clock**. The field station also records its offset from the device clock, phone GPS time and cloud time, because a field laptop's clock can drift. | P0 |
| T-SYNC-6 | Evidence files upload separately (resumable, chunked) with lower priority than event data. | P0 |
| T-SYNC-7 | **Pre-trek readiness check.** Before a trek starts, the dashboard shows whether its registrations, configuration version, offline pack and model are all present locally. | P0 |
| T-SYNC-8 | The dashboard shows the sync state (online / offline / N items queued / oldest unsent age) (F-UI-8). | P0 |
| T-SYNC-9 | **Checkpoint App and Tracker App** keep their own IndexedDB outbox and use the same protocol. They push to the field station when on its LAN, or to the cloud when they have internet. Duplicates are removed by id. | P0 |
| T-SYNC-10 | Sync is authenticated with a per-node certificate or token issued when the node is enrolled (§13). | P0 |

---

## 6. Drones and video

### 6.1 Capability profile (PRD §8)

```json
{
  "tier": 1,
  "video_in": ["rtmp", "upload"],
  "telemetry": "none | srt_file | flight_log | sdk | cloud_api",
  "telemetry_fields": ["lat","lon","alt_rel","yaw","gimbal_pitch"],
  "thermal": false,
  "sdk_control": false,
  "waypoints": false,
  "dock": false,
  "speaker": false,
  "max_flight_min": 30
}
```

| ID | Requirement | Priority |
|---|---|---|
| T-DRN-1 | Features are turned on by capability, not by drone model. Map placement of detections (A2, A7, A10) needs `telemetry` ≠ `none` with at least position and altitude. Thermal rules need `thermal = true`. | P0 |
| T-DRN-2 | **Tier 1 (video only):** RTMP/RTSP push to the field station media server, or file upload. The pilot or operator tags the zone (`zone_check.coverage_fraction` is set by hand). | P0 |
| T-DRN-3 | **Tier 2 (video + telemetry):** read telemetry from (a) sidecar `.SRT` subtitle files that many DJI models record alongside video, (b) supported flight-log formats, or (c) telemetry in the stream. Missing fields (e.g. heading or gimbal pitch) are reported, and `geo_quality` is lowered to match. | P0 |
| T-DRN-4 | **Tier 3 (SDK, Phase 2, D64):** the Pilot Companion streams video and telemetry at ≥ 5 Hz to the field station over the LAN (WebSocket + RTSP/RTMP), and runs waypoint patrols uploaded from the patrol planner. Neither Phase 1 test drone supports it. | P2 |
| T-DRN-5 | **Tier 4 thermal:** a second video source is linked to the same patrol (`has_thermal = true`) and runs the thermal model. | P1 |
| T-DRN-6 | **Tier 5 dock:** a connector interface (`DroneFleetConnector`) is defined now and implemented in P2. | P2 |
| T-DRN-7 | No patrol can start unless the drone's registration, the pilot's certificate and the site's area permission are all valid on the patrol date. If not, the dashboard blocks the start and names what has expired (D19, PRD §11). | P0 |
| T-DRN-8 | Multiple drones per site: each patrol is independent, and the planner assigns zones without overlap. | P1 |

### 6.2 Video pipeline

| ID | Requirement | Priority |
|---|---|---|
| T-VID-1 | The media server accepts RTMP and RTSP. Each stream key maps to a `video_source`, so the pilot app pushes to `rtmp://<field-station>/live/<stream-key>`. | P0 |
| T-VID-2 | The pipeline decodes and samples frames at a configurable rate (default 1 fps for live on a laptop processor and 5 fps with an NVIDIA GPU (D74); per-source for uploads) and timestamps each frame against stream time and telemetry time. | P0 |
| T-VID-3 | Frames go to the detector in batches. If the hardware can't keep up, the pipeline **drops frames rather than letting latency build up** (live). Uploads process every sampled frame. | P0 |
| T-VID-4 | AI results go back to the dashboard over WebSocket as overlay data (boxes, labels, confidence, track ids) tied to frame timestamps. Video goes to the dashboard over WebRTC from the media server. | P0 |
| T-VID-5 | ~~The full stream is recorded to disk in segments. Clips around alerts (default −10 s/+20 s) are saved as evidence.~~ **Amended by D71:** evidence pictures are saved around each alert, and files uploaded after landing are kept for the site's raw-video retention. Live streams are not recorded continuously. **Amended by D80:** live video is recorded in one-minute pieces and deleted after the site's raw-video retention; staff with `video.view` can replay a patrol. | P0 |
| T-VID-6 | Periodic analysis: uploaded clips, images and their sidecar files are queued as jobs, and results enter the same rules path as live observations (D8). | P0 |
| T-VID-7 | **Second look (D80):** after each finished zone scan, and every `second_look_every_min` (3) minutes of flight, a separate service re-analyses the recorded pieces of that time at `second_look_fps` (2), optionally with `second_look_detector`. Its results are a video source of kind `second_look`; zone checks prefer upload > second look > live. Each look ends with one verdict (go_to, recheck, clear, no_footage) and how long it took. Timed looks are skipped while one is waiting, so the station never piles up work; scan looks always run. | P1 |
| T-VID-8 | **Search detail (D81):** scan and asked second looks read the recording at its own size up to `second_look_search_width` (1920), uploads up to `upload_search_width` (2560), never below the live size and never enlarged, with tiles about `*_tile_px` (480) wide. Timed looks stay at the live size. Each result gives the `size` used. | P1 |

---

## 7. AI subsystem

### 7.1 Model interface (D26 / O4)

The model is not chosen yet, so every model sits behind one interface:

```python
class Detector(Protocol):
    model_id: str            # e.g. "person-rgb"
    model_version: str
    modality: Literal["rgb", "thermal"]
    classes: list[str]       # e.g. ["person", "animal:leopard", "fire", "smoke"]
    licence: str             # SPDX id, checked before a release build
    def infer(self, frames: list[np.ndarray]) -> list[list[Detection]]: ...
```

| ID | Requirement | Priority |
|---|---|---|
| T-AI-1 | Models are loaded from a **model registry** manifest (id, version, ONNX file, input size, classes, licence, sha256). The field station runs whatever the manifest points to, on whichever execution provider the hardware has. **As built (D74):** two formats, YOLO-style (one output) and DETR-style (`logits` and `pred_boxes`, as D-FINE and RT-DETR export them); a DETR entry can ask for the frame to be analysed in overlapping tiles (`tiles`, `overlap`) and names which model output each class is (`class_index`). `tt-admin model install` downloads a catalogue model pinned by revision and sha256 and writes the manifest. Remote execution providers are never used, so video stays on the station. | P0 |
| T-AI-2 | The release build fails if any loaded model's `licence` is not on an approved list. **Approved list (D39): Apache-2.0, MIT, BSD-2-Clause, BSD-3-Clause.** Training datasets carry their own licence field and must allow commercial use. Development builds can use any model. | P0 |
| T-AI-3 | **Model families** (one or more implementations of each): `person` (RGB, A1), `person-thermal` (A12), `posture` (lying vs upright on a person crop, A4), `wildlife` (A8), `fire-smoke` (A9), `obstruction` (A10). | P0: person. P1: the rest |
| T-AI-4 | **Tracking and confirmation (D79):** a tracker gives each detection a `track_id` within a video source. It measures the camera's own movement between frames and takes it away, and matches small people by distance and size as well as overlap, so one person stays one track at 1 frame a second. A track is confirmed after 2 frames within 3 with at least one at ≥ 0.55; only confirmed people are counted, stored, mapped or alerted. A "person" taller than 40% of the frame below 0.6 is dropped. Track ids are never linked across sources or to identities. | P0 |
| T-AI-4b | **Different people (D82):** before tracking, a person box ≥ 70% inside a surer person box is dropped. A box under 3% of the frame height and under 1.8× taller than wide needs ≥ 0.65 to be confirmed. A newly confirmed track takes the id of a confirmed track that ended up to 10 s before it was first seen, when its box is within 4 box sizes of that track's predicted place (camera movement taken away) and within 2× its height. `count_tracked` = ids seen in ≥ 3 stored seconds, per video source, the largest source, never below `count_people`. Upload results carry `people_tracked` and `people_together`; second looks `people_tracked`. Headcount checks and alerts use `count_people` only. | P1 |
| T-AI-5 | Every observation records `model_id`, `model_version` and confidence (F-AI-7). | P0 |
| T-AI-6 | **Feedback:** operators can mark an observation correct or incorrect. Those labels and evidence frames are exported as an evaluation set (F-AI-9). | P1 |
| T-AI-6a | **Review queue (D80):** one snapshot per (video source, track) from the last 24 h that nobody has answered, hazards first, with a close-up crop; answers use the T-AI-6 labels. "Incorrect" on any frame of a track removes the whole track from zone counts and recounts the scans it was in. Needs `alert.handle` (operator, site lead), so not the pilot. | P1 |
| T-AI-6b | **Controlled retraining (D80):** `tt-admin labels export` writes answered snapshots as COCO-style labels; `tt-admin model compare` scores the current and a candidate model on them and says plainly which is better. A model is only switched by a person (`model install`). | P1 |
| T-AI-6c | **Look here and marks (D81):** unconfirmed person and lying-down boxes not belonging to a track that was later confirmed become look-here spots, each with a movement score (box change ÷ surroundings change after lining up the frames; moving at 2.5 or more against both neighbours). Up to `look_here_max` (20) per look or upload, one per place every 2 s. Each spot gets a second opinion: a close-up (3× its box, at least 160 px) is run, as one tile, through `second_opinion_models` (auto: dfine-m and the hazard model); `agree` when one is ≥ 0.4 sure of a person or someone lying at the spot. The Review page lists agreed spots first and replays a spot at half speed; `POST /second-looks/{id}/marks` with `person` raises a `person_marked` alert and, with a drawn `box`, saves the frame (full size) as evidence; `labels export` writes it as a `missed_by_ai` annotation and `model compare` reports missed people found. `nobody` is kept; both audited; `alert.handle` only. | P1 |
| T-AI-6d | **Uploads replay and aerial training kit (D81):** uploaded videos keep their size, start, length, model and look-here spots, get the same second opinion, and are listed on the Review page (`GET /patrols/{id}/uploaded-footage`) with a half-speed replay (`GET /uploads/{id}/video`, byte ranges, audited `upload.view`) and marks (`POST /uploads/{id}/marks`, as for second looks; 409 before analysis). `labels export` includes their marks. `tools/training` prepares tiles (640 px, held out by day or flight), fine-tunes from the station's own D-FINE, keeps the best pass by recall then false boxes, and exports `pixel_values → logits, pred_boxes` checked against the trained model in the station's onnxruntime. `tt-admin model add` checks licence (approved list), name and outputs, copies the file and registers it; it never changes `TT_DETECTOR`. | P1 |
| T-AI-7 | **Evaluation harness:** an offline script computes precision and recall per class on a labelled clip set, and reports results per hardware profile (O3). It is used to set alert thresholds and check the PRD §15 target of ≥ 90 % person recall. | P0 |
| T-AI-8 | No face detection, face crops or re-identification embeddings are computed or stored. | P0 |

### 7.2 Georeferencing (pixel → ground)

| ID | Requirement | Priority |
|---|---|---|
| T-GEO-1 | For each detection with telemetry: take the bottom-centre pixel of the box, cast a ray using the camera intrinsics (from the capability profile or focal length) and the camera direction (aircraft yaw + gimbal pitch/yaw), then intersect it with the site's **DEM** (from the offline pack). | P0 |
| T-GEO-2 | If yaw or gimbal angles are missing, fall back to a **nadir assumption** (camera pointing straight down) with `geo_quality = coarse`, plus an error radius based on altitude. Without position, `geo_quality = none` and the observation is assigned only to the zone the operator tagged. | P0 |
| T-GEO-3 | Each observation stores an estimated error radius. Off-route (A2) and restricted-zone (A7) alerts fire only when `distance − error_radius > threshold`, which avoids false alerts from bad telemetry. | P0 |
| T-GEO-4 | During pilot setup, accuracy is checked against surveyed ground markers. Results are recorded per drone. | P0 |

### 7.3 Detection rules (A1–A12)

All thresholds live in `alert_rule_config` and are editable per site (F-ALT-1). The defaults below are starting values to adjust in the pilot. They are not product decisions.

| Rule | Logic | Inputs | Default params | Priority |
|---|---|---|---|---|
| **A1** Count | The most confirmed people of class `person` (each person at least once ≥ c, inside the zone being checked) seen together in one stored frame, held for at least two frames; across several video sources the largest, not the sum. Not unique `track_id`s: a track restarts whenever the tracker loses someone, which over-counted. Writes a `zone_check`. | Observations | c = 0.4 | P0 |
| **A2** Off-route | Ground point (or GPS fix) outside the corridor for the nearest segment by more than d | Observations with geo, `position_fix` | d = 25 m beyond corridor; GPS: accuracy-aware | P0 |
| **A3** Stationary | Same subject (GPS subject, or a person at the same ground location ± r across zone checks) not moving for more than t | GPS fixes, repeated zone checks | r = 10 m, t = 10 min | P0 |
| **A4** Possible fall | Fall model says "lying" with confidence ≥ c **in two looks at the same place within 60 s**, each where the person model also sees a person who is not upright (D79); outside known rest areas. One look alone is a card for the pilot, not an alert | Fall model (D78) + person model | c = 0.6 | P1 |
| **A5** Group separation | Spread of a group's GPS fixes > s (per group). Visual path (closed trails only, D41): a zone's visual count < the **total** expected in that zone across all groups (D40) by ≥ 1 for two checks in a row | GPS, expected presence, A1 | s = 300 m | P1 |
| **A6** Missing / overdue | Expected arrival window (start + checkpoint offset ± tolerance; per stage and camp on multi-day treks, T-MD-1/2) has passed with no scan, **and** no recent GPS from the subject in or beyond that segment | Checkpoints, scans, GPS | grace = tolerance_min | P0 |
| **A7** Restricted area | Ground point or GPS fix inside a `restricted_area` polygon, after error radius | Observations with geo, GPS | — | P0 |
| **A8** Wildlife | Classes on the dangerous-wildlife list only (D44); distance to corridor and groups expected nearby reported | Wildlife model | c = 0.5 | P1 |
| **A9** Fire/smoke | Fire or smoke class with confidence ≥ c; thermal hotspot above a threshold relative to surroundings | Fire-smoke model, thermal | c = 0.5 | P1 |
| **A10** Obstruction | Change score against reference imagery for that zone above a threshold, and/or obstruction class detected | Reference images, model | — | P1 |
| **A11** Crowding | People per 100 m of corridor > n | A1 + geo, or A1 + zone length | n = 25 | P0 |
| **A12** Night detection | A1 running on the thermal source | Thermal model | as A1 | P1 |
| **Zone staleness** | `now − last zone_check > patrol_interval_s` turns the zone amber, "Check overdue" | `zone_check` | per zone | P0 |
| **No drone check** | Zone status `aerial_unavailable` with a reason: `no_fly` (D34), `weather` (D57, T-WX-4) or `night` (T-MD-9). Shown grey as "No drone check" with the reason; never as "Check overdue" | Flags, forecast, dusk time | — | P0 |

**Expected-presence engine (T-RULE-1, P0):** Expected presence is computed per group and then summed per zone across all routes and companies (D40). For each group, compute the expected segment at time *t* from the trek start, checkpoint offsets and the last scan or GPS fix (interpolated along the route at the group's observed pace). This feeds A5, A6 and the "expected" numbers in the patrol instructions and dashboard (PRD §6.1, §8.1).

---

## 8. Patrol planner — F-DRN-4, F-DRN-5, F-ALT-7

| ID | Requirement | Priority |
|---|---|---|
| T-PAT-1 | Keeps a priority queue of zones. Priority = staleness (time since last check ÷ interval) + boost for zones with open alerts + boost for zones where groups are expected now. | P0 |
| T-PAT-2 | **Assisted mode:** shows the next instruction: zone, target point, altitude, camera angle, scan duration, and expected groups and counts (PRD §8.1 example). Pilot actions: *start scan / done / skip (reason)*. | P0 |
| T-PAT-3 | When an alert opens, its zone jumps to the front of the queue automatically (re-inspection, F-ALT-7). This is **not** an escalation, so it needs no confirmation. | P1 |
| T-PAT-4 | **Battery planning:** estimates flight time per instruction from distance and scan time, and warns when remaining battery won't cover going there and back plus a margin. Uses telemetry battery level when available. | P1 |
| T-PAT-5 | **Autonomous mode (Tier 3, Phase 2, D64):** turns the next N zones into a waypoint mission for the Pilot Companion. The pilot must approve each mission upload. | P2 |

---

## 9. Alerts, incidents and notifications — D10, D16

### 9.1 Alert lifecycle
| ID | Requirement | Priority |
|---|---|---|
| T-ALT-1 | Rules emit *candidates*. A candidate whose `dedup_key` (rule + subject, or rule + 30 m grid cell + zone) matches an alert that is still open, acknowledged or escalated updates that alert (`last_seen`, evidence, confidence; severity only rises), however long since it was last seen. A dismissed alert's condition is raised again only after 15 min (default), so a single bad reading doesn't immediately re-alert (F-ALT-8). | P0 |
| T-ALT-2 | Detection-to-alert latency ≤ 5 s at the 95th percentile on the field station (PRD §11). Drone hazard detections and finished zone checks raise the alert in the same step that stores them; the operator's screen asks for new alerts every 2 s (D67, D70). | P0 |
| T-ALT-3 | An alert carries its location, the zone, the related trek or group where known, confidence and at least one evidence frame or clip (F-ALT-2). | P0 |
| T-ALT-4 | Operator actions are `ack`, `dismiss` (reason required), `reinspect` and `escalate`. Each is recorded in `alert_action` and the audit log. | P0 |

### 9.2 The human-confirmation guarantee
| ID | Requirement | Priority |
|---|---|---|
| T-ALT-5 | The notification service **only accepts work for an `incident`**. An incident can only be created by a logged-in user's `escalate` action. No rule, job or automated process has a code path that creates incidents or sends notifications. This is enforced in the service layer and covered by a test that fails if any non-user code path reaches it. | P0 |

### 9.3 Incident states (F-ALT-5)
`open → team_notified → en_route → on_scene → resolved | false_alarm`. A user can move to any later state. Moving back needs a note. Every move is an `incident_transition`.

### 9.4 Notification channels (D16, F-ALT-6)
| Channel | Behaviour | Priority |
|---|---|---|
| `radio_script` | Builds a short script to read aloud: incident id, what was seen, coordinates (decimal degrees plus a site grid reference), nearest checkpoint or landmark, distance and bearing from it, and what to look for. Shown full-screen with "read out" confirmation. | P0 |
| `onsite_briefing` | Same content plus a map and evidence image, as a full-screen view for a team at the control point. | P0 |
| `sms` / `push` | Queued in `notification`. Sent through a `NotificationProvider` interface whenever the field station or cloud has signal. Status is tracked. Recipients are **team roster entries (role and number)**, kept on the site, not trekker data. | P0 |
| Retries | Exponential backoff. Messages that fail or are still queued after N minutes are surfaced on the dashboard. | P0 |

The SMS provider is not chosen yet (see §20).

---

## 10. Registration, identity and devices

### 10.1 Booking API (D22, F-REG-1/2/7)
Base: `https://<cloud>/api/v1`. Auth: `Authorization: Bearer <operator API key>`. Every write needs an `Idempotency-Key` header.

| Method & path | Purpose |
|---|---|
| `GET /sites/{site}/routes` | List route ids and names available for booking |
| `POST /registrations` | Create or update a registration |
| `POST /registrations/{booking_ref}/cancel` | Cancel |
| `GET /registrations/{booking_ref}` | Status (`booked`/`checked_in`/`on_trail`/`checked_out`) |
| `POST /webhooks` | Register a callback URL for status changes (optional) |

**Request schema (strict):**
```json
{
  "booking_ref": "string (opaque, ≤64 chars)",
  "site_id": "uuid", "route_id": "uuid",
  "trek_date": "YYYY-MM-DD", "start_time": "HH:MM",
  "participant_count": 6,
  "groups": [{ "label": "optional", "size": 6 }]
}
```

| ID | Requirement | Priority |
|---|---|---|
| T-REG-1 | The schema is **closed** (`additionalProperties: false`). An unknown field is rejected with `422`, never silently dropped (PRD F-REG-2: reject). | P0 |
| T-REG-2 | **Personal-data screen:** `booking_ref` and `label` are rejected if they match patterns for phone numbers, emails, Aadhaar/PAN-like IDs or long runs of letters that look like names (heuristic). The error tells the partner which field to fix. | P0 |
| T-REG-3 | Rate limit per API key. All requests logged without bodies. | P0 |
| T-REG-4 | The CSV fallback uses the same schema and validator (F-REG-3). | P1 |
| T-REG-5 | Registrations flow to the field station by sync pull (T-SYNC-3). The readiness check (T-SYNC-7) flags treks whose registrations aren't on the field station yet. | P0 |
| T-REG-6 | **Billing:** `billing_count` is the number of distinct `trekker`s with role `trekker` (staff excluded, D43) and a check-in scan per registration, finalised when the trek closes. It's exposed to the operator account through the API (D17). | P0 |

### 10.2 Check-in and credentials (F-REG-5/6, F-TRK-1)
| ID | Requirement | Priority |
|---|---|---|
| T-ID-1 | At check-in, the Checkpoint App creates `trekker` rows (and groups, if they weren't supplied) for a registration, up to `participant_count`. This works offline. | P0 |
| T-ID-2 | QR credentials carry only a random token (no meaning, no personal data), encoded as `TT1:<site>:<token>`. NFC tags store the same string (NDEF text) or are bound by tag UID. | P0 |
| T-ID-3 | Scans are validated offline against the local credential list and recorded as a `scan_event`. Duplicate scans within 60 s are merged. | P0 |
| T-ID-4 | Supports printing QR wristband sheets and showing a QR on screen. | P0 |
| T-ID-5 | Check-out (`check_out` at any exit, D47) closes the trekker's trek. It unbinds the device (`unbound_at`) and revokes the credential. | P0 |

### 10.3 Device gateway (D25, F-TRK-2/3)
```python
class DeviceAdapter(Protocol):
    adapter_id: str                       # e.g. "tracker-app", "mqtt-generic", "<vendor>"
    def parse(self, raw: bytes, meta: dict) -> list[DeviceReading]: ...

@dataclass
class DeviceReading:
    external_id: str; t: datetime
    lat: float | None; lon: float | None; accuracy_m: float | None
    battery_pct: float | None; extra: dict   # e.g. BLE sightings
```

| ID | Requirement | Priority |
|---|---|---|
| T-DEV-1 | Ingest over **HTTP POST** (field station and cloud) and **MQTT** (field station). Each adapter turns raw messages into `DeviceReading`s, which become `position_fix` rows for the trekker or group the device is bound to. HTTP is built; **MQTT is built once the wearable is chosen (O2)**, since it depends on the gateway's message format. | P0 |
| T-DEV-2 | Binding happens at check-in by scanning the device's code or entering its id. Readings from an unbound device are kept for 24 h and then discarded. | P0 |
| T-DEV-3 | Ships with the `tracker-app` adapter (C5) and a documented `generic-json` adapter. A vendor-specific adapter is added once O2 is decided. | P0 |
| T-DEV-4 | The dashboard shows each device's last-seen time and battery. | P0 |
| T-TRK-1 | **Tracker App:** no account and no personal fields. A session is created by scanning any group member's wristband QR and is scoped to that group. It records GPS every 30 s (configurable), buffers points while offline, and uploads in bursts to whichever of the field station or cloud it can reach. Shows a clear "sharing location" indicator and a stop button. | P0 |

---

### 10.4 Edge-case requirements (D28–D38, PRD §9.7)
| ID | Requirement | Priority |
|---|---|---|
| T-EDGE-1 | Check-in beyond `participant_count` needs a supervisor credential (a staff user with the `supervisor` permission entering their PIN on the device, verified offline). Extras are recorded in `override_extra_count`, included in `billing_count` and listed on a reconciliation report (D28). | P0 |
| T-EDGE-2 | Group split: the Checkpoint App picks trekkers into a new `trek_group` with `parent_group_id`. The expected-presence engine tracks each part separately. Merge is the reverse action. Both are audited (D29). | P1 |
| T-EDGE-3 | `restricted_area.kind = allowed` suppresses A2 for points inside it. A3 still applies, with `max_dwell_min` as its threshold inside that area (D30). | P0 |
| T-EDGE-4 | Trek close is refused while any trekker is not `checked_out`/`closed_manual` or any incident is open. Manual closure of a trekker needs a reason from a fixed list plus a note (D31). | P0 |
| T-EDGE-5 | Attention escalation for unacknowledged high-severity alerts: sound at T+0, louder sound and full-screen banner at T+1 min, **page to the on-duty backup staff member** at T+3 min (timings configurable). Paging goes through a separate `attention` module, **not** `notification`. It can only address staff users on the site's duty roster and only carries "unacknowledged alert at <site>, <zone>". Delivery: push to the staff phone over the LAN, or SMS when there's signal. It cannot create incidents or reach rescue contacts, which T-ALT-5 keeps for operator-escalated incidents (D32). | P0 |
| T-EDGE-6 | Handover: a "take over shift" action shows open alerts, open incidents, stale zones, unsynced devices and queued notifications. The new operator must acknowledge before their session becomes the active operator. Recorded in the audit log (D33). | P0 |
| T-EDGE-7 | Site no-fly flag (reason, set by, from, until). While set, zone status is `aerial_unavailable`, patrol start is blocked, and GPS/scan rules continue (D34). | P0 |
| T-EDGE-8 | Trek start is refused if the field station's clock offset versus GPS or cloud time is over 60 s. If no reference time is available, the operator confirms the time manually, which is audited (D35). | P0 |
| T-EDGE-9 | When expected presence for a zone exceeds the visual count of a valid check, the zone becomes `warning` with reason `count_mismatch`, and the planner raises that zone's priority. It is not an alert (D36). | P0 |
| T-EDGE-10 | Total-failure backups (D37): (a) **paper pack**: PDF generated at pre-trek readiness with the route map and zones, expected groups with QR codes, radio log and incident forms; (b) **read-only replica**: the dashboard installed as a PWA on a staff phone or tablet, keeping a cached snapshot that refreshes every 30 s over the LAN and shows "as of HH:MM" when the station is gone; (c) **spare station**: restore from the cloud (TRD §15, architecture doc 7). | P0 |
| T-EDGE-11 | Provisional registration (D38): a guide creates a registration on the field station with head count and group size only, `provisional = true`, no `booking_ref`. It's tracked like any other. On sync, the cloud matches it to a booking (same trek, operator and head count, or the guide enters the `booking_ref` once known). Unmatched provisional registrations go to a reconciliation list and are billed only once matched. | P0 |

### 10.5 Shared trails, other people and companies (D40–D50, PRD §9.8)
| ID | Requirement | Priority |
|---|---|---|
| T-SITE-1 | `zone` belongs to `site` (not route). `route_zone(route_id, zone_id, seq)` orders a route's zones. Zone checks, zone status and expected presence are per zone and sum all groups of all routes and companies expected there (D40). | P0 |
| T-SITE-2 | `site.trail_mode = closed | open` (D41). **Closed:** rules as in §7.3. **Open:** visual-only A2 (off-route) and A3 (stationary) create no alerts (shown as map observations only); the visual path of A5 and the count-mismatch warning (T-EDGE-9) are off; A6, A7 (GPS), A9, A10, A11 and GPS-based A2/A3/A5 run as normal. The operator can start a **search** on a zone, which turns visual A2/A3 back on there until the search ends. | P0 |
| T-SITE-3 | `restricted_area.kind = populated` (D42): observations inside are excluded from zone counts and from A2/A3/A11; GPS fixes and scans inside are processed normally. | P0 |
| T-SITE-4 | `trekker.role = trekker | guide | porter | cook | handler` (D43). Staff are created at check-in in the same group, get a credential, count in expected presence and all safety rules, and are excluded from `billing_count`. Still no personal fields. | P0 |
| T-SITE-5 | A8 alerts only for the global dangerous-wildlife list (elephant, leopard, tiger, bear, gaur), maintained by our team in the model registry. Other animal classes are discarded before rules (D44). | P1 |
| T-SITE-6 | **Company view** (D45): a `company` role scoped to one `operator_account`. Served from the cloud (with an "as of" sync time) and from the field station when on its LAN. Shows only that account's registrations, groups (code, size, staff count), last checkpoint, progress along the route, overdue state, check-in/out counts and incident notices. Never shows other accounts' groups, zone totals, raw alerts, observations, evidence or video. Enforced in the data access layer, not only the UI. | P0 |
| T-SITE-7 | Incident notice (D46): when an incident is opened by escalation and its alert is linked to a group, the company of that group gets `{booking_ref, group_code, zone, incident status, opened_at}` in its view and as webhook `registration.incident`; status changes follow. If the alert matches several groups (S1), every company whose group is expected nearby is told "possible involvement". Sent only after the human escalation (P2). | P0 |
| T-SITE-8 | `route_point(route_id, kind: entry | exit | turnaround, geom, label)` (D47). Check-in at any entry and check-out at any exit (`scan_event.point_id`). With a turnaround, the expected-presence engine models the outbound and return legs, and a checkpoint scan's leg comes from scan order. | P0 |
| T-SITE-9 | `registration.source = api | import | onsite` (D48). On-site registration: a guide creates a registration with head count and group size at check-in (same as T-EDGE-11 but not provisional). Import adapters (`RegistrationImporter` interface: CSV/Excel upload or scheduled pull) map external permits to the closed registration schema with the same PII screen (T-REG-2). | P0 / P1 |
| T-SITE-10 | `site.billing_policy` (D49): payer for registrations without a company (`site_authority`, `onsite_fee`, `none`) and the account billed. `billing_count` records the payer per registration. | P0 |
| T-SITE-11 | Group codes `G-<n>` are generated per trek, unique across all companies; a partner's `label` is stored as `partner_label` only. | P0 |
| T-SITE-12 | A site can't be activated without at least one valid `permission` of type `drone_ops` and `area_access` (D50, extends T-DRN-7). | P0 |

### 10.6 Trek types, multi-day treks and turning back (D51–D56, PRD §9.9)

Design: [architecture doc 10](architecture/10-multi-day-and-turn-back.md).

| ID | Requirement | Priority |
|---|---|---|
| T-TB-1 | `turn_back(id, group_id, trekker_ids[], reason: tired|unwell|injured|weather|personal|other, escort_trekker_id?, exit_point_id?, approved_by?, at)`. Creates a group with `parent_group_id`, `direction = return` and `exit_target_point_id`. No free text about health. | P0 |
| T-TB-2 | Escort required (D51): if no trekker with a staff role is scanned into the returning group, the app requests approval; the operator approves or refuses on the dashboard. Approval is audited. Warn when the main group is left with no guide. | P0 |
| T-TB-3 | Expected presence for a `return` group runs backwards along the route from the turn-back position, at the group's observed pace, to the target exit (nearest exit if none). Zones on the way, including other control points' zones, expect it. | P0 |
| T-TB-4 | Reason `unwell` or `injured` creates a warning alert (`rule = turn_back_health`) at the group's position (D52). Other reasons create an information event only. | P0 |
| T-TB-5 | Group separation (A5) that matches people moving backwards suggests "Record a turn back?" to the operator and the guide. | P1 |
| T-MD-1 | `trek` gains `start_date`, `end_date`. `route_point.kind` adds `camp` (with an area polygon). `trek_stage(trek_id, seq, day, from_point_id, to_point_id, depart_window, arrive_window)`. Each group gets its own copy (`group_stage`) so it can be shifted on its own. | P0 |
| T-MD-2 | Roll calls: `scan_event.kind` adds `camp_in` and `camp_out`. Everyone in the group, staff included, must be scanned in the arrival window; anyone missing is overdue (A6). | P0 |
| T-MD-3 | Between `camp_in` and `camp_out` the group is "at camp": A3 is suspended inside the camp area; A2 uses the camp area as allowed. | P0 |
| T-MD-4 | Stage shift: operator or camp operator moves one group's or all groups' stage times (weather hold, early stop); audited; overdue rules follow the new times. | P0 |
| T-MD-5 | `control_point(site_id, kind: base|camp, node_id, zone_ids[])`. Each zone belongs to one control point; only that node runs zone checks, rules and alerts for it. A group is "owned" by the control point of the zone it's in or the camp it's at. | P0 |
| T-MD-6 | A camp kit is the field software in role `camp`. Before the trek it receives the full trek dataset from the base (registrations, groups, credentials, itinerary, config, packs, models). It must run fully offline for the trek's length. | P0 |
| T-MD-7 | LoRa link: a compact message set (roll call, scan batch, group status, turn back, alert summary, incident summary, heartbeat) with record IDs, priority-queued (incident → alert → overdue/turn back → roll call → heartbeat), relayed camp to camp. Full sync merges by ID later. | P1 |
| T-MD-8 | Satellite: a status summary every N hours (counts only) and an incident summary only after a human escalation. Device chosen with O2. | P1 |
| T-MD-9 | Night: after local dusk, a control point with no thermal source marks aerial checks unreliable; affected zones show "No drone check (night)" (neutral), not "Check overdue". | P0 |
| T-MD-10 | Base dashboard shows each camp: last heard, groups present and expected, open alerts and incidents. A camp not heard from within its interval shows amber "No update". | P0 |

### 10.7 Weather, power, rescue agencies and minors (D57–D60, PRD §9.10)
| ID | Requirement | Priority |
|---|---|---|
| T-WX-1 | Drone capability profile gains `limits: {rain: none|light, max_wind_ms, min_temp_c, max_temp_c}`. Patrol start requires current conditions: from the forecast cache if fresh, otherwise entered by the pilot (rain, wind estimate, temperature). Outside limits → `423 patrol_start_blocked: weather` with the reason and a prompt to set the no-fly flag. | P0 |
| T-WX-2 | Battery estimates (T-PAT-4) are reduced below 10 °C using a per-drone cold factor. | P0 |
| T-WX-3 | `WeatherProvider` adapter (provider open: TQ6). When online, the cloud fetches forecasts for each site's area hourly and syncs them to field stations and camp kits; kits use the last forecast offline, shown with its age. Forecast warnings (rain, wind, storm) appear on the dashboard before they reach the limits. | P1 |
| T-WX-4 | While weather blocks flying, affected zones show "No drone check (weather)" (neutral), not "Check overdue". | P0 |
| T-PWR-1 | Every node reports its power source and battery level (laptop/edge battery, UPS or power bank where readable). Warning at 30 %, alert to the operator at 15 %. Power setup is a per-site item in the readiness check, filled in by the site (D58). | P0 |
| T-RES-1 | `site_agency(site_id, name, role: forest|police|sdrf|ndrf|army|itbp|helicopter|medical|other, radio_channel, phone, notes)`. Staff data (C5), never trekker data. | P0 |
| T-RES-2 | On an open incident, the operator can choose agencies to involve. The system generates a **handover summary** (incident ID, what was seen, location in decimal degrees and grid, nearest landmark, people involved by group code and count, timeline so far, actions taken). Shown to read out or copy, and sendable as SMS where there's signal. | P0 |
| T-RES-3 | Each handover is recorded as `incident_handover(incident_id, agency_id, channel, by, at)` and shown in the incident timeline. Only a logged-in operator can create one (same rule as T-ALT-5). | P0 |
| T-MIN-1 | Booking schema gains `minors_present: boolean` (required) and `guardian_consent_confirmed: boolean` (required true when minors are present, else `422 consent_required`). On-site registrations ask the same two questions. No documents or names stored. | P0 |
| T-MIN-2 | Evidence linked (by zone and time) to a group with minors uses `routine_evidence_days` set to the site's minimum (the shortest allowed by its policy), unless an incident holds it. | P0 |

### 10.8 Roles and permissions (D61, PRD §9.11)

Design: [architecture doc 11](architecture/11-roles-and-permissions.md).

| ID | Requirement | Priority |
|---|---|---|
| T-ROLE-1 | `role_assignment(user_id, role, scope_type, scope_id, operator_account_id?, valid_from, valid_until, granted_by)`. Roles map to permission sets in code (doc 11 §11.6). Permissions add up across a user's assignments. | P0 |
| T-ROLE-2 | Every query is filtered by the caller's scopes in the data access layer: site (ADR-014), control point, and operator account for company roles (ADR-018). Tests check that each role can't read outside its scope. | P0 |
| T-ROLE-3 | `alert.escalate` and `incident.manage` exist only in the operator and site lead roles. The architecture test for T-ALT-5 also checks this mapping. | P0 |
| T-ROLE-4 | Step-up: actions marked ⚠️ in doc 11 require a TOTP code verified within the last 10 minutes. Escalation, alert and incident actions never do. | P0 |
| T-ROLE-5 | Shared Checkpoint devices: device token plus a personal 6-digit guide PIN (Argon2id hash, verified offline), 10-minute idle lock, 5 wrong PINs lock that guide on that device until a site lead unlocks. | P0 |
| T-ROLE-6 | Company guide sessions see and act on registrations of their own operator account only; other wristbands are rejected with "Not your group". | P0 |
| T-ROLE-7 | Authority view endpoints return zone counts, incidents after escalation, hazard/wildlife/restricted events and reports only. | P0 |
| T-ROLE-8 | Evidence export workflow: `export_request` (requested_by, scope, reason) → approval (site lead or authority approver) → execution (compliance officer) → package with sha256 manifest; every step audited. | P0 |
| T-ROLE-9 | Offline: field stations and camp kits cache verifiers and role assignments for their site; changes apply on sync; `user.lock_local` takes effect at once and syncs up. | P0 |
| T-ROLE-10 | Break-glass: `break_glass_grant` (max 4 h), approved by site lead or platform admin, shown on the site dashboard while active, fully audited. | P1 |

### 10.9 Test drones: Potensic Atom 2 and DJI Avata 360 (D62–D65)

Design: [architecture doc 12](architecture/12-test-drones.md).

| ID | Requirement | Priority |
|---|---|---|
| T-TD-1 | Ship capability profiles for both drones (doc 12 §12.2): tier, video paths, telemetry, placement, camera type, flight time, regulatory class, FPV observer rule, lens profile, weather limits (conservative defaults until V6 is checked). | P0 |
| T-TD-2 | **Live relay without a custom app (D63):** the media server accepts RTMP, RTSP and SRT, and the field station can capture a local window (mirrored drone feed) **or a USB video capture device (HDMI capture card)** as a video source. Each drone-app profile has a **crop mask** applied before analysis. The dashboard shows each patrol's stream address and a QR code for relay apps; keys expire at patrol end. Sites keep an **approved relay-app list** (local streaming only, no cloud, business licence, tested with the drone app, check V2). | P0 |
| T-TD-3 | **Instruction-anchored placement:** for video sources without telemetry, **Start scan** (pressed on the pilot web page by the pilot or observer, or on the dashboard by the operator) sets an assumed pose (instructed point, altitude, camera angle) for that scan; detections get `geo_quality = coarse` and a wide error radius (altitude-based); off-route and restricted alerts respect the radius (T-GEO-3). The UI labels them "Approximate position". | P0 |
| T-TD-10 | **Pilot web page** (part of C3, permission `pilot`): next instruction, expected groups, Start scan, I'm elsewhere, battery level entry; works on phone, tablet or laptop over the site Wi-Fi; large touch targets. The same `scan.start` is available to operators on the dashboard. | P0 |
| T-TD-11 | Fallback: if testing (V2) finds no relay app that works with a drone app, a custom relay app is scoped then. Not in the Phase 1 build. | — |
| T-TD-4 | Avata 360 live RTMP carries no telemetry: live detections use T-TD-3; when the `.SRT` and recording are uploaded, observations are re-placed (`geo_quality = fine` where the SRT allows) and zone checks updated, keeping the originals in history. | P0 |
| T-TD-5 | **360° analysis (D65):** convert `.OSV` to equirectangular frames (TQ8), cut each sampled frame into 6–8 virtual perspective views, run the standard detector, merge detections across views and frames, and georeference each view's ray with the `.SRT` attitude. **Coverage is never assumed complete:** for each zone, `coverage_fraction` = the share of the zone that was in line of sight (checked against the DEM) **and** within the effective detection range for that footage (from pixels per degree and altitude, measured on test footage, V5). Zone checks use the capture time. Until TQ8 is solved, the Avata 360 patrols in single-lens mode. | P1 |
| T-TD-6 | Per-drone lens profiles (field of view, distortion) are used for georeferencing; wide-angle Avata single-lens footage is undistorted first. | P0 |
| T-TD-7 | No live battery feed from either drone: the pilot enters the battery level at patrol start; the planner estimates the rest from the profile's flight time (T-PAT-4, T-WX-2). | P0 |
| T-TD-8 | Patrol readiness for the Avata 360 flown with goggles requires a named visual observer; for micro-class drones it requires a valid registration (UIN) and remote pilot certificate (T-DRN-7). | P0 |
| T-TD-9 | The device checks V1–V7 (doc 12 §12.7) are run and their results recorded before build step 6; profiles and limits are updated from the results. | P0 |

## 11. Dashboard (C3) — D13, F-UI-*

| ID | Requirement | Priority |
|---|---|---|
| T-UI-1 | ~~Panel layout uses a grid where panels can be resized and moved; the layout is saved per site.~~ **Amended by D68:** each page has a fixed layout that adapts to laptop, tablet and phone (no sideways scrolling). Pages: Overview (map, zone status, alerts), Alerts, Incidents, Treks, Camps, Drones, Shift, Reports, Map, Setup. | P0 |
| T-UI-2 | ~~Live updates come over one WebSocket carrying typed messages, with reconnect and catch-up from the last cursor.~~ **Amended by D67:** each screen asks the station for updates: unacknowledged alerts (sound and banner) every 2 s, other data every 10–30 s. The last good answer is kept on the device and shown "as of HH:MM" when the station can't be reached. The drone video overlay still comes over a WebSocket (T-VID-4). | P0 |
| T-UI-3 | **Amended by D69.** Now: the map is drawn from the site's own geometry: routes, corridor, zones coloured by status, checkpoints and points, restricted, allowed and populated areas, groups from GPS, drone sightings (with a dashed ring when approximate), the drone's current check point and a scale bar. No internet dependency. **Amended by D72:** when the site has an offline map pack, the same layers are drawn with MapLibre GL over the pack's base map, hill shading and contour lines (every 20 m when zoomed in); the SVG map stays as the fallback when there is no pack or the screen can't draw WebGL. | P0 |
| T-UI-4 | Video arrives over WebRTC from the media server. The overlay is drawn on a canvas and matched to the video by frame timestamp. Target: overlay ≤ 1 s behind frame arrival at the field station (PRD §11). Latency added before arrival (drone → phone → RTMP, typically seconds) is measured and shown, but isn't part of this budget. | P0 |
| T-UI-5 | Map editor: draw or import GPX/KML/GeoJSON routes; auto-split zones by length; checkpoints; restricted polygons; corridor width per segment (F-MAP-1–4). | P0 |
| T-UI-6 | **Offline pack builder.** **As D72 (closes TQ5):** built on the field station, not in the cloud, while it is online (`tt-admin map-pack`, or **Make the offline map** on the Map page, done by the background process). It cuts the site's area (published routes and zones plus 3 km) out of the Protomaps OpenStreetMap build by HTTP range requests, zoom 9–15, with no country-level zooms or boundary lines; makes terrain tiles (Terrarium encoding, zoom 8–12) and an elevation file from Copernicus GLO-30; fetches label fonts and icons; and records a manifest with sources, credits and a SHA-256 in the database. A failed build keeps the previous pack. Georeferencing uses the elevation file when present (T-GEO). Packs are not signed yet (with T-OPS-2). **Extended by D73:** one pack per catalogue trail, cut around the trail's published points plus 5 km (`tt-admin map-pack --trail <id>`, or **Make the trail's map** on the Treks page); trails with no points get none. | P1 |
| T-UI-7 | Works on a laptop screen (≥ 1366×768) and a tablet (≥ 1024 px wide, touch) (F-UI-10). | P0 |
| T-UI-8 | Reports: per-trek and daily summaries (counts, alerts, incidents, zone coverage, billing count) exported as CSV and PDF (F-UI-9). | P1 |
| T-UI-9 | Remote view in the cloud: the same dashboard, read-only, showing synced data with a "data as of" banner. | P1 |
| T-UI-10 | Strings are kept in locale files: English first, ready for Kannada and Hindi (PRD §11). **As built (phone screens first):** the checkpoint, tracker and pilot screens show every word through `t()`, with the English text as the key and `apps/web/src/locales/kn.json` and `hi.json` as the translations (a missing word falls back to English). The language is the phone's own if it is Kannada or Hindi, otherwise English, and a switch on each screen changes it (kept on the device). Noto Sans Kannada and Devanagari are bundled. CI (`scripts/check-locales.mjs`) fails on an untranslated text, mismatched `{placeholders}` or English left in the markup. Still English: the dashboard and other office screens, and messages from the server. The translations need a native speaker's review. | P0 |
| T-UI-11 | **Trail list (D73).** The trail catalogue ships with the server as reference data (`catalogue/trails.json`: organisers with where they are based, kind and website or public event page; trails with state, area, days, highest point, season, protected area, permit notes, points with a named source each, and source links). Served at `GET …/catalogue` with each trail's linked route and map pack. A trail is linked to a published route by its stable id (`config.publish`, audited) before a trek can be scheduled; a warning shows when that route is more than 5 km from the trail's points. A trek planned this way stores `plan` (organiser, trail, group size 1–500); the organiser must list the trail. Points are never used for alerts. Drone permission is shown as not checked for every trail. | P1 |

---

## 12. Privacy and retention — D12, D23, PRD §11

| ID | Requirement | Priority |
|---|---|---|
| T-PRV-1 | No table has a column for a trekker's name, phone, email, government ID, photo or face data. A schema test fails the build if one is added. | P0 |
| T-PRV-2 | Retention is set per customer and site (`site.retention_policy`): `routine_evidence_days`, `incident_evidence_days`, `raw_video_days`, `position_fix_days`. **There are no product defaults until O5 is decided.** The setup wizard requires values before a site can go live. | P0 |
| T-PRV-3 | A retention job runs every day on both field station and cloud. It deletes expired objects and rows, and records counts (never content) in the audit log. Evidence linked to an open incident is kept until the incident closes, then follows `incident_evidence_days`. | P0 |
| T-PRV-4 | Logs, crash reports and telemetry exports must not contain video frames or position fixes. | P0 |
| T-PRV-5 | A record of processing activities is kept for compliance with the DPDP Act 2023 (data categories, purposes, retention). Even though personal data is excluded by design, aerial video of people can still be personal data, so it is treated as such. | P0 |

---

## 13. Security

| ID | Requirement | Priority |
|---|---|---|
| T-SEC-1 | Staff log in with a password; the TOTP code is asked for risky actions (T-ROLE-4), and at login too if a station turns that on (D76). Field station sessions work offline using locally cached, hashed credentials synced from the cloud. | P0 |
| T-SEC-2 | Every endpoint passes through a permission check against the caller's role assignments and scopes (D61, §10.8). | P0 |
| T-SEC-3 | **Node enrolment:** each field station, Checkpoint App and Tracker App session is enrolled with a one-time code and receives a revocable token. The field station also receives a client certificate for sync. | P0 |
| T-SEC-4 | All traffic uses TLS, including on the field LAN (the field station's local CA is installed on enrolled devices). RTMP on the LAN is protected by per-stream keys. | P0 |
| T-SEC-5 | Field station disk is fully encrypted. Cloud storage is encrypted at rest. API keys are stored hashed. | P0 |
| T-SEC-6 | The audit log is append-only with a hash chain (`prev_hash`). The chain is checked during sync, and a broken chain raises an alert. | P0 |
| T-SEC-7 | Dependency scanning and container image scanning run in CI. | P0 |
| T-SEC-8 | Request bodies are limited while they are read: 1 MB on the internet-facing API (`/api/v1`: partners, tracker gateways), 16 MB elsewhere; drone video uploads stream to disk with their own length check. Route files (GPX, KML) that declare a DOCTYPE or XML entities are refused. (QA security review, 4 Dec 2026) | P0 |
| T-SEC-9 | Every response carries browser security headers: no framing by other sites, no MIME sniffing, no referrer. **As built:** the server sets a full content security policy on every screen (scripts, styles, connections, workers and media only from the station; no inline scripts or eval); live video reaches the dashboard through the station (WHEP), so no other address is needed. The API explorer (`/docs`) keeps the smaller policy because it loads from a CDN. | P0 |

---

## 14. Non-functional requirements (from PRD §11 and §15)

| Area | Requirement | Verification |
|---|---|---|
| Latency | Overlay ≤ 1 s after frame arrival. Detection → alert ≤ 5 s (95th percentile). Alert → operator view ≤ 10 s end-to-end (PRD §15). | Load test with recorded streams on each hardware profile |
| Throughput | At least one live stream at ≥ 5 analysed fps on a GPU laptop or edge box. On a laptop processor, **1 analysed fps** with D-FINE small and 6 tiles of a 1280×720 frame (D74; measured 1.04 fps on a 4-thread cloud processor); the benchmark reports each machine's rate. | Benchmark script (T-OPS-3); CI runs it with the real model |
| Availability | The field station keeps running when cloud, LAN devices or the drone link drop. Services restart automatically. | Chaos test: disconnect each dependency |
| Durability | Zero data loss on power cut: Postgres with `fsync` on and synchronous commit for events. The outbox is in the same transaction. | Power-pull test |
| Offline | Every P0 flow passes its end-to-end test with the cloud blocked. | CI e2e suite in "offline" mode |
| Multi-site | Cloud handles ≥ 10 sites in Phase 1 without changes (sizing assumption, revisit). | Load test |
| Residency | All cloud resources in an India region (D20). | Infrastructure-as-code policy check |
| Personal data | Zero personal fields (PRD §15). | T-PRV-1 schema test, T-REG-2 tests |

---

## 15. Operations and deployment

| ID | Requirement | Priority |
|---|---|---|
| T-OPS-1 | The field station installs with one command (Docker Compose) on Linux, macOS or Windows (D74), picking up CUDA/TensorRT if present and falling back to CPU. It also sets up TLS on the field network (local certificate authority), auto-start after a power cut, disk encryption and the full content security policy. **As built (ADR-030):** `deploy/field-station/install.sh` on Ubuntu 22.04/24.04 builds one image (screens, server, background process, MediaMTX) and runs it with the database and a Caddy HTTPS proxy under Docker Compose; it refuses an unencrypted system disk (unless `--allow-unencrypted` on a test machine), writes random passwords to a root-only settings file, starts at boot and restarts after a crash or power cut, makes a daily backup, and passes an NVIDIA GPU to the containers when the NVIDIA container toolkit is present (CPU otherwise). `trekker-station` runs status, logs, backup and restore, first admin, demo and update (refused while a trek is running). `try.env` runs the same containers on any laptop with Docker Desktop for trying it out. **Extended (D74):** the same station installs on any standard laptop or desktop. `install.sh` also takes Debian 12 and any Linux with Docker and systemd; `install-mac.sh` (macOS, Docker Desktop, FileVault required, sign-in items for start, daily backup and staying awake on mains power) and `install-windows.ps1` (Windows 10/11, Docker Desktop, BitLocker or Device encryption required, firewall rules, scheduled tasks, no sleep on mains power) do the same steps; `trekker-station` runs on Linux and macOS, `trekker-station.ps1` on Windows. Every installer downloads the person model (D-FINE small) and picks ONNX Runtime's GPU build when Docker can use an NVIDIA GPU. CI rehearses the Mac and Windows installers on real macOS and Windows machines and builds the GPU image. | P0 |
| T-OPS-2 | Signed updates are delivered through sync or a USB bundle. They **never apply during an active trek**. Each update has a rollback path. | P0 |
| T-OPS-3 | A hardware benchmark command reports the fps and latency each model achieves on that machine, to inform O3. **As built:** `tt-admin benchmark --video <clip> --detector dfine-s --fps 1` (`trekker-station admin benchmark …` on a station). | P0 |
| T-OPS-4 | Health page: services, disk space, GPU, media server, MQTT, sync lag, clock offset. Warns when disk is above 80 %. The background process (D70) writes a heartbeat; if it stops, the status line on every screen shows level 4 (red). | P0 |
| T-OPS-5 | Cloud infrastructure is defined as code. It has separate staging and production environments, with daily backups and point-in-time recovery for Postgres. | P0 |
| T-OPS-6 | Structured JSON logs and metrics (Prometheus format) on both field station and cloud. Field metrics sync as summaries. | P1 |

---

## 16. Repository layout

```
/apps
  /server          FastAPI app (role = field | cloud), domain logic, rules engine, sync
  /vision          video pipeline, detector registry, tracker, georeferencer
  /dashboard       React command centre
  /checkpoint-pwa  C4
  /tracker-pwa     C5
  /pilot-android   C7 (P1)
/packages
  /schemas         shared JSON Schemas / Pydantic + generated TS types
  /ui              design tokens, React components, fonts (design system)
/deploy
  /field           docker-compose, MediaMTX, Mosquitto config
  /cloud           infrastructure-as-code
/data
  /samples         sample site, route GPX, registration JSON, short drone clips + SRT
/models            model manifests (no weights committed)
/docs              PRD.md, TRD.md, ADRs
```

---

## 17. Testing strategy

| Level | What |
|---|---|
| Unit | Rules A1–A12 against synthetic inputs, georeferencing maths, sync conflict rules, personal-data screen, dedup |
| Contract | Booking API schema tests. Generated TypeScript types match the server. |
| Integration | Recorded RTMP stream → observations → alert, run against Postgres/PostGIS in containers |
| End-to-end | The PRD §12 scenario run as a scripted test with sample data, **with the cloud blocked**, ending with the radio script shown and the SMS still queued |
| Safety | T-ALT-5 test: no automated path creates an incident or notification |
| AI evaluation | T-AI-7 harness on labelled clips of Indian forest trails (to be collected at the pilot site, O1) |
| Field | Ground-marker georeferencing check (T-GEO-4) and power-pull test before go-live |

Each build step in §18 comes with sample data, so it can be checked without flying (PRD §16).

---

## 18. Build plan (by release, D66)

Each step ships with tests and sample data, so it can be checked without flying. A release's exit test (PRD §13) must pass before the next release starts.

| Release | Step | Deliverable | Covers | Done when |
|---|---|---|---|---|
| **R0** | 1 | Device checks V1–V7 on both drones; approved relay-app list; footage collected and labelled | T-TD-9, TQ4, TQ8 | Both drones stream into a test field station; V1–V7 results recorded |
| R0 | 2 | Repo, CI, **full data model** to D66, migrations; roles and login core (scopes, step-up, guide PINs, offline verifiers) | §4, §10.4–10.9, T-ROLE-1–5, T-PRV-1 | Migrations apply; schema and scope tests pass |
| R0 | 3 | Detection model benchmark (2–3 permissive models) on Atom 2 and Avata 360 footage | T-AI-1–3, T-AI-7, T-OPS-3 | Model chosen; recall target met on test footage |
| **R1** | 4 | Map editor: site zones, routes with entry/exit/turnaround, checkpoints, restricted/allowed/populated areas; offline pack; map panel | T-UI-3/5/6, T-SITE-1/3/8 | Sample site with two routes sharing zones works offline |
| R1 | 5 | Booking API (minors, consent), PII screen, on-site and provisional registration, check-in PWA with staff, credentials, device gateway, billing counts | §10.1–10.3, T-SITE-4/9/11, T-MIN-1 | Bookings pushed → synced → checked in offline |
| R1 | 6 | Expected presence; GPS and scan rules A2, A3, A6, A7; turn back; trek close | §7.3, T-TB-1–4, T-EDGE-4 | Scripted day trek with a turn back raises exactly the expected alerts |
| R1 | 7 | Media server (RTMP/RTSP/SRT, window capture, crop masks), video pipeline, live overlay, pilot web page, approximate placement, Avata `.SRT` uploads, georeferencing, zone checks, count mismatch, planner, weather limits, night rule | §6, §7.2, §8, T-TD-1–4/6/7/10, T-WX-1/2/4, T-MD-9 | Live boxes ≤ 1 s behind frame arrival from both drones; Avata uploads re-place detections |
| R1 | 8 | Alerts, incidents, radio script, briefing, SMS queue, agency handover, attention paging, shift handover, no-fly, readiness, paper pack, replica | §9, T-EDGE-*, T-RES-1–3 | PRD §12 scenario passes offline |
| R1 | 9 | Cloud: booking API, sync base ↔ cloud, evidence upload, retention, webhooks and daily report to the company | §5, §12, T-MIN-2 | Round trip after 24 h offline with no loss |
| **R2** | 10 | Company roles and live company view, incident notices, company guides; authority view; evidence-export workflow; open-trail mode; billing per site policy; reports; group split; several drones | T-SITE-2/6/7/10, T-ROLE-6–8, T-EDGE-2, T-DRN-8 | Company A never sees Company B's data (automated test); authority view in use |
| **R3** | 11 | Stages, camps, roll calls, stage shifts; camp kits, zone ownership, hand-over, camp status; camp ↔ base sync | T-MD-1–6, T-MD-10 | Base + two camp kits run a 3-day trek offline and merge cleanly |
| R3 | 12 | LoRa and satellite camp links | T-MD-7, T-MD-8 | Camp status reaches the base without internet |
| **R4** | 13+ | Phase 1b items (PRD §13 R4) | P1 | Per item |

## 19. Traceability (PRD → TRD)

| PRD | TRD |
|---|---|
| F-MAP-1–8 | §4.2, T-UI-3, T-UI-5, T-UI-6, §2.3 (site scoping) |
| F-REG-1–7 | §10.1, §10.2 |
| F-TRK-1–6 | §10.2, §10.3, T-RULE-1, §7.3 (A6) |
| F-DRN-1–10 | §6.1, §6.2, §8 |
| F-AI-1–9 | §6.2, §7 |
| F-ALT-1–8 | §7.3, §8 (T-PAT-3), §9 |
| F-UI-1–10 | §11, T-SYNC-8 |
| PRD §10 offline | §2, §5, §14 |
| PRD §11 NFRs | §12, §13, §14 |
| D14 multi-site | §2.3, §4 |
| D16 off-grid alerts | §9.4 |
| D17 billing | T-REG-6 |
| D19 permissions | T-DRN-7, §4.1 |
| D20 India region | §3, §14 |
| D21 / O3 hardware | §3 (ONNX Runtime), T-OPS-1, T-OPS-3 |
| D22 booking API | §10.1 |
| D23 retention | T-PRV-2, T-PRV-3 |
| D25 / O2 wearables | §10.3 |
| D26 / O4 model licence | §7.1, T-AI-2 |
| F-EDGE-1–11, D28–D38 | §10.4 (T-EDGE-1–11) |
| F-SITE-1–12, D40–D50 | §10.5 (T-SITE-1–12) |
| F-MD-1–7, D51–D56 | §10.6 (T-TB-1–5, T-MD-1–10) |
| F-OPS-1–5, D57–D60 | §10.7 (T-WX, T-PWR, T-RES, T-MIN) |
| F-ROLE-1–7, D61 | §10.8 (T-ROLE-1–10), architecture doc 11 |
| F-DRN-11–15, D62–D65 | §10.9 (T-TD-1–9), architecture doc 12 |
| D72 (offline map pack, closes TQ5) | T-UI-3, T-UI-6, F-MAP-5; architecture doc 8 ADR-012, ADR-026 |
| D73 (trail catalogue) | F-UI-11, T-UI-11, T-UI-6 (trail packs); API docs 02 and 06; architecture doc 8 ADR-029; `booking.trek.plan` |
| D67–D71 (as-built choices, 4 Dec 2026) | T-UI-1, T-UI-2, T-UI-3, T-UI-6, T-ALT-2, T-VID-5, T-OPS-4; architecture doc 8 ADR-024–028 |

---

## 20. Open technical items

Items carried over from the PRD stay open. The others are new technical questions this TRD has found. Each needs a decision from you; none is decided here.

| # | Item | Source | Blocks |
|---|---|---|---|
| O1 | Pilot trail. Needed for real evaluation footage, DEM and tile extent, and site radio procedures | PRD | Step 6 field checks, T-AI-7 data |
| O2 | Wearable device. Determines the vendor adapter and transport (BLE / cellular / LoRa) | PRD | Vendor adapter only (generic adapter ships in Step 3) |
| O3 | Field station hardware. Decide from T-OPS-3 benchmark results. **Pilot answer (D74):** any laptop or desktop on its processor at 1 fps; first station the founder's 2019 MacBook Pro | PRD | Confirm on the pilot laptop with its own footage |
| ~~O4~~ | **Decided (D39):** permissive licences only. Which model: benchmark 2–3 candidates in build step 5 | PRD | — |
| O5 | Default retention values for new customers (each customer can still change them) | PRD | Site go-live wizard defaults |
| O6 | First booking partners | PRD | Partner onboarding (API ships regardless) |
| TQ1 | **SMS/push provider** for India (DLT-registered sender for SMS) | TRD | Sending SMS in production (queue works without it) |
| ~~TQ2~~ | **Decided (D38):** provisional registration, see T-EDGE-11 | — | — |
| TQ3 | **Cloud provider** within an India region | TRD | Step 8 infrastructure |
| TQ4 | **Test-drone live paths:** Avata 360 via HDMI capture card into the laptop (first choice, available) with DJI Fly RTMP as backup (V1); Atom 2 via a relay app or USB screen capture of the Potensic Eve phone (V2). Result: the approved live paths per drone | TRD | Build step 7 |
| TQ5 | **Closed by D72 (4 Dec 2026):** Protomaps OpenStreetMap build (ODbL) and Copernicus GLO-30 terrain; no satellite imagery | TRD | T-UI-6 |
| TQ6 | **Weather forecast provider** for the live feed (D57): coverage of Indian mountain areas, licence, cost | TRD | T-WX-3 |
| TQ7 | **LoRa radios and satellite messenger service** for camps (D56); choose together with the wearable (O2), since some trackers do both | TRD | T-MD-7, T-MD-8 |
| LS1 | **Before the first live site:** ~~the installer with TLS on the field network, auto-start and disk encryption (T-OPS-1)~~ built 4 Dec 2026 (ADR-030); a client certificate for field ↔ cloud sync in addition to the token (T-SEC-3), if the cloud is used; an independent penetration test | QA pass, 4 Dec 2026 | Going live |
| TQ8 | **Avata 360 `.OSV` 360° files:** how to convert them to standard frames for analysis (DJI desktop software or direct decoding) (V5) | TRD | T-TD-5 (360° analysis) |

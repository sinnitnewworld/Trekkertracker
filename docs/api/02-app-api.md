# 2. App API (`/app/v1`)

The App API is the main API, used by the dashboard, Checkpoint App, Tracker App and replica devices. It runs **in full on the field station**. The cloud serves the same paths under `/app/v1/sites/{site_id}/…`, mostly read-only, for remote view (Phase 1: incidents and alerts are read-only in the cloud, ADR-006).

Conventions: [README §2](README.md#2-common-conventions). The **Perm** column uses the permissions in README §2.9.

---

## 2.1 Session and identity

| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/session/login` | — | `{username, password, totp?}` → session cookie. `totp` is optional (D76); a right code also counts as step-up. With `login_code_required` on, a login without it gets `401 code_required`. (HttpOnly, SameSite=Strict). Works offline against cached verifiers (TRD T-SEC-1). |
| POST | `/session/logout` | any | End session |
| GET | `/session/me` | any | User, site, permissions, active shift |
| POST | `/session/supervisor-check` | `checkin` | `{username, pin}` of a site lead → override token valid 10 min (D28). Verified on the station. Pass it as `override_token` in `/checkin/batch`. |
| POST | `/devices/enrol` | — | `{enrolment_code, kind: checkpoint|replica|pilot}` → device token (TRD T-SEC-3) |

## 2.2 Site configuration (DF-01) — F-MAP-*

Configuration is edited as a **draft** and then published as a new **version** (TRD §4.2).

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/config` | `ops` | Current published version: routes, segments, zones, checkpoints, areas, rule params |
| GET | `/config/versions` | `ops` | Version history (incl. versions that lost a conflict, flagged) |
| POST | `/config/drafts` | `ops` | Start a draft from the current version |
| GET | `/config/drafts/{id}` | `ops` | Draft content (`ETag`) |
| PUT | `/config/drafts/{id}/routes/{route_id}` | `ops` | Route geometry + segments with `corridor_width_m` |
| POST | `/config/drafts/{id}/routes/import` | `ops` | Upload GPX/KML/GeoJSON → route |
| PUT | `/config/drafts/{id}/routes/{route_id}/zones` | `ops` | Ordered list of site zone ids the route passes through (D40) |
| PUT | `/config/drafts/{id}/routes/{route_id}/points/{point_id}` | `ops` | `kind: entry|exit|turnaround`, point, label (D47) |
| PUT | `/config/drafts/{id}/zones/{zone_id}` | `ops` | Site-level zone (D40): label, polygon, `patrol_interval_s`, reference images |
| POST | `/config/drafts/{id}/zones/auto-split` | `ops` | `{route_id, zone_length_m}` → new site zones along a route, reusing existing zones where the route overlaps them |
| PUT | `/config/drafts/{id}/checkpoints/{cp_id}` | `ops` | Point, `expected_offset_min`, `tolerance_min` |
| PUT | `/config/drafts/{id}/areas/{area_id}` | `ops` | `kind: restricted|hazard|allowed|populated`, polygon, `max_dwell_min` (allowed, D30). Populated: excluded from counts and person alerts (D42) |
| PUT | `/config/drafts/{id}/rules/{rule}` | `ops` | Rule params (A1–A12), `enabled` |
| POST | `/config/drafts/{id}/publish` | `ops` | Validates (closed polygons, zones cover the route, etc.) → new version. Running treks stay pinned. |
| DELETE | `/config/drafts/{id}` | `ops` | Discard |

## 2.3 Treks, readiness and closing — DF-04, DF-17

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/treks?date=` | `ops` | Treks for a local date, with counts. Each trek carries `plan` (null, or `{organiser_id, trail_id, group_size, organiser_name, trail_name}`, D73) |
| POST | `/treks` | `ops` | Create a trek (when the site allows treks without bookings). **D73:** optional `plan: {organiser_id, trail_id, group_size}`; `422 unknown_trail` if the organiser doesn't list the trail |
| GET | `/treks/{id}` | `ops` | Trek, registrations, groups, current counts |
| GET | `/treks/{id}/readiness` | `ops` | Checklist (TRD T-SYNC-7): registrations present, config version, offline pack, DEM, model valid, clock offset ≤ 60 s (D35), permissions valid, no-fly state, devices enrolled, disk. Each item `ok|warn|fail` + reason. |
| POST | `/treks/{id}/start` | `ops` | Starts the trek. `423 trek_start_blocked` with the failing items if readiness fails. If there's no reference time: `{manual_time_confirmed: true}` (audited). |
| GET | `/treks/{id}/paper-pack` | `ops` | PDF: route map + zones, expected groups with QR codes, radio log, incident forms (D37) |
| GET | `/treks/{id}/reconciliation` | `ops` | Unresolved trekkers, open incidents, provisional registrations, cancellations after check-in, override extras |
| POST | `/treks/{id}/trekkers/{trekker_id}/close-manual` | `ops.supervisor` | `{reason: confirmed_by_leader|confirmed_by_guide|left_by_other_route|evacuated|other, note}` (D31, E-MD-5) |
| POST | `/treks/{id}/close` | `ops` | `409 close_blocked` with `{unresolved_trekkers[], open_incidents[]}` until everything is resolved (D31) |

## 2.4 Check-in (Checkpoint App at base) — DF-05

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/checkin/day-pack?date=` | `checkin` | Everything the app caches for offline use: treks, registrations, groups, issued credentials, checkpoints, roster of guides |
| POST | `/checkin/batch` | `checkin` | Idempotent batch (client ids): `onsite_registrations[]` (D48, head count only), `provisional_registrations[]` (D38), `groups[]` (system assigns `G-<n>`, T-SITE-11), `trekkers[]` (each with `role`: trekker or staff role, D43), `credentials[]`, `device_bindings[]`, `scans[]` (check-in at an entry point, D47). Extras beyond booking need `override_token` (D28). Response: `{accepted[], rejected[{id, code}], assigned_group_codes{}}` |
| POST | `/checkin/groups/{group_id}/split` | `checkin` | `{new_group_id, trekker_ids[], label}` (D29) |
| POST | `/checkin/groups/{group_id}/merge` | `checkin` | `{into_group_id}` |
| POST | `/checkin/credentials/{id}/replace` | `checkin` | Lost wristband: revoke + issue (E-ID-3) |
| POST | `/checkin/checkout/batch` | `checkin` | `check_out` scans at any exit (D47) → revoke credentials, unbind devices (TRD T-ID-5) |
| GET | `/checkin/credentials/print?trek_id=` | `checkin` | Printable QR wristband sheet (TRD T-ID-4) |

**Provisional registration shape (D38):**
```json
{ "id": "0192…", "trek_id": "…", "participant_count": 5,
  "groups": [{ "id": "…", "size": 5 }], "booking_ref_hint": null,
  "created_by_device": "…", "created_at": "…" }
```

## 2.4b Turn back, roll calls and stages (D51–D56)

| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/groups/{group_id}/turn-back` | `checkin`, `ops` | `{id, trekker_ids[], reason, escort_trekker_id?, exit_point_id?}`. No escort → `202 approval_required` and an approval request on the dashboard (D51). Returns the new group code (e.g. `G-12-R`). |
| POST | `/turn-backs/{id}/approve` · `/refuse` | `ops` | Operator decision on a turn back without escort (audited) |
| POST | `/groups/{group_id}/split` | `checkin`, `ops` | Built (R2). `{id, trekker_ids[], reason}`: the people on the trail named move to a new group (next `G-n` code, linked to its parent). `id` is made on the phone so a retry doesn't split twice. At least one person stays behind. Audited. |
| POST | `/groups/{group_id}/merge` | `checkin`, `ops` | Built (R2). `{into_group_id}`: joins a group into another of the same booking on the same trek. Audited. |
| POST | `/checkpoint/batch` with `kind: camp_in|camp_out` and the camp's `point_id` | `checkin` | Built (R3). Camp roll calls use the checkpoint scan batch (D54); the Checkpoint App's Roll call tab sends one batch per group. Anyone missing after the arrival window raises A6. |
| GET | `/treks/{id}/stages?group_id=` | `dashboard.view` | Built (R3). The trek's itinerary, its entry/camp/exit points, and each outbound group's own stages with windows, roll-call counts (`people`, `left`, `arrived`) and `state`: `done` · `at_camp` · `walking` · `waiting` · `late` · `ended` |
| PUT | `/treks/{id}/stages` | `config.edit` | Built (R3). `{stages: [{seq, day, from_point_id, to_point_id, depart_from?, depart_to?, arrive_from, arrive_to}]}`. Must chain from the entry through camps to an exit, with times in order. Refused once anyone has reached a camp. |
| POST | `/treks/{id}/stages/{seq}/shift` | `stage.shift` | Built (R3). `{group_ids? (leave out for all), minutes, reason}`: moves this stage and every later one (weather hold, or negative for an early stop). Overdue alerts follow the new times. Audited. |
| GET | `/control-points` | `dashboard.view` | Built (R3). Base and camp kits: zones, last heard (and by network, radio or satellite), `state` `ok`/`never`/`no_update`, groups at the camp, walking and expected, open alerts and incidents (D55, T-MD-10) |
| PUT | `/control-points/{id}` | `site.settings` | Built (R3). `{kind: base|camp, label, point_id (a camp, for camp kits), zone_ids[], report_interval_s}`. A zone belongs to one control point; one base per site. |
| POST | `/control-points/{id}/enrol` | `site.settings` | Built (R3). Makes the camp kit's sync token (shown once) and the settings to put on the kit: `TT_ROLE=camp`, `TT_SITE_ID`, `TT_CONTROL_POINT_ID`, `TT_NODE_ID` |
| GET | `/links/messages?direction=in|out` | `dashboard.view` | Built (R3). Radio (LoRa) and satellite messages: at the base, what arrived from camps; at a camp, what is queued and sent |
| POST | `/links/inbound` | `alert.handle` | Built (R3). `{text}`: paste a satellite text from a camp (`TT1 S …` status or `TT1 I …` incident). Duplicates are ignored. |
| POST | `/links/messages/{id}/sent` | `alert.handle` | Built (R3). At a camp with a manual messenger: the operator has sent the text shown |
| POST | `/sync/v1/satellite` | `gateway` device token | Built (R3). A satellite provider's gateway posts camp texts here |

## 2.5 Checkpoint scans on trail — DF-06

| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/checkpoint/batch` | `checkin` | `scans[{id, credential_token or trekker_short_code, checkpoint_id, kind: qr|nfc|manual, scanned_at, device_id}]`. Dedup within 60 s (TRD T-ID-3). Unknown or expired credential → `rejected` with `credential_expired` (E-ID-9). |
| GET | `/checkpoint/devices/{device_id}/status` | `checkin` | Last sync time, pending count (so the dashboard can show E-ID-4 context) |

## 2.6 Tracker App — DF-07

Available on the field station (LAN) **and** the cloud (mobile data). Same contract on both.

| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/tracker/sessions` | — | `{credential_token}`: scan any group member's wristband QR → session token scoped to that group; ends when the whole group has checked out. No account and no personal fields (TRD T-TRK-1). |
| POST | `/tracker/fixes` | `tracker` | Batch `fixes[{id, t, lon, lat, accuracy_m, battery_pct}]` ≤ 500. Idempotent by `id`. |
| DELETE | `/tracker/sessions/current` | `tracker` | Stop sharing |

## 2.7 Drones, pilots and patrols — DF-09, F-DRN-*

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/drones` | `ops` | Drones + capability profiles + permission validity |
| GET | `/patrols?active=true` | `ops` | Patrols |
| POST | `/patrols` | `pilot` | `{drone_id, mode: manual|assisted|autonomous, zone_ids[]}`. `423 patrol_start_blocked` if registration, certificate or area permission is invalid (TRD T-DRN-7) or no-fly is set (D34). Returns `{patrol_id, stream_key, rtmp_url, srt_url, qr_png}` for DJI Fly or a relay app (D63). |
| POST | `/patrols/{id}/end` | `pilot` | End; stream key revoked |
| GET | `/planner/next?patrol_id=` | `pilot` | Next instruction: zone, target, `alt_m`, `pitch_deg`, `scan_s`, expected groups and counts |
| POST | `/planner/instructions/{id}/start` | `pilot` | Scan started |
| POST | `/planner/instructions/{id}/done` | `pilot` | Scan done. A zone scan returns `result` (`seen`, `expected`, `missing`, each group's `last_known` GPS position with bearing and distance from the drone). If people are missing, `search` is ring 1 of a widening search of that zone (50 m, then 100, 200, 400 m round the freshest last known position, else the scan point), and the planner keeps the pilot there. A finished search ring returns `ring.people_seen` and the next ring, or `stopped` when the battery estimate says to come back |
| POST | `/planner/instructions/{id}/found` | `pilot` | The missing people were found: the search ends (audited `search.found`) |
| POST | `/planner/instructions/{id}/skip` | `pilot` | `{reason}`. Stopping a search before the people are found, or running out of battery, raises a warning alert (`search_unresolved`) for the control room |
| GET | `/patrols/{id}/leads` | `pilot` | Places worth flying to, nearest first: open possible-fall (A4) and group-apart (A5) alerts and this patrol's lying-down detections (≥ 0.3), with `fly` = bearing, compass point and distance from the drone's last telemetry, else the last scan point, else the station |
| POST | `/patrols/{id}/leads/{lead_id}/answer` | `pilot` | `{kind: alert\|observation, answer: found\|not_here}`: kept as a detection label (correct / unsure); the alert stays for the control room to close |
| POST | `/zones/{zone_id}/manual-check` | `pilot` | Tier 1 manual tag: `{video_source_id, from, to, coverage_fraction, note}` |
| POST | `/patrols/{id}/missions` | `pilot` | (Phase 2, D64) Build waypoint mission for the next N zones → sent to Pilot Companion for approval |

**As built in R1 step 7 (additions):** `GET /drone-models`, `POST /drones` (`config.edit`), `GET|PUT /pilots/me` (certificate), `POST /patrols` also takes `{observer_name, goggles, battery_pct, conditions: {rain, wind_ms, temp_c}, video: stream|capture, capture_input}` and answers `423 patrol_start_blocked` with the reason in `title` (`registration`, `certificate`, `area_permission`, `observer`, `no_fly`, `night`, `weather`, `battery`); `POST /patrols/{id}/battery {pct}`; `GET /planner/queue`; Start scan takes `{at_instructed_point}` and Done takes `{coverage: whole|most|part}`; the planner endpoints also accept operators (`alert.handle`). `GET /map` returns everything the dashboard map draws. `POST /video-sources/{id}/whep` (WebRTC playback through the station) and WebSocket `/video-sources/{id}/overlay` (`overlay.frame`, session cookie, `video.view`). `POST /media/auth` is the media server's auth hook (not for clients).

## 2.8 Uploads (periodic analysis) — DF-11

| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/uploads` | `pilot` | Resumable upload (tus protocol) of video, images, `.SRT`, flight logs. Metadata: `{patrol_id, kind, captured_at?}` |
| GET | `/uploads/{id}` | `pilot` | Status: `uploading|queued|analysing|done|failed` + counts |
| HEAD / PATCH | `/uploads/{id}` | `pilot` | tus core: current `Upload-Offset`; append bytes (`application/offset+octet-stream`) |

## 2.9 Observations, zones and feedback

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/zones/status` | `ops` | Zone status per zone: `unknown|clear|warning|stale|alert|aerial_unavailable`, reason (e.g. `count_mismatch`, D36), people seen, expected, last check |
| GET | `/zones/{id}/checks?since=` | `ops` | Zone check history |
| GET | `/observations?bbox=&since=&class=&min_conf=` | `ops` | Observations (map layer) |
| GET | `/positions?since=&subject=` | `ops` | Position fixes (map layer) |
| GET | `/groups/{id}/presence` | `ops` | Expected vs actual for a group (TRD T-RULE-1) |
| POST | `/observations/{id}/feedback` | `ops` | `{verdict: correct|incorrect, label?}` (TRD T-AI-6). Built in R4 as `POST /labels` (see §2.20). |
| GET | `/evidence/{id}` | `ops` | Signed short-lived URL to a frame or clip |

## 2.9b Treks and rules (as built in R1)

| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/treks` | `ops` (`config.edit`) | `{route_id (stable), start_date, start_time, expected_duration_min, end_date?}` schedules a trek on the published route |
| GET | `/treks?date=` | `ops` | Treks on a date |
| POST | `/rules/run` | `ops` (`alert.handle`) | Runs the GPS and scan rules now (a background worker calls the same function on the field station) |

## 2.10 Alerts — DF-12, DF-13

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/alerts?status=&zone_id=&rule=` | `ops` | Ordered by severity then age |
| GET | `/alerts/{id}` | `ops` | Alert + evidence + subject + history |
| POST | `/alerts/{id}/ack` | `ops` | Acknowledge (also clears attention, DF-14) |
| POST | `/alerts/{id}/dismiss` | `ops` | `{reason: false_positive|legitimate|duplicate|other, note}`. Reason required. |
| POST | `/alerts/{id}/reinspect` | `ops` | Boosts the zone in the planner. No outward effect. |
| POST | `/alerts/{id}/escalate` | `ops` | Creates an incident. **The only way an incident is created** (TRD T-ALT-5). `409 already_escalated` returns the existing incident (E-ALT-4). |

## 2.11 Incidents and notifications

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/incidents?status=` | `ops` | |
| GET | `/incidents/{id}` | `ops` | Incident, transitions, notifications (`ETag`) |
| POST | `/incidents/{id}/transitions` | `ops` | `{to, note}` with `If-Match`. A backward move requires a note (TRD §9.3). |
| GET | `/incidents/{id}/radio-script` | `ops` | Generated script (id, what was seen, coordinates, grid reference, landmark, distance and bearing, what to look for) |
| POST | `/incidents/{id}/radio-script/read-out` | `ops` | Operator confirms it was read → `team_notified` |
| GET | `/incidents/{id}/briefing` | `ops` | Full-screen briefing payload (map, evidence, script) |
| GET | `/incidents/{id}/handover?agency_id=` | `ops` | Handover summary for an outside agency (D59) |
| POST | `/incidents/{id}/handovers` | `ops` | `{agency_id, channel: radio|phone|sms|in_person}` records that an agency was told; SMS channel queues the summary |
| POST | `/incidents/{id}/briefing/shown` | `ops` | Confirms the on-site team was briefed |
| POST | `/incidents/{id}/notifications/sms` | `ops` | Queue SMS to roster entries `{roster_ids[], template_id}` |
| POST | `/notifications/{id}/cancel` | `ops` | Only while `queued` (E-ALT-3) |
| GET | `/notifications?status=queued|failed` | `ops` | Queue view |

## 2.12 Attention (staff paging, D32)

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/attention/active` | `ops` | Active attention items and their level (0–3) |
| GET | `/roster/duty` | `ops` | Who is on duty and who is the backup |
| PUT | `/roster/duty` | `ops` | Set on-duty operator and backup (staff only) |
| POST | `/attention/pages/{id}/ack` | `ops` | Backup staff acknowledges from their phone |

There is **no endpoint that sends an attention page manually to an arbitrary recipient**. Paging is triggered by the timer, and recipients come only from the duty roster (ADR-015).

## 2.13 Shifts (handover, D33)

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/shifts/current` | `ops` | Active operator, started at |
| GET | `/shifts/handover-summary` | `ops` | Open alerts, open incidents, stale zones, unsynced devices, queued notifications |
| POST | `/shifts/take-over` | `ops` | `{summary_hash}`. The incoming operator acknowledges the summary they saw. `409` if it has changed since (they must refresh). |

## 2.14 No-fly (D34)

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/no-fly` | `ops` | Current flag |
| PUT | `/no-fly` | `ops` | `{reason, until?}` sets the flag |
| DELETE | `/no-fly` | `ops` | Clear |

## 2.15 Reports — DF-19

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/reports/trek/{trek_id}?format=json|csv|html` | `report.view` | Built (R2). Counts, alerts, incidents, zone checks, billing count. `html` is a printable page (print to PDF from the browser). |
| GET | `/reports/daily?date=&format=json|csv|html` | `report.view` | Built (R2). Daily summary with one line per trek |
| GET | `/exports` | any export permission | Built (R2). Evidence export requests and their custody trail |
| POST | `/exports` | `evidence.export.request` (step-up) | Built (R2). `{incident_id}` or `{from_at, to_at}` (at most 7 days), `reason` (≥ 10 characters), `recipient` |
| POST | `/exports/{id}/approve` · `/refuse` | `evidence.export.approve` (step-up) | Built (R2). Never by the person who asked; refusing needs a note |
| POST | `/exports/{id}/execute` | `evidence.export.execute` (step-up) | Built (R2). Builds a zip of the frames as captured, each checked against its stored SHA-256, plus `manifest.json` (file hashes, custody trail). The zip's own SHA-256 is recorded. (E-REG-1) |
| GET | `/exports/{id}/package` | `evidence.export.execute` | Built (R2). Downloads the zip; header `X-Content-SHA256`. Audited. |
| GET · PUT | `/trail-mode` | `dashboard.view` · `site.settings` | Built (R2). `closed` (every walker is booked) or `open` (walk-ins allowed: count mismatch and visual unaccounted-person checks are off unless a zone is being searched) (T-SITE-2) |
| POST · DELETE | `/zones/{zone_id}/search` | `alert.handle` | Built (R2). `{minutes, reason}`: on an open trail, turns the full checks on for one zone for a while (e.g. a walker reported missing) |
| GET · PUT | `/billing-policy` | `billing.view` · `site.settings` | Built (R2). Who pays for walk-in bookings (D49) |

## 2.16 Replica (D37) — DF-20

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/replica/snapshot` | `replica` | Compact snapshot: zone status, groups and expected positions, open alerts/incidents, last positions, sync status, `as_of`. Supports `If-None-Match`. Polled every 30 s. |

## 2.17 Company view (D45, D46) — DF-24

Built (R2). Paths are as listed, with `/company/me` added; groups are looked up by id. Permission `company`, scoped to the caller's operator account. Served by the cloud (`as_of` = last sync from the site) and by the field station on its LAN. Responses never include other accounts' data.

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/company/treks?date=` | `company` | Treks where this account has bookings |
| GET | `/company/registrations?trek_id=` | `company` | Own bookings: status, checked-in / out counts (trekkers and staff), `as_of` |
| GET | `/company/groups/{group_code}` | `company` | Own group: size, staff count, last checkpoint, progress along the route (percent and zone), overdue minutes, early exits |
| GET | `/company/incidents` | `company` | Incident notices for own groups after escalation: booking ref, group code, zone, status, opened at. No evidence. |
| GET | `/company/reports/trek/{trek_id}` | `company` | End-of-day report for own bookings |

## 2.18 Authority view (D61) — permission `authority`

Built (R2) under `/sites/{site_id}/authority/...`. Counts only: no names, no booking refs, no evidence. Incidents appear once escalated. The export request uses the shared `/sites/{site_id}/exports` endpoints above (an authority approver can approve).

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/authority/overview?date=` | `authority` | People on the trail by zone (counts only), treks running, no-fly status |
| GET | `/authority/incidents` | `authority` | Escalated incidents and status (no evidence) |
| GET | `/authority/events` | `authority` | Hazard, wildlife and restricted-area events |
| GET | `/authority/reports?from=&to=` | `authority` | Daily and seasonal reports |
| POST | `/authority/export-requests` | `authority` | Request an evidence export for an incident or time range (approved and executed per doc 11) |

## 2.19 Health and sync status

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/health` | — | Liveness (no details) |
| GET | `/health/detail` | `ops` | Services, disk, GPU, media server, MQTT, sync lag, clock offset, degradation level (L0–L4) |
| GET | `/sites/{site_id}/sync` | `dashboard.view` or `fleet.view` | Built (step 9). Field: `state` (`online`/`offline`/`not_set_up`), `queued`, `oldest_unsent_s`, `files_waiting`, `parked`, `last_ok_at`, `last_error`, `clock_offset_s`. Cloud: each station's last heartbeat (F-UI-8) |
| GET | `/sites/{site_id}/billing?from=&to=` | `billing.view` | Built (step 9). Billing counts by payer (D49) and per booking |

## 2.20 Built in R4: hazards, feedback, forecast, imports and support access

All under `/app/v1/sites/{site_id}` unless the path starts with `/app/v1/` directly. "Fresh code" means the request needs a recent authenticator code (`403 step_up_required`, then `POST /app/v1/session/stepup {totp}`).

| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/labels` | `alert.handle` | `{observation_id? , alert_id?, label: correct|incorrect|unsure, correct_class?, note?}`: was the drone detection right (T-AI-6). Append-only. |
| GET | `/labels?format=json|csv` | `report.view` | Right/wrong counts and share per model and class, or every label as CSV (the evaluation set: class, confidence, time, model, evidence hash; no personal data) |
| GET · PUT | `/wildlife` | `dashboard.view` · `site.settings` (fresh code) | The animals that raise A8 (only within `near_m`, 300 m, of the trail). `{animals: [..]}`; `is_default` while the starting list is in use |
| GET · POST · DELETE | `/zones/{zone_id}/references[/{id}]` | `dashboard.view` · `site.settings` (fresh code) | Reference pictures of a zone on a normal day (JPEG or PNG body, `?note=`). Kept until retired; never removed by retention |
| GET | `/zones/references/count` | `dashboard.view` | Pictures per zone |
| GET | `/weather` | `patrol.fly` or `dashboard.view` | The cached forecast (now and the next hours), `state` `none|fresh|stale`, `age_min`, credit, and each drone's limit problems |
| POST | `/weather/refresh` | `patrol.fly` or `alert.handle` | Fetches now (needs `TT_WEATHER`; a failure keeps the old forecast) |
| GET | `/planner/flight-plan?drone_id=&battery_pct=&temp_c=` | `patrol.fly` or `alert.handle` | Before take-off: flight minutes (less in the cold), the margin kept for the way back, and the zones that fit in priority order |
| GET | `/app/v1/imports/bookings-template.csv` | signed in | The CSV template |
| POST | `/imports/bookings?operator_account_id=&dry_run=true|false` | `site.settings` (fresh code) | The site lead uploads a company's bookings (CSV body). Every row gets the booking API's checks; columns not in the template are reported and not stored. `dry_run` changes nothing. |
| POST | `/app/v1/company/imports/bookings?site_id=&dry_run=` | `company.users` (fresh code) | A company uploads its own bookings (F-REG-3) |
| GET · PUT | `/imports/permit-mapping` | `site.settings` (PUT: fresh code) | Which permit-portal column holds what: `{operator_account_id, columns: {booking_ref, trek_date, participant_count, route, ...}, date_format, defaults}` (D48) |
| POST | `/imports/permits?dry_run=` | `site.settings` (fresh code) | Uploads the portal's export as it is, read through the saved mapping; `409 no_mapping` until it is set |
| GET | `/companies` | `site.settings` | Companies that book at this site (names only) |
| POST | `/break-glass` | support engineer | `{reason (10+ characters), hours: 1–4}`: asks for read-only access (T-ROLE-10) |
| GET | `/break-glass` | `dashboard.view` | Requests: active and pending first |
| GET | `/app/v1/break-glass/mine` | signed in | The caller's own requests |
| POST | `/break-glass/{id}/approve` · `/refuse` | `breakglass.grant` (fresh code) | Not on your own request |
| POST | `/break-glass/{id}/end` | the requester, or `breakglass.grant` | Ends access early |

While break-glass access is active the engineer has `dashboard.view`, `video.view`, `evidence.view`, `report.view` and `audit.view` at that site only, and every request that relies on it writes a `breakglass.access` audit event.

## 2.21 Added in the QA pass (December 2026)

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/sites/{id}/status` | `dashboard` or `pilot` | The status banner (T-OPS-4): `level` L0–L3 from the station (L4 when background checks stopped or the disk is full; the screen itself shows L4 when it can't reach the station), `reasons`, `checks` (background checks, disk, AI hardware, media server, drones, cloud link, clock) and `sync` |
| POST | `/sites/{id}/treks` | `config.edit` | Now also on the Treks page: schedule a trek on a published route |
| POST | `/sites/{id}/config/drafts/{draft}/routes/import` | `config.edit` | Now also takes `format: "kml"` (first LineString or gx:Track). Files up to 5 MB. Used by the Map page. |
| POST | `/sites/{id}/credentials/replace` | `checkin` | E-ID-3: new wristband for the person with `short_code`; the old one stops working. Idempotent by `id`. |
| POST | `/sites/{id}/incidents/{inc}/notifications/{n}/cancel` | `incident.manage` | E-ALT-3: cancel an SMS still waiting for signal. 409 `already_sent` once it has gone. |
| POST | `/sites/{id}/wearables/bind` · `/wearables/{d}/unbind` | `checkin` | Bind a GPS tracker to a trekker or a group (also in `/checkin/batch` as `device_bindings[]`). Unbound at check-out. |
| GET | `/sites/{id}/wearables` | `dashboard` | T-DEV-4: bound trackers with last heard and battery (codes only), and trackers heard but not bound |
| GET | `/metrics` | station itself or `TT_METRICS_TOKEN` | Prometheus text (T-OPS-6): requests by route template and status, request time, degradation level and sync queue per site |

## 2.22 Second look, recordings and review (D80)

| Method | Path | Perm | Purpose |
|---|---|---|---|
| GET | `/sites/{id}/patrols/{p}/recordings` | `video.view` | The patrol's recorded live video, one-minute pieces: `name`, `from`, `to`, `bytes` |
| GET | `/sites/{id}/patrols/{p}/recordings/{folder}/{file}` | `video.view` | One piece as MP4. Only the patrol's own pieces can be reached. Audited (`recording.view`) |
| GET | `/sites/{id}/second-looks?patrol_id=&limit=` | `dashboard` | Second looks, newest first: `status` (queued, running, done, failed, no_footage), `reason` (scan, timed, asked), `verdict {kind, text}` (go_to, recheck, clear, no_footage), `people` (most seen together; drives the verdict), `people_tracked` (D82: about how many different people), `people_live`, `expected`, `points` (confirmed falls), `frames`, `seconds_taken`; (D81) `size` analysed, `look_here` [{t, at, box, kind person|lying, conf, moving, movement, score, track_id, opinions [{model, conf}], agree}], `second_opinion_s`, `marks` |
| POST | `/sites/{id}/patrols/{p}/second-looks` | `dashboard` | `{minutes: 0–30, default 3}`: look again at the last few minutes now. Audited |
| GET | `/sites/{id}/patrols/{patrol}/uploaded-footage` | `dashboard.view` | (D81) The patrol's uploaded drone videos: `{id, filename, status, created_at, from, to, size, frames, people_tracked, people_together, look_here, second_opinion_s, marks}` (D82: about how many different people, and the most seen together); times and places are filled in once analysed |
| GET | `/sites/{id}/uploads/{upload}/video` | `video.view` | (D81) The uploaded video file for the replay (byte ranges supported). Audited `upload.view` |
| POST | `/sites/{id}/uploads/{upload}/marks` | `alert.handle` | (D81) As second-look marks, for an uploaded video; the frame for a drawn box is read from the upload itself. 409 until the upload is analysed; 422 for a time outside the recording |
| POST | `/sites/{id}/second-looks/{look}/marks` | `alert.handle` | (D81) `{answer: person|nobody, spot?: index into look_here, t: seconds since 1970, box?: [x1,y1,x2,y2] fractions}`. `person` raises a `person_marked` alert (warning); with `box`, the frame is saved as evidence (`evidence_id` on the mark) for training. Returns the look. Audited |
| GET | `/sites/{id}/review/queue?patrol_id=&limit=` | `alert.handle` | `{items, waiting}`: one unanswered snapshot per person or hazard track from the last 24 h, hazards first. Answer with `POST /labels` |
| GET | `/sites/{id}/observations/{o}/crop` | `evidence.view` | A JPEG close-up of the detection with its box drawn. Audited (`evidence.view`) |
| POST | `/sites/{id}/labels` | `alert.handle` | (Since D80) for a person observation, also recounts the zone checks of every scan the track was in; returns `scans_recounted` |

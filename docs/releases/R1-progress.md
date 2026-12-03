# Release R1 — Day-trek pilot: build progress

| | |
|---|---|
| **Release** | R1 Day-trek pilot (PRD §13, D66) |
| **Build** | `tt-server 0.1.0` + R1 steps 4–8 and the screens (`apps/web`) |
| **Date** | 3 December 2026 |
| **Status** | **In progress.** Steps 4–9 are built and tested in software, including the drone and video pipeline and the pilot web page. What needs your drones, footage or providers is listed under "Waiting for you". Step 9 (cloud sync, evidence upload, retention, webhooks, daily report, billing) is built and tested in software too. |

## Round 3 (3 December): cloud sync and booking companies (step 9)

| What | What it does |
|---|---|
| **Every change is recorded for sync** | Each write on the station also writes a sync record in the same transaction, automatically, with a hybrid clock stamp. Nothing has to remember to do it. |
| **Station ↔ cloud sync** (`tt-sync`) | Sends the station's changes to the cloud and fetches the cloud's (bookings, map versions). Safe to repeat: the same record twice is kept once. A record that can't be applied is set aside for review; the rest still go in. Offline is normal: everything waits and goes when the link is back. |
| **Conflict rules** | Facts (scans, GPS fixes, audit events, detections) never conflict. A booking's status only moves forward: a cancellation that reaches the site after check-in does not undo the check-in, and both sides get a "needs reconciliation" item. Two different incident changes made at the same moment on station and cloud flag the incident "needs review". |
| **Audit log** | Each machine keeps its own tamper-evident chain, so merging them never breaks either. |
| **Evidence upload** | Evidence frames go to the cloud after the event data, by content hash, in resumable chunks. A file that doesn't match its hash is refused. |
| **Retention** | A daily job on station and cloud. It needs the site's retention periods (there are no defaults); evidence held by an open incident is kept; evidence from a zone and day with a group of minors uses the shorter minimum; the station deletes only what the cloud already has (raw video excepted); deletions stay local; the audit log gets counts only. |
| **Webhooks for booking companies** | Status changes (checked in, on trail, checked out, cancelled, reconciliation) and incident notices (group code, zone, status only). Signed, retried for 24 h, sent once each, in order of when things happened. Only public https addresses are accepted. |
| **Daily report and billing** | `GET /api/v1/reports/daily` for each company (also as an opt-in `report.daily` webhook), `GET /api/v1/billing`, and a site billing view by payer for the site lead. |
| **Sync status on the dashboard** | Top bar: "Cloud: up to date", "Cloud offline · 23 waiting · oldest 2 h", or "Cloud link not set up". Hover for the last problem and files waiting. |

Proven by a test with two real databases: the station is offline for 24 hours while the trek goes on and the cloud cancels the booking and edits the incident; after reconnecting every scan, GPS fix (geometry exact), booking and evidence file matches, the conflict rules hold, and both audit chains verify.

**Waiting for you:** a cloud server to deploy to (any Linux host with Postgres + PostGIS). Enrol the station there as a `field_station` device and set `TT_CLOUD_URL`, `TT_SYNC_TOKEN` and `TT_NODE_ID` on the station. Retention periods per site (O5) must be entered before go-live.

## Round 2 (3 December): control-room operations and drones

### Step 8, the rest of it

| What | What it does |
|---|---|
| **Background worker** (`tt-worker`) | Every 15 s on the field station: runs the rules, pages for unacknowledged alerts, sends queued SMS with retries (1, 2, 4… up to 30 min apart), marks silent video streams as stalled, analyses uploaded footage. |
| **Unacknowledged alerts** | Sound at once, a red banner after 60 s, then the backup on the duty roster is paged (LAN and SMS) after 3 min. Sites can change the timings. |
| **No-fly** | One switch for the site with a reason (not allowed, weather, night). Zones then show "No drone check", never "Check overdue". GPS and scan checks carry on. |
| **Night rule** | After civil dusk (worked out for the site's position), zones show "No drone check (night)" and a patrol without a thermal camera can't start. |
| **Shift handover** | A summary of open alerts, incidents, silent checkpoint phones and no-fly. Taking over needs the summary you saw to still be current. |
| **Clock check** | A trek's first entry scan needs the station clock checked within 24 h. A gap over 60 s against GPS or the cloud is refused. |
| **Ready to start?** | A per-trek checklist: map, bookings, roster, agencies, clock, no-fly, drones, AI model, offline map, power, paper pack. It says plainly what is missing. |
| **Paper pack** | One printable page per trek: points with coordinates, checkpoint times, restricted areas, roster and agencies, each group's QR code, a radio log, an incident form and spare wristband codes. Used when the screens are down. |
| **Incident briefing** | A full-screen view for briefing the ground team. |
| **Installable screens** | The screens can be added to a home screen, and they open from cache when the station is unreachable, showing the last data "as of hh:mm". |

### Step 7: drones and video

| What | What it does |
|---|---|
| **Drone profiles** | Potensic Atom 2 (nano, no telemetry: approximate positions) and DJI Avata 360 (micro, `.SRT` telemetry: exact positions after upload; single-lens until `.OSV` conversion is solved). Each has a lens, a flight time and weather limits. The limits are cautious defaults (no rain, wind ≤ 8 m/s, 0–40 °C) until copied from the manuals, and the screens say so. |
| **Patrol start checks** | Blocked, with the reason in plain words, when: the drone's UIN is missing or expired (micro and above), the pilot certificate is missing or expired, the site's flying permission is missing or expired, goggles are used without a named observer, no-fly is set, it's after dusk without thermal, the weather is outside the limits, or no battery level was entered. |
| **Getting video in** | Each patrol gets its own RTMP, RTSP and SRT address with a QR code, for DJI Fly or an approved relay app. The address stops working when the patrol ends. Or the station captures an HDMI capture card or a window (your Avata setup on the MacBook: `avfoundation:0`). The media server is MediaMTX (MIT licence): `tt-vision mediamtx-config` writes its configuration, and it asks our server before accepting any stream. |
| **Analysis** | Frames are decoded at 5 per second. If the station falls behind, old frames are dropped rather than queued, so the boxes never drift further behind the picture. Each drone app's on-screen controls are masked out. A tracker counts each person once across frames. |
| **Detector** | One interface for any model. Models come from a registry file with a SHA-256 for each model file. A release build refuses any model not under Apache-2.0, MIT or BSD, and refuses the test detector. **The person model isn't chosen yet** (that needs your footage benchmark). Until then the station runs a test detector that finds red marker boards, which also serves for the ground-marker accuracy check. An ONNX runner for a YOLO-style model is written and ready. |
| **Placement** | With telemetry, a ray is cast through the lens to the ground (fine, about ±4 m at 50 m height). With position only, the camera is assumed to point straight down (coarse). With nothing, the pilot's **Start scan** places the sighting at the instructed point with a wide radius, labelled "approximate". Restricted-area and off-trail alerts from the drone fire only when the sighting is beyond its error radius, so an approximate position can't cause a false critical alert. |
| **`.SRT` uploads** | Upload after landing (resumable, so a dropped Wi-Fi connection doesn't restart it). An `.SRT` on its own re-places that flight's live sightings, keeps the old positions in history and recounts the zone checks. A video with its `.SRT` is analysed frame by frame with exact positions, and its counts replace the live ones. `.OSV` 360° files are refused with an explanation (conversion open, TQ8). |
| **Zone checks and rules** | Start scan → Scan done → "whole zone / most of it / only part". The check counts unique people seen in that zone. Fewer than expected shows amber on the zone (not an alert). Fewer than expected in two good checks in a row raises a group-separation warning (closed trails only). More than 25 people per 100 m of trail raises a crowding warning. |
| **Planner** | Suggests the next zone: overdue zones first, then zones with open alerts or with groups expected now. Two drones are never sent to the same zone. It estimates the battery left from the level entered at the start (with a cold-weather factor) and says "return and land" when the next zone plus the way back won't fit with a 20% margin. |
| **Pilot web page** (`/pilot.html`) | For phone, tablet or laptop: start a patrol (drone, video route, observer, battery, weather), the stream address with a QR code and copy buttons, the next zone in large type (height, camera angle, scan time, expected groups), Start scan, "I'm elsewhere: scan here", Scan done with coverage, Skip with a reason, battery update, footage upload with progress, end patrol. A no-fly or low-battery warning shows at the top. |
| **Dashboard: Drones** | Each live patrol with its video (WebRTC through the station) and AI boxes drawn over it, how far behind the AI is, the battery estimate, and **Start scan for the pilot**. Also the zones queue, the site's drones with registration and limits, and "Add a drone" for site leads. |
| **Dashboard: map** | Drawn from the site's own map data, so no internet or map tiles are needed: the trail coloured by zone status, checkpoints, entry and exit, restricted areas, groups' latest GPS, drone sightings (with a dashed ring when approximate) and where the drone is checking. |

| Pilot page (phone) | Dashboard: drones | Dashboard: map |
|---|---|---|
| ![Pilot](screens/pilot-instruction-phone.png) | ![Drones](screens/dashboard-drones-desktop.png) | ![Map](screens/dashboard-map.png) |

### Waiting for you (drones, footage, providers)

These parts are written and tested with synthetic video, but they can only be finished with your hardware:

| Item | What's needed | What's built |
|---|---|---|
| Live video from the Avata 360 | Install MediaMTX on the MacBook (the sandbox here couldn't run it), plug in the HDMI capture card, run device check V1 | Config generator, auth hook, capture input, WebRTC playback route |
| Live video from the Atom 2 | Try relay apps with Potensic Eve (V2); add the ones that work to the site's approved list | Stream addresses, QR, crop mask |
| Crop masks | Measure the DJI Fly and Potensic Eve on-screen controls on real recordings | Starting masks for both apps |
| Lens and placement accuracy | Fly over surveyed ground markers (T-GEO-4) and compare | Ray-casting, lens profiles, marker detector |
| `.SRT` field names | Check a real Avata 360 `.SRT` file against the parser | Parser for current and older DJI formats |
| Weather limits | Copy from each drone's manual | Cautious defaults, flagged on screen |
| Person model | Footage benchmark, then choose a permissive model | Registry, licence gate, ONNX runner, evaluation-ready |
| "Boxes within 1 s" on the station | Measure with the chosen model on the station laptop | Measured here: 42 ms (p95) with the test detector |
| SMS provider | Choose one (TQ1) | Provider interface, retries; "log" provider for now |


## Built in this round

| Step | What you can now do (through the API) | Tests |
|---|---|---|
| **4 Map and site setup** | Draft a map version; draw zones once per site and share them between routes; add routes (or import GPX/GeoJSON), entry, exit, turnaround and camp points, checkpoints, restricted, hazard, allowed and populated areas; split a route into zones automatically (reusing zones it already runs through); publish with a check list ("zones cover only 60% of the route", "checkpoint 2 km off the route", "no exit point"). Publishing needs a site lead and a fresh authenticator code. | 10 |
| **5 Bookings and check-in** | Booking platforms send bookings with an API key. Personal data, unknown fields, missing consent for minors and mismatched group sizes are rejected with field-level errors, and repeated requests return the stored answer. Guides check groups in offline-safe batches: system group codes unique across companies (G-1, G-2…), trekkers and staff, wristbands, walk-in and provisional bookings, a supervisor PIN for extra people, company guides limited to their own groups. Checkpoint scans (duplicates within 60 s merged), check-out at any exit (wristbands stop working), leader GPS sharing from the Tracker App until the group checks out. | 12 |
| **6 Tracking rules** | The system raises: **late** at a checkpoint (or "1 of 2 not scanned"), **off the trail** by GPS (not in viewpoints or camps), **not moving** (with the viewpoint's time limit), **off the trail and not moving** (critical), **inside a restricted area** (critical). An ongoing problem stays one alert, and its severity only rises. **Turn back**: escort rule, operator approval when there's no escort, an alert for unwell or injured, warning if the main group is left without a guide, and a late alert on the return leg. **Trek close** is blocked until everyone is accounted for; billing counts trekkers only (not staff), with extras recorded. | 10 |
| **8 Alerts and escalation** | Operators acknowledge, dismiss (a reason is required), ask for another drone look, or **escalate**. Escalation creates incident INC-0001…, the only way an incident can exist (enforced by an automated architecture test). Radio script with 5-decimal coordinates and the nearest landmark ("about 390 metres north of Checkpoint 1"); "read out" marks the team as told. Incident steps are protected against two operators overwriting each other; going back a step needs a note. SMS queued only to the site's duty roster; outside-agency handover summary and record. Open incidents block trek close. | 8 |

### Screens (new)

| Screen | Who | What it does now |
|---|---|---|
| **Operator dashboard** (`/`) | Operators, site leads | Log in with password and authenticator code. Overview: people on the trail, open alerts and incidents, groups today. Alerts: acknowledge, dismiss (a reason is required), look again, escalate, and approve or refuse a turn back without an escort. Incident page: radio script in large type with coordinates and the nearest landmark, "I have read this out", next step, resolved / evacuated / false alarm, SMS to the duty roster, handover to an outside agency. Treks: close, or a list of exactly who is still unaccounted for. Works on desktop, tablet and phone. |
| **Checkpoint App** (`/checkpoint.html`) | Guides, on a shared phone | Set up once with the device code, then guide name and PIN. Loads the day list and keeps working offline. Check in a booked, walk-in or "booked but not listed yet" group: trekkers, guides, porters and cooks, minors consent, entry point, wristbands by camera scan or typed, or new codes for blank bands. More trekkers than booked needs a supervisor name and PIN. Scans at checkpoints and camps, check-out at an exit, turn back with escort and reason. Everything waits on the phone without signal and sends by itself when signal returns; refusals are shown in plain words. |
| **Tracker App** (`/tracker.html`) | Group leaders, own phone | Start from a wristband code (no name, number or account). Sends the group's position every 30 seconds, keeps positions on the phone without signal, keeps the screen awake where the browser allows, stop button. Stops by itself when the whole group checks out. |

**What the screens don't do yet, on purpose:**
- No "all systems working" banner: the health check behind it isn't built, so the screens show "Updated hh:mm" and say plainly when the field station can't be reached.
- The map card says "Offline map not loaded" until offline map packs exist. Locations are coordinates plus the nearest landmark.
- Screens refresh every 10 seconds. Live push comes later.
- Alerts from GPS and scans show text only. The drone photo box appears only when there is drone evidence (step 7).
- A web page can't share location reliably with the phone locked. The Tracker App says so. A native app is a later decision.

| Dashboard (desktop) | Incident and radio script | Checkpoint App check-in | Tracker App |
|---|---|---|---|
| ![Dashboard](screens/dashboard-overview-desktop.png) | ![Incident](screens/dashboard-incident-desktop.png) | ![Check-in](screens/checkpoint-checkin-phone.png) | ![Tracker](screens/tracker-sharing-phone.png) |

Tablet and phone layouts: [tablet](screens/dashboard-overview-tablet.png), [phone](screens/dashboard-overview-phone.png).

**Also in this round:**
- Migrations 2 and 3: stable route IDs, operator sites, retry records, Tracker App sessions, alert titles.
- `tt-admin` can now create trekking companies, link them to sites and issue API keys.
- TRD T-ALT-1 updated, because a test exposed a gap: an ongoing problem now stays one alert even if the rules pause for a while.
- A late alert now carries where the group was **last known** to be (latest GPS, or else its last scan point). The radio script says "Last known position: about 560 metres north-west of Stream crossing", so the team knows where to start looking.
- Approving or refusing a turn back closes the "approve or refuse" alert. The unwell or injured alert stays open for the operator.
- `python -m tt_server.demo` builds a demo site for acceptance testing (see below).

## QA

| Check | Result |
|---|---|
| Server tests | **116 passed**, 0 failed (round 3 added 15: sync round trip, conflicts, blob upload, webhooks, billing, daily report, retention) |
| Browser tests (round 3) | **33 passed** again, now also checking the sync status in the top bar |
| Browser tests (round 2) | **33 passed**, adding: alert banner, zones, no-fly, readiness and paper pack, shift handover, incident briefing, pilot weather refusal, patrol start, live analysis of a synthetic video feed through Start scan to a counted zone, Drones page with live boxes, map with a drone sighting, end patrol |
| Browser tests (round 1) | **21 passed** against a real server and database: login refusal, alerts and all actions, escalation, radio script, incident steps, SMS, handover, blocked trek close, phone setup and PIN, supervisor approval, check-in with wristbands, offline scans sent on reconnect, unknown wristband message, turn back and approval, Tracker App start/stop, check-out, checked-out wristband refused, tablet and phone layouts without sideways scrolling, no script errors |
| Lint | Clean |
| Every migration applies, matches the models and rolls back | Yes |
| GitHub Actions CI | **Passed on every commit** through steps 4, 5, 6 and 8 (`faf74c7`). A new `web` job builds the screens and runs the browser tests on every push. |

**Bugs found by tests and fixed in this round:**
1. Spatial checks passed geometries back into PostGIS in a form it couldn't read. All map calculations now run in SQL.
2. A trek's end date ignored its start time.
3. Alerts had no stored title, so the dashboard couldn't say what happened.
4. An ongoing problem could become a second alert after a pause in rule evaluation.
5. The radio script's "nearest landmark" searched every site's checkpoints.
6. A late alert had no position, so its radio script had no coordinates (found by the browser test).
7. Dropdowns on the Checkpoint App read out their selected option as part of their name to screen readers (found by the browser test).
8. Alert cards showed an empty "Drone photo" box for GPS alerts, suggesting a photo that doesn't exist.

## Still to do in R1

| Area | Status |
|---|---|
| **Screens:** operator dashboard, Checkpoint App, Tracker App | **Built** (see above) |
| Pilot web page (Start scan, patrol list) | **Built** (round 2) |
| Admin screens (map drawing, users, devices) | Not started; `tt-admin` and the API page cover these for now |
| **Drone and video (step 7)** | **Built in software** (round 2); see "Waiting for you" for the parts that need the drones |
| **Background rule runner** on the field station | **Built** (`tt-worker`) |
| Attention paging, shift handover, no-fly flag, weather limits, readiness check, paper pack | **Built** (round 2). The read-only replica is a cached view on each screen; a separate replica device comes with sync. |
| **Cloud (step 9):** sync between station and cloud, evidence upload, retention, partner webhooks, daily report, billing endpoint | **Built** (round 3). Day-partitioned tables wait until real data volumes are known. |
| Offline map packs | Not started |

## How to try it now (acceptance testing)

**Start it** (a developer does this once):
```bash
cd apps/web && npm ci && npm run build
cd ../server && uv sync && uv run alembic upgrade head
uv run python -m tt_server.demo --out demo.json      # prints logins, PIN, device code and wristband codes
TT_WEB_DIST=../web/dist uv run uvicorn tt_server.api.app:app --host 0.0.0.0 --port 8000
uv run tt-worker                                      # second terminal: rules, paging, SMS, uploads, retention
# With a cloud server: TT_CLOUD_URL=… TT_SYNC_TOKEN=… TT_NODE_ID=field:site-01 uv run tt-sync
# For drones: install MediaMTX, then
TT_MEDIA_HOST=<laptop-ip> uv run tt-vision mediamtx-config > mediamtx.yml && mediamtx mediamtx.yml
# For a capture card instead of streaming, after the pilot starts the patrol:
uv run tt-vision capture --source <video_source_id shown on the Drones page>
```
The demo site has a 3 km trail with a forest gate, two checkpoints (Stream crossing, Ridge top), a village road exit and a cliff edge. A trek started an hour ago. Group G-1 (Trek Co, 3 trekkers and a guide) is on the trail, late at Stream crossing and off the trail. Booking BK-102 (Hill Walkers, 4 people) hasn't arrived yet. Add the printed authenticator secrets to an authenticator app.

**Phones need HTTPS.** Browsers only let a page use location and the camera on `https://` (or on the laptop itself). For phones on the same Wi-Fi, make a local certificate once with [mkcert](https://github.com/FiloSottile/mkcert) (`mkcert -install && mkcert <laptop-ip>`), install its root certificate on the phones, and add `--ssl-keyfile <laptop-ip>-key.pem --ssl-certfile <laptop-ip>.pem` to the uvicorn command. Without it, check-in by typing codes still works, but camera scanning and the Tracker App won't.

**Try these on a laptop, a tablet and two phones on the same Wi-Fi** (open `https://<laptop-ip>:8000`):

| # | Who | Do this | You should see |
|---|---|---|---|
| 1 | Operator, laptop | Open `/`, log in as `demo-operator` | Two alerts for G-1: late at Stream crossing, off the trail |
| 2 | Operator | Alerts → Acknowledge the off-trail alert | It's marked Acknowledged and stays on the list |
| 3 | Operator | Escalate the late alert | Incident INC-0001 opens with a radio script giving the last known position |
| 4 | Operator | Read it out, then "I have read this out", then "Mark: Team on the way" | Progress moves to each step with the time |
| 5 | Operator | Tick yourself under SMS, Queue SMS; choose the forest office, Record handover | "SMS queued" and "Handed to Forest range office by radio" |
| 6 | Guide, phone 1 | Open `/checkpoint.html`, enter the device code, log in as `demo-guide` with the PIN | "Day list loaded" and "Everything sent" |
| 7 | Guide | Check in BK-102 with 5 trekkers (one more than booked) | Asks for a supervisor; `demo-site-lead` with the PIN approves |
| 8 | Guide | Fill empty with new codes, Check in 6 people | Under Recent: "done, group G-2" |
| 9 | Guide | Turn on airplane mode, Scan tab, scan a wristband at Stream crossing | "1 waiting to send". Turn airplane mode off: "Everything sent" |
| 10 | Guide | Turn back two G-2 trekkers with no escort, reason Tired | "No escort: the control room must approve" |
| 11 | Operator | Alerts → Approve turn back | The approval alert leaves the list |
| 12 | Leader, phone 2 | Open `/tracker.html`, type a wristband code from the demo output, Start sharing; allow location | Your position and "Waiting to send: None" |
| 13 | Guide | Check out that wristband at Village road | Tracker App: once the whole group is out, sharing stops by itself |
| 14 | Operator | Treks → Close trek | Refused, with a list of who is still on the trail |
| 15 | Anyone | Repeat 1 on a tablet and a phone | Same information, no sideways scrolling |
| 16 | Pilot, phone | Open `/pilot.html`, log in as `demo-pilot`, choose Atom 2, wind 12 | Refused: "Wind 12 m/s is above the 8 m/s limit" |
| 17 | Pilot | Wind 3, Start patrol | The next zone, with height, camera angle and expected groups, plus a stream address and QR code |
| 18 | Pilot, with the drone | Point the relay app or DJI Fly at the address (or choose the capture card) | "Video arriving"; on the dashboard's Drones page the video with boxes |
| 19 | Pilot | Fly to the point, Start scan, Scan done, "The whole zone" | "Zone 1 checked: N seen, M expected"; the map colours Zone 1 |
| 20 | Pilot | After landing, upload the Avata video and its `.SRT` together | "Done: N sightings"; the map shows them without the dashed ring |
| 21 | Operator | Set no-fly (weather) | Pilot page: "No flying: land now"; zones show "No drone check" |

Write down anything confusing, slow or wrong, with the step number. The automated version of these steps runs with `apps/web/e2e/run.sh`.

The API page at `/docs` still works for anything without a screen yet (drawing maps, users, devices).

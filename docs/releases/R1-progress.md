# Release R1 — Day-trek pilot: build progress

| | |
|---|---|
| **Release** | R1 Day-trek pilot (PRD §13, D66) |
| **Build** | `tt-server 0.1.0` + R1 steps 4, 5, 6 and 8, and the first screens (`apps/web`) |
| **Date** | 2 December 2026 |
| **Status** | **In progress.** Map setup, bookings, check-in, GPS/scan rules and the escalation workflow are built and tested, and now have screens: the operator dashboard, the Checkpoint App and the Tracker App. The drone/video pipeline (with the pilot web page) and cloud sync are still to come. R0 is still waiting on the drone checks. |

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
| Server tests | **72 passed**, 0 failed (29 from R0 + 43 new) |
| Browser tests (`apps/web/e2e`) | **21 passed** against a real server and database: login refusal, alerts and all actions, escalation, radio script, incident steps, SMS, handover, blocked trek close, phone setup and PIN, supervisor approval, check-in with wristbands, offline scans sent on reconnect, unknown wristband message, turn back and approval, Tracker App start/stop, check-out, checked-out wristband refused, tablet and phone layouts without sideways scrolling, no script errors |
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
| Pilot web page (Start scan, patrol list) | Comes with step 7, because it needs the patrol planner |
| Admin screens (map drawing, users, devices) | Not started; `tt-admin` and the API page cover these for now |
| **Drone and video (step 7):** media server, relay intake, crop masks, AI counting, `.SRT` uploads, approximate placement, zone checks, patrol planner | Not started; the live paths and AI model depend on your R0 checks V1–V5 and footage |
| **Background rule runner** on the field station (rules currently run on request) | Not started |
| Attention paging, shift handover, no-fly flag, weather limits, readiness check, paper pack, read-only replica | Not started |
| **Cloud (step 9):** sync between station and cloud, evidence upload, retention and day-partitioned tables, partner webhooks, daily report, billing endpoint | Not started |
| Offline map packs | Not started |

## How to try it now (acceptance testing)

**Start it** (a developer does this once):
```bash
cd apps/web && npm ci && npm run build
cd ../server && uv sync && uv run alembic upgrade head
uv run python -m tt_server.demo --out demo.json      # prints logins, PIN, device code and wristband codes
TT_WEB_DIST=../web/dist uv run uvicorn tt_server.api.app:app --host 0.0.0.0 --port 8000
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

Write down anything confusing, slow or wrong, with the step number. The automated version of these steps runs with `apps/web/e2e/run.sh`.

The API page at `/docs` still works for anything without a screen yet (drawing maps, users, devices).

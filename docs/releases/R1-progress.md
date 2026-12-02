# Release R1 — Day-trek pilot: build progress

| | |
|---|---|
| **Release** | R1 Day-trek pilot (PRD §13, D66) |
| **Build** | `tt-server 0.1.0` + R1 steps 4, 5, 6 and 8 (server and APIs) |
| **Date** | 2 December 2026 |
| **Status** | **In progress.** The server side of map setup, bookings, check-in, GPS/scan rules and the escalation workflow is built and tested. Screens, the drone/video pipeline and cloud sync are still to come. R0 is still waiting on the drone checks. |

## Built in this round

| Step | What you can now do (through the API) | Tests |
|---|---|---|
| **4 Map and site setup** | Draft a map version; draw zones once per site and share them between routes; add routes (or import GPX/GeoJSON), entry, exit, turnaround and camp points, checkpoints, restricted, hazard, allowed and populated areas; split a route into zones automatically (reusing zones it already runs through); publish with a check list ("zones cover only 60% of the route", "checkpoint 2 km off the route", "no exit point"). Publishing needs a site lead and a fresh authenticator code. | 10 |
| **5 Bookings and check-in** | Booking platforms send bookings with an API key. Personal data, unknown fields, missing consent for minors and mismatched group sizes are rejected with field-level errors, and repeated requests return the stored answer. Guides check groups in offline-safe batches: system group codes unique across companies (G-1, G-2…), trekkers and staff, wristbands, walk-in and provisional bookings, a supervisor PIN for extra people, company guides limited to their own groups. Checkpoint scans (duplicates within 60 s merged), check-out at any exit (wristbands stop working), leader GPS sharing from the Tracker App until the group checks out. | 12 |
| **6 Tracking rules** | The system raises: **late** at a checkpoint (or "1 of 2 not scanned"), **off the trail** by GPS (not in viewpoints or camps), **not moving** (with the viewpoint's time limit), **off the trail and not moving** (critical), **inside a restricted area** (critical). An ongoing problem stays one alert, and its severity only rises. **Turn back**: escort rule, operator approval when there's no escort, an alert for unwell or injured, warning if the main group is left without a guide, and a late alert on the return leg. **Trek close** is blocked until everyone is accounted for; billing counts trekkers only (not staff), with extras recorded. | 10 |
| **8 Alerts and escalation** | Operators acknowledge, dismiss (a reason is required), ask for another drone look, or **escalate**. Escalation creates incident INC-0001…, the only way an incident can exist (enforced by an automated architecture test). Radio script with 5-decimal coordinates and the nearest landmark ("about 390 metres north of Checkpoint 1"); "read out" marks the team as told. Incident steps are protected against two operators overwriting each other; going back a step needs a note. SMS queued only to the site's duty roster; outside-agency handover summary and record. Open incidents block trek close. | 8 |

**Also in this round:**
- Migrations 2 and 3: stable route IDs, operator sites, retry records, Tracker App sessions, alert titles.
- `tt-admin` can now create trekking companies, link them to sites and issue API keys.
- TRD T-ALT-1 updated, because a test exposed a gap: an ongoing problem now stays one alert even if the rules pause for a while.

## QA

| Check | Result |
|---|---|
| Server tests | **69 passed**, 0 failed (29 from R0 + 40 new) |
| Lint | Clean |
| Every migration applies, matches the models and rolls back | Yes |
| GitHub Actions CI | Passed on every commit up to step 6; the step 8 commit was still running when these notes were written (check the repository's Actions tab) |

**Bugs found by tests and fixed in this round:**
1. Spatial checks passed geometries back into PostGIS in a form it couldn't read. All map calculations now run in SQL.
2. A trek's end date ignored its start time.
3. Alerts had no stored title, so the dashboard couldn't say what happened.
4. An ongoing problem could become a second alert after a pause in rule evaluation.
5. The radio script's "nearest landmark" searched every site's checkpoints.

## Still to do in R1

| Area | Status |
|---|---|
| **Screens:** operator dashboard, Checkpoint App, pilot web page, Tracker App | Not started (built on `packages/ui`) |
| **Drone and video (step 7):** media server, relay intake, crop masks, AI counting, `.SRT` uploads, approximate placement, zone checks, patrol planner | Not started; the live paths and AI model depend on your R0 checks V1–V5 and footage |
| **Background rule runner** on the field station (rules currently run on request) | Not started |
| Attention paging, shift handover, no-fly flag, weather limits, readiness check, paper pack, read-only replica | Not started |
| **Cloud (step 9):** sync between station and cloud, evidence upload, retention and day-partitioned tables, partner webhooks, daily report, billing endpoint | Not started |
| Offline map packs | Not started |

## How to try it now (technical UAT)

There are no screens yet, so trying it means using the built-in API page:

1. Start the server (`apps/server/README.md`) and open `http://127.0.0.1:8000/docs`.
2. With `tt-admin`:
   - create a site;
   - create a site-lead user and add the printed code to an authenticator app;
   - create a guide with a PIN, and enrol a checkpoint device;
   - create a trekking company, link it to the site, and issue an API key.
3. On the API page:
   - log in;
   - draft a map, add a route, split it into zones, add entry and exit points, and publish;
   - schedule a trek;
   - send a booking with the API key;
   - check the group in;
   - send a GPS point 400 m off the trail from the Tracker App session;
   - run the rules;
   - escalate the alert and read the radio script.

Non-technical acceptance testing starts once the first screens exist.

# Trekker Tracker — Product Requirements Document

| | |
|---|---|
| **Product** | Trekker Tracker (also called "Trekking Tracker" in early notes) |
| **Document** | Product Requirements Document (PRD), v0.9 draft |
| **Date** | 2 December 2026 |
| **Source** | Product discovery conversation, 13 Aug 2026 – 2 Dec 2026 |
| **Status** | Draft. Decisions D1–D82 below are confirmed (D67–D82 record as-built choices and later additions). Section 14 lists the few items still open. |

---

## 1. Summary

Trekker Tracker is an **integrated trekking safety platform**. It combines trek registrations, GPS and checkpoint data, and AI analysis of drone video. Its job is to answer one question continuously for a trekking route:

> **"Are the people where they're supposed to be, and are they safe?"**

Today, drones on trekking and pilgrimage routes are mostly used **after** something has gone wrong (someone is reported missing, then a drone searches). Trekker Tracker is **proactive**. It patrols a known route, compares what it sees with what it expects, and flags problems (someone off-route, someone not moving, a group that has split up, a trekker overdue at a checkpoint) **before** they turn into a rescue.

The platform does **not depend on any particular drone**. A trekking operator should be able to start with a consumer drone they already own (for example a Potensic Atom 2 or a DJI Avata 360, our test drones) and get real value. More capable hardware (SDK-controllable drones, thermal cameras, enterprise drones with docks) unlocks more automation, but none of it is required.

**Business model:** Trekker Tracker is delivered as a **managed service**. Our own service team runs the drones and the command centre at each site. Trekking operators pay **per trekker / per trek**. Because the software works with any drone, the service team can use low-cost consumer drones where they're enough, and use thermal or enterprise hardware only where a site needs it.

---

## 2. Problem and opportunity

### 2.1 Problem
- Trekkers get lost, separated from their groups, injured, or stranded on forest and mountain trails, often in areas with no mobile coverage.
- Authorities usually find out only when someone is reported missing or overdue, and by then the search area is large.
- In Karnataka, recent incidents led the Forest Department to require permits, guides and GPS-based monitoring on notified trails, and to start drone surveillance of pilgrim routes (MM Hills). The need is real and is already being acted on locally, but with ad-hoc tools.

### 2.2 What exists today
| Product | What it mainly does | Gap relative to Trekker Tracker |
|---|---|---|
| Eagle Eyes Pilot | Real-time computer vision for drone search and rescue, on DJI/Android | Reactive (finds missing people); no route, registration or checkpoint model |
| DroneSAR | Automated aerial search patterns for first responders | Incident response, not continuous monitoring |
| TEXSAR ADIAT | AI analysis of UAV imagery and live streams | Analysis tool only; no operations workflow |
| ClearSpot | AI inspection and object detection with DJI | General inspection, not trekking-specific |
| DroneSense, DJI FlightHub 2, Skydio | Enterprise public-safety and fleet platforms | Expensive, enterprise-hardware focused |

**The gap:** Detecting a person from a drone is a solved problem. What is missing is the **operational workflow around a trekking route** (registered trekkers, expected positions, zones, checkpoints, patrols, alerts, escalation), delivered on **affordable consumer hardware**.

---

## 3. Goals and non-goals

### 3.1 Goals (Phase 1)
1. Let an operator define a trekking route, its corridor, zones, checkpoints and restricted areas on a map.
2. Import trek registrations from booking platforms **without personal data**.
3. Combine GPS, checkpoint scans, group information and drone detections into one live picture of each trek.
4. Analyse drone video (live and recorded) to detect people and the safety conditions listed in Section 7.
5. Raise alerts with evidence and confidence, and support a human-approved escalation workflow.
6. Keep working with no internet connection, and sync automatically when a connection comes back.
7. Work with consumer drones from day one, with deeper integration where the hardware allows.

### 3.2 Non-goals (Phase 1)
- Building or selling drone hardware.
- Facial recognition or any biometric identification of individuals.
- Storing names, phone numbers, email addresses or other personal data of trekkers.
- Fully autonomous emergency escalation. A human always approves escalation.
- Separate apps for ground teams and trekkers (Phase 2 responder app). Phase 1 has one operator dashboard plus company and authority views, with scoped roles (D45, D61).
- Sites without drone permission (D50).
- Mass-pilgrimage crowd mode (D53).
- Guaranteeing autonomous or continuous flight on hardware that cannot support it.
- Long-endurance (4–8 hour, solar-assisted) continuous-surveillance aircraft. These are **out of scope** (D24).
- Satellite communications at the base (D16 chose radio, SMS and an on-site team). Camps on multi-day treks do use a satellite messenger (D56).

---

## 4. Confirmed product decisions

| # | Topic | Decision |
|---|---|---|
| D1 | What the product is | **Integrated trekking intelligence platform**: registration, GPS, drones, AI, ground teams, emergency response and analytics in one system |
| D2 | Who uses it | **One shared dashboard in Phase 1** (no per-role dashboards yet). *Amended by D45 and D61: one operator dashboard, plus company and authority views, with scoped roles.* |
| D3 | How trekkers are tracked | **GPS plus drone visual detection**; not every trekker has to install an app |
| D4 | Drone role | **All operating models**: manual periodic patrols, scheduled autonomous waypoint patrols, and continuous surveillance, depending on the drone and budget. *Updated by D24: continuous surveillance means docked drones only; long-endurance aircraft are out of scope.* |
| D5 | Drone compatibility | **Tiered**: basic video compatibility for many drones, deeper SDK integration where available, full autonomy for enterprise drones |
| D6 | Thermal imaging | **Optional**, used when the connected drone has a thermal camera |
| D7 | AI detections | **All 12 capabilities** in Section 7, each with a confidence score and human verification |
| D8 | Video analysis | **Both live and periodic** (recorded clips and images) |
| D9 | Connectivity | **Offline-first with automatic sync** |
| D10 | Emergency response | **Alert operator, optionally re-inspect with the drone, notify ground team**, all with **human confirmation before escalation** |
| D11 | Trekker identification | **Hybrid**: phone GPS, QR/NFC at checkpoints, optional wearables, group/leader tracking, and drone visual detection. No facial recognition. |
| D12 | Registration | **Imported from existing booking platforms, with no personal data** |
| D13 | Dashboard layout | **All-in-one command centre** with configurable panels |
| D14 | Number of sites | **Multiple sites from the start**, each with its own control room and operators |
| D15 | Who runs operations | **Our own service team** (pilots and operators) |
| D16 | Off-grid alerting | **Handheld radio** (software prompts the operator), **SMS/push when any signal exists** (queued otherwise), and **ground team stationed at the control point**. *Amended by D56: camps also use LoRa and a satellite messenger.* |
| D17 | Commercial model | **Per trekker / per trek**, paid by the **trekking operator** |
| D18 | Pilot location | **A trail in Karnataka** (exact trail to be named) |
| D19 | Permissions | **Shared**: our team handles drone registration (Digital Sky) and remote pilot certificates; the site authority grants access to the area |
| D20 | Cloud hosting | **India region** of a major cloud provider |
| D21 | Field station hardware | **Not fixed**. Must run on GPU laptops, edge AI boxes and CPU-only laptops; choose after testing. **Amended by D74:** any standard laptop or desktop (Linux, macOS, Windows) |
| D22 | Booking intake | **Our own booking API** (booking platforms push to us) from day one |
| D23 | Evidence retention | **Configurable per customer** |
| D24 | Long-endurance drones | **Out of scope** |
| D25 | Wearables | **In the first pilot**; device type not chosen, so build a generic device adapter |
| D26 | AI model licence | **Decide later**. Models sit behind a swappable interface; licence chosen before launch. **Settled by D39 and D74:** permissive licences; D-FINE small for the pilot |
| D27 | Product name | **Trekker Tracker** |
| D28 | More people than booked at check-in | **Supervisor override**: extras get Trekker IDs and are tracked; flagged for billing reconciliation |
| D29 | Planned group split on trail | **Guide splits the group in the app**; the new sub-group gets its own expected position |
| D30 | Known off-trail spots (viewpoints, toilets, streams) | **Allowed areas with a time limit**: no off-route alert inside them, but a stationary alert if someone stays longer than the limit |
| D31 | Closing a trek with unaccounted trekkers or open incidents | **Blocked** until every trekker is resolved with a reason and every incident is closed |
| D32 | Unacknowledged high-severity alert | **Escalating sound and full-screen banner, then a page to a backup staff member's phone.** Staff only, never rescue teams |
| D33 | Shift handover | **Required handover screen** that the incoming operator must acknowledge |
| D34 | Flying temporarily not allowed | **Site-wide no-fly flag** with a reason; zones show "aerial unavailable" instead of stale |
| D35 | Field station clock wrong | **Block trek start** if the clock is off by more than 60 seconds |
| D36 | Drone sees fewer people than expected | **Count-mismatch warning** (not "clear", not a full alert); planner suggests a re-check |
| D37 | Field station fails completely | **All three backups**: printed paper pack, read-only copy on a staff phone/tablet, and a spare field station |
| D38 | Booking not yet on an offline field station | **Provisional registration** (head count only), matched to the cloud booking on next sync |
| D39 | AI detection model licence | **Permissive-licence models only** (e.g. Apache-2.0, MIT, BSD), fine-tuned on aerial footage. No AGPL or paid-licence models. Training data must also allow commercial use. |
| D40 | Zones and shared trail sections | **Zones are drawn once per site** as map sections. Routes pass through them. Expected people in a zone = all groups from all routes and companies added up. Drone checks compare zone totals. |
| D41 | People who aren't our trekkers | **Each site is set as a closed or open trail.** Closed: only registered people expected, so drone alerts apply to anyone seen. Open: others are normal (locals, vendors, pilgrims); the drone is used for crowding, hazards and searches, and our people are tracked mainly by GPS and scans. |
| D42 | Villages, farms, shrines, tea stalls | **Populated areas** drawn on the map. People seen inside are not counted and never trigger off-route or stationary alerts. GPS and scans still work there. |
| D43 | Guides, porters, cooks, mule handlers | **Staff are anonymous group members** with a role and a wristband. Counted in expected numbers and safety rules. Not billed. |
| D44 | Animals | **One fixed list of dangerous wildlife** raises alerts (elephant, leopard, tiger, bear, gaur). All other animals (mules, ponies, yaks, cattle, dogs) are ignored. |
| D45 | What trekking companies see | **Per-company view in Phase 1:** each company logs in and sees only its own bookings, groups, progress and incident notices. Never other companies' groups, raw alerts or evidence. |
| D46 | Telling a company about an incident | **Short notice after an operator escalates**, in the company view and by webhook (booking reference, zone, status). No photos, evidence or details. |
| D47 | Route shapes | Routes have **one or more entry and exit points** (check-in and check-out at any of them) and an **optional turnaround point**, so out-and-back scans are understood. |
| D48 | Walk-ins and permit systems | **On-site registration is a normal flow** (head count only). **Import adapters** for permit portals and similar systems (file upload or scheduled pull), added per site. |
| D49 | Who pays for trekkers without a company | **Set per site** in that site's contract: the site authority, a fee collected on site, or not billed. |
| D50 | Which sites we take on | **Only sites with drone permission**, for now. Sites where drones are banned or useless (border areas, many foreign parks) are out of scope. No separate site types. |
| D51 | A few people from a group want to turn back | **Turn back** action: the returning people **must have a guide or staff escort**; without one, an operator must approve. Their expected route reverses to an exit, where they check out. |
| D52 | Turning back because unwell or injured | Raises an **alert for the operator**, who decides on escalation. Other reasons show as information. |
| D53 | Trek types | **In scope:** day, night, overnight, multi-day camp-to-camp, base camp with a summit day, out-and-back, loop and traverse. **Not now:** mass-pilgrimage crowd mode. |
| D54 | Multi-day treks | Treks are planned as **stages between camps**, day by day. **Roll calls** on camp arrival and departure; a planned overnight stay is not "not moving". Stages can be shifted for delays. |
| D55 | Control points on long routes | **Base field station plus a camp kit at each camp** (pilot, drone, small computer, radio). Each zone is covered by one control point; groups are handed over between them. |
| D56 | Links between camps and the base | Voice radio, a **LoRa data link** where terrain allows, and a **satellite messenger at each camp** for short status and SOS. **Amends D16 for camps only.** |
| D57 | Weather | **Limits per drone** (rain, wind, temperature) plus a **live weather forecast** when online (cached for offline). Offline, the pilot enters conditions. Patrols outside limits are blocked; zones show "No drone check (weather)". |
| D58 | Power at control points and camps | **Decided per site.** The system shows battery levels and warns before they run out. |
| D59 | Outside rescue agencies | **Agency contacts per site** (forest staff, police, disaster response forces, army/ITBP, helicopter operators). After escalating, the operator can bring in an agency using a **ready-made handover summary**; the system records who was told and when. Always a human decision. |
| D60 | Groups with minors | Bookings carry a **minors present (yes/no)** flag; the partner **confirms parental consent** was collected (no documents stored with us); evidence that may show those groups uses the **shortest retention** unless an incident needs it. |
| D61 | User roles | **Scoped, least-privilege roles** (full design: [architecture doc 11](architecture/11-roles-and-permissions.md)). Our team: platform admin, site lead, operator, pilot, guide, compliance officer, support engineer, finance. Trekking companies: company manager, company viewer, company guide (own groups only). Site authority: authority viewer (and approver in 1b). Only operators and site leads can escalate. Evidence is seen only by people who act on it. *Amends D2: one operator dashboard, but several roles and views.* |
| D62 | Test and pilot drones | **Potensic Atom 2** (249 g, video only, no SDK, no live streaming) and **DJI Avata 360** (455 g FPV, 360° camera, RTMP of the flying view, `.SRT` location files, no SDK). They replace the Mini 3 reference rig. Every Phase 1 feature must work with both. Details: [architecture doc 12](architecture/12-test-drones.md). |
| D63 | Live video from drones without streaming | **Off-the-shelf relay apps** (screen broadcast to RTMP/SRT, or mirroring to a laptop/iPad forwarded with OBS) send the drone app's live view to the field station. **No custom Trekker Tracker app in Phase 1.** The field station masks each drone app's on-screen controls; relay apps are used only after testing (local streaming, no cloud, business licence). Detections from drones without live location data are placed **approximately** at the instructed patrol point after someone presses Start scan on the pilot web page or the dashboard. A custom relay app is a fallback only if no tested app works. |
| D64 | DJI SDK app and autonomous missions | **Moved to Phase 2**, because neither test drone supports a developer kit. |
| D65 | 360° video | Live AI runs on the normal flying view only (the drone streams nothing else). After landing, the 360° recording is analysed as **extra coverage near the drone**: each frame is split into ordinary views and run through the same detector. It does **not** check all directions: with 8K spread over a full sphere, people further away are too small to detect, and trees, ridges and terrain block the view. Coverage counts only for parts of a zone that were visible and within the measured detection range. Until the `.OSV` format is solved (TQ8), the Avata 360 patrols in single-lens mode. |
| D66 | How the product is delivered | **Not all at once.** In releases with exit tests: **R0** foundations and device checks; **R1** day-trek pilot at one site; **R2** several companies and authorities; **R3** multi-day treks; **R4** smarter detection and integrations; then **Phase 2** scale. The full data model is built in R0, so later releases add features without reworking it. |
| D67 | How screens get live data | **Screens ask the station for updates** (the alert sound and banner every 2 s, other data every 10–30 s) instead of one pushed connection. Only the drone video overlay is pushed. Simpler, and it keeps working on a weak site Wi-Fi. Revisit if a site needs faster updates. (Decided 4 Dec 2026, after the QA pass.) |
| D68 | Dashboard layout | **Fixed layouts per page** that adapt to laptop, tablet and phone, instead of resizable panels with saved layouts. Every operator sees the same screen, which makes training and handover easier. |
| D69 | Map | **For now, a plain map drawn from the site's own trail, zones, checkpoints and areas**, with no base map underneath. Works fully offline. **Amended by D72:** with the site's offline map pack, the base map, hill shading and contour lines are drawn underneath and sightings are placed on the terrain; the plain map remains the fallback. |
| D70 | Background work on the station | **One background process** runs the rules, paging, SMS, uploads, retention and sync in turn. Time-based rules (overdue, stationary, off the trail) run every 15 s; drone hazards and finished zone checks raise alerts at once. If the process stops, every screen's status line turns red. |
| D71 | Video kept as evidence | **Evidence pictures around each alert**, and the files pilots upload after landing (kept for the site's raw-video retention), instead of continuous recording of every live stream. Less disk on the laptop. There is no live video from before an alert. |
| D72 | Offline map pack (closes TQ5) | **Each site gets an offline map pack, made once on the field station while it is online and used with no internet after that.** Base map: **Protomaps daily build of OpenStreetMap** (ODbL; credit "© OpenStreetMap contributors" on the map), cut to the site's routes and zones plus 3 km, zoom 9–15. Terrain: **Copernicus DEM GLO-30** (free, including commercial use; credit line on the map) for hill shading, contour lines and the ground heights used to place drone sightings. Labels: Noto Sans (OFL). **No country-level zooms and no boundary lines**, so India's outer boundary is never drawn. **Not used:** Sentinel-2 cloudless 2018+ (non-commercial licence), Google and Esri imagery (terms forbid offline caching), sources whose licence is unconfirmed. Optional later: an orthophoto from our own drone flights. Without a pack the plain map (D69) is shown. Amends D69, F-MAP-5, T-UI-3, T-UI-6. |
| D73 | Trail catalogue for planning treks | **The Treks page lists trails that well-known organisers run** (16 organisers, from national companies such as Indiahikes, Trek The Himalayas, Bikat Adventures, Trekup India and YHAI to Bengaluru and Maharashtra weekend groups such as Bangalore Mountaineering Club, Plan The Unplanned, Bengaluru Trekkers, Muddie Trails and Treks and Trails India; 40 trails in nine states), taken from their websites or public event pages (Meetup, Townscript, Playo and similar) on 4 Dec 2026. Organisers with no website found are listed with the event page their trails came from. A trek is planned by organiser, trail, group size, start date and time. **Organisers are not partners** and have not checked the list. **Points only from named published sources** (good to about 1 km), used to centre the map and size the trail's offline map pack, never for alerts; 14 trails with no reliable points (for example Har Ki Dun, Hampta Pass, Sar Pass, Netravati Peak, Tadiandamol) have none. **No made-up paths:** the trail's path comes from a GPX track or OpenStreetMap on the Map page, and a trail must be linked to a route on the site's published map before a trek can be scheduled. **Drone permission is not checked for any trail**; drone patrols stay off until the site records its permit (D50). Each trail's map pack is made on the station, as D72. Treks store organiser, trail and group size only; no trekker data. The list is reference data shipped with the software and checked by hand; it is not fetched from organisers' sites. Adds F-UI-11; extends F-MAP-5 and T-UI-6 (trail packs). |
| D74 | Person detection model and station hardware (first choice; amends D21, D26, O3) | **The station runs on any standard laptop or desktop**: Linux (Ubuntu LTS, Debian 12, others with Docker), macOS (Intel or Apple silicon) and Windows 10/11, each with its own one-command installer and the same containers. **Default person model: D-FINE small** (Apache-2.0), run with ONNX Runtime on the processor, **6 overlapping tiles of a 1280×720 frame at 1 analysed frame a second**; with an NVIDIA GPU the installer uses ONNX Runtime's GPU build and 5 frames a second. Chosen from tests on the founder's drone photos and a sample race video (4 Dec 2026): off the shelf, D-FINE and RT-DETR found most people; tiling raised confident finds on a sparse photo from about a quarter to about nine in ten; people were found down to about 15 pixels tall at 720p and missed below about 8; D-FINE small kept about 78% of D-FINE extra-large's finds at about 7 times its speed. Walking trekkers need about one look a second. **Not used:** Ultralytics YOLO (AGPL), compressed int8 exports (don't run on ordinary processors), nano models (too weak at drone height), cloud processing for live use (no reliable signal on trails; video would leave the site). The model is downloaded once from Hugging Face, pinned by revision and checksum; it was trained on COCO with Objects365 pre-training, whose terms for commercial use are to be confirmed, so **it is for the pilot**; the release model is trained on our own footage (D39). Flying height must keep people **at least about 15–20 pixels tall** in the stream; the exact height per drone comes from the founder's own trail footage. First station: the founder's 2019 MacBook Pro 16-inch. |
| D75 | Setting up a checkpoint phone | **One scan, no typing.** When a site lead adds a checkpoint phone (dashboard, or `trekker-station add-phone` on the station), a QR code is shown with the device code. The phone's camera opens it and the Checkpoint page saves the code; guides then log in with their name and PIN as before. The long code stays (it is the phone's password to the station) and can still be typed or pasted. Asked for during the first Android test on 5 Dec 2026 |
| D76 | Staff login | **Username and password; the authenticator code only for risky actions.** Control room staff log in with username and password. The 6-digit authenticator code (which works offline: phone and station work it out from a shared secret and the time) is asked only for risky actions: publishing settings, people and roles, evidence exports, erasure and keys. Alerts and incidents never ask for it. A station can still ask for the code at every login (`TT_LOGIN_CODE_REQUIRED=true`). Guide (device + PIN) and trekker (wristband) logins are unchanged. |
| D77 | Control room screen | **One screen for the control room** (brings back D13's intent within D68's fixed layouts): the Overview shows the key numbers, a large map, and beside it the alerts needing attention (up to 3, never hidden behind a button) and the drone in the air with its live video and AI boxes, battery and pilot. Zones, the no-fly control and today's groups follow below. On a tablet or phone, alerts come before the map. On the Treks page, **Plan a trek from the trail list** (organisers and trails) comes first, and each trek's readiness list shows only what still needs doing; ready items fold away. |
| D78 | Fall check from drone video | **A person lying on the ground (A4) is checked by Grounding DINO tiny** (Apache-2.0), a model that finds what a short phrase describes. It looks at one frame every 10 seconds beside the person model, because one look takes about 5 s on a laptop processor. It is off until `trekker-station model install gdino-tiny`. Measured: 23 of 24 fall photos found; 0 of 32 crowded race frames flagged (ground-level photos only; drone-view falls are still to be checked). **Smoke (A9) was tested and left out:** it called an inflatable arch "smoke" more confidently than real smoke. Details: [detection check 2](qa/detection-check-2.md). |
| D79 | Detection people can trust | **Nothing is counted or alerted on one frame.** A person counts once seen in 2 frames (within 3) and at least once at 0.55 sure; tracking takes away the drone's own movement so one person stays one person; a faint "person" covering much of the frame is dropped. A fall alert needs two looks at the same place within 60 s, each with the person model seeing a person there who is not upright; one look is a card for the pilot, not an alarm. The live view shows counted people in solid yellow and boxes still being checked in thin white, not counted. On 11 real drone clips: no false person in 7 empty scenes (3 had them before), scan counts right in every clip (2 hikers had been 14–39), never too high live; it can count too few. Details: [detection check 3](qa/detection-check-3.md). |
| D80 | Second look, recordings and review | **The live view is a first guess; the station looks again.** (1) Live video is recorded in one-minute pieces and deleted after the site's raw-video retention (amends D71, which said live video was not recorded: the media server was in fact keeping every piece forever). Staff with video access can replay a patrol. (2) A **second look** re-analyses the recording of each finished zone scan, and every 3 minutes of flight, more slowly and carefully (2 frames a second, optionally a bigger model), and gives one verdict: **go there** (a possible fall seen twice), **check again** (fewer people than expected, a fall seen once, or live and second look disagree by 2 or more), or **can move on**. Its count replaces the live count for that scan. (3) A **Review page** on the dashboard (operators and site leads; not the pilot, who flies) shows one snapshot per person or hazard the AI followed, to answer Person / Not a person / Can't tell. "Not a person" removes it from the count at once. (4) Answers feed **controlled** retraining: a site lead exports them and compares a new model against the current one on them; nothing switches by itself. Why: the moat is trust (D79), and a person checking is part of it. See docs/SECOND-LOOK-AND-REVIEW.md and docs/DIRECTION-CHECK.md. |
| D81 | Searching for people the AI can't see | **The station points; people look.** The models miss small, half-hidden people (under trees, far away) that a person watching can spot. So: (1) the second look of a scan, or one someone asks for, and uploaded drone recordings are analysed at the recording's own detail (up to 1920 and 2560 pixels wide), in smaller tiles, not at the live view's 960×540 (timed looks stay at live size so they keep up). (2) A weak, unconfirmed "maybe a person" is checked for **movement** against the frames before and after it, with the drone's own motion taken out; a weak box that moves is put first. Movement alone is never used (sun on leaves and water moves too). (3) Up to 20 such **look-here spots** per look are listed on the Review page, which **replays the recording at half speed** with the spot marked. (4) Each place is also shown, as a close-up, to the slower models (a **second opinion**); places another model agrees on are listed first. (5) An operator who sees someone presses **Person here**, which raises an alert (`person_marked`), and draws a box around them: that frame is kept and exported as a training example of a person **the AI missed**; **Nobody there** is kept. Nothing is counted on a look-here spot alone. The drone's own **uploaded** recordings get the same replay, places and marks. (6) A person model trained on aerial views: a training kit (tools/training) turns a licence-checked public aerial set (HERIDAL) plus the station's own confirmed and marked people into a fine-tuned D-FINE on a rented GPU; `tt-admin model add` registers the result without switching it on, and `model compare` decides. Not yet run on a GPU. |
| D82 | Counting people in a video | **People, not sightings.** An uploaded video or a second look says "**about N different people tracked**, at least M seen together", not a count of sightings. N joins one person's sightings across the video: a person lost for up to 10 s (a tree, a turn of the camera) and found again near where they were heading keeps their id, and counts once if seen for at least 3 seconds. M is the most seen together in one frame (D79). **Headcounts, zone checks and alerts keep M**, the safer number: N is about 30% over in a dense crowd. The tracker also drops a second box lying inside a surer one (a rucksack, a shadow) and needs a small, roughly square "person" to be surer (0.65; stones beside the trail). Uploads and second looks are analysed at 2 frames a second. See docs/qa/detection-check-4.md. |

---

## 5. Users and roles (D61)

Full role design, permission matrix and rules: [architecture doc 11](architecture/11-roles-and-permissions.md).

| Group | Roles | What they get |
|---|---|---|
| **Our service team** (D15) | Platform admin · Site lead · Operator · Pilot · Guide · Compliance officer · Support engineer · Finance | The operator dashboard and Checkpoint App, each limited to what the role needs. Only operators and site leads escalate. |
| **Trekking companies** | Company manager · Company viewer · Company guide | Their **own view** (D45): own groups, progress, overdue, incident notices after escalation, reports, billing. Company guides use the Checkpoint App for their own groups only. |
| **Site authority** (forest department, temple board, village council) | Authority viewer · Authority approver (1b) | Read-only site view: zone counts, escalated incidents, hazards, wildlife, restricted-area events, reports. Evidence only through a formal export. |
| **Ground team / outside agencies** | No login in Phase 1 | Radio script, on-site briefing, SMS, agency handover summary (D59). A responder app is Phase 2. |
| **Trekkers** | No login | Tracker App session from the group QR, wristbands, wearables. |

Trekkers are **not** dashboard users. They take part through the optional GPS app or web page, QR/NFC wristbands, wearables, or their group leader.

---

## 6. Core concepts and data model

| Entity | Description |
|---|---|
| **Site** | A trekking destination with its own control room, routes, staff and field station; many sites from day one |
| **Route** | A trail polyline plus an allowed **corridor** (buffer width in metres, configurable per segment), with one or more **entry and exit points** and an optional **turnaround point** (D47). Lists the zones it passes through. |
| **Zone** | A section of the site's trail network, used for patrol and status (Zone 1 to Zone 12). Drawn once per site and shared by every route that passes through it (D40). |
| **Checkpoint** | A point on the route where QR/NFC scans happen, with expected arrival windows |
| **Restricted area** | A polygon trekkers must not enter (cliff edges, closed areas, wildlife core zones). Related map areas: **allowed areas** (D30) and **populated areas** (D42). |
| **Trek** | A dated instance of a route (date, start time, expected duration); optionally planned from the trail list with the organiser, trail and group size (D73) |
| **Trail list (catalogue)** | Trails that well-known organisers run, with their facts, published points and sources (D73). Reference data for planning; each trail is linked to a route on the site's map before use |
| **Registration** | A booking reference received through the booking API (anonymised ID, route, date, participant count, group size, check-in status) |
| **Group** | A set of trekkers who travel together, optionally with a leader device |
| **Trekker ID** | An anonymous identifier the platform generates. Links GPS, QR/NFC and wearable data without personal details. Group members have a role: trekker, or staff (guide, porter, cook, handler) (D43). |
| **Device** | A phone, wearable or leader tracker linked to a Trekker ID or Group |
| **Drone** | A registered aircraft with a **capability profile** (Section 8) |
| **Patrol** | A planned or completed sweep of one or more zones by a drone |
| **Observation** | One AI detection from video, with timestamp, location on the ground, class, confidence and evidence frame |
| **Alert** | A rule or AI finding that needs operator attention |
| **Incident** | An alert the operator has escalated; tracked until it is resolved |
| **Operator account** | A trekking company that pushes bookings and is billed per trekker |
| **Audit log** | An append-only record of every action, alert, decision and data sync |

### 6.1 How identity works without personal data (D11, D12)
- The booking API accepts only an **anonymised booking reference**, route, date and head count.
- At check-in, the platform creates **Trekker IDs** (and a Group ID) for that booking and links a QR/NFC wristband, a phone session or a wearable to them.
- Drone detections are **never** linked to a person by appearance. They are linked to **expected presence**: "Group G-12 (6 people) should be in Zone 4 between 10:50 and 11:10; the drone saw 6 people in Zone 4 at 11:02, so this is consistent."
- Personal contact (for example calling a lost trekker) is handled by the booking operator or guide, outside the platform, using the booking reference.

---

## 7. AI detection requirements (D7)

Every detection produces an **Observation** with a confidence score. Alerts above a configurable threshold go to the operator for **human verification**. Nothing is treated as certain.

| # | Capability | How it is derived | Inputs | Default alert example |
|---|---|---|---|---|
| A1 | **Person detection and counting** | Object detection on video frames, with tracking to avoid double counting | RGB, or thermal | "Zone 4: 11 people detected" |
| A2 | **Trekker outside designated route** | A1 detections projected onto the map and checked against the route corridor; also GPS positions vs corridor | Video + drone telemetry, GPS | "Person 68 m outside trail, Zone 3" |
| A3 | **Person stationary for unusually long** | Tracked position unchanged across observations or GPS points beyond a threshold | Video over time, GPS | "2 people stationary for 14 min" |
| A4 | **Possible fall / person lying down** | Pose or posture classification of a detected person | RGB, thermal | "Possible fall, Zone 6 (confidence 0.71)" |
| A5 | **Group separation** | Group's GPS/checkpoint spread, or a visual count in a zone lower than the group's expected size | GPS, checkpoints, A1 | "Group G-12: 6 entered Zone 4, 5 exited" |
| A6 | **Missing / unaccounted-for trekkers** | Expected vs observed: overdue at checkpoint, no GPS, and not seen by drone in the expected zone | Registrations, checkpoints, GPS, A1 | "Trekker T-1847 overdue by 18 min" |
| A7 | **Entering restricted zones** | Detections or GPS inside a restricted polygon | Video + telemetry, GPS | "Person inside restricted area R-2" |
| A8 | **Wildlife detection** | Animal detection classes (e.g. leopard, elephant, bison, dog) | RGB, thermal | "Large animal 120 m from trail, Zone 5" |
| A9 | **Fire, smoke, environmental hazards** | Fire/smoke detection; thermal hot spots | RGB, thermal | "Possible smoke, Zone 9" |
| A10 | **Trail obstruction / landslide** | Change detection against reference imagery of the same zone; obstruction classifier | RGB, reference imagery | "Trail blocked, Zone 7" |
| A11 | **Crowding and congestion** | Density of detections per corridor length, compared with a threshold | A1 | "Heavy crowding, Zone 5" |
| A12 | **Night-time human detection** | A1 run on thermal video | Thermal only | Same as A1, at night |

**Zone confidence:** In addition, each zone has a **"last visually confirmed"** timer. If a zone has not been checked within its patrol interval, the dashboard shows it amber with a clock icon ("Zone 4: check overdue, last checked 8 min ago"). Red is kept for alerts that need action now.

**Accuracy notes for the build:**
- A2, A7 and A10 depend on knowing where the camera is looking. This needs drone GPS, altitude, heading and gimbal angle (telemetry). Without telemetry (Tier 1 manual video), the operator tags the zone by hand and only counts and visual classes are available.
- Small people at high altitude, tree cover and low light reduce RGB accuracy. Thermal (A12) helps at night and through partial foliage.
- Models must be evaluated on real aerial footage of Indian forest trails before thresholds are set.

---

## 8. Drone compatibility (D4, D5, D6)

The platform works through **capability profiles**. The software looks at what a drone can provide and turns features on or off.

| Tier | Example hardware | What the platform gets | Features |
|---|---|---|---|
| **Tier 1: Video only** | **Potensic Atom 2 (test drone)**; any drone that can output video: unsupported DJI models (e.g. Air 3S, Mini 5 Pro), Autel consumer, FPV, even a body camera | Live stream (RTMP/RTSP/SRT, including from **relay apps**, D63) or uploaded recordings | Operator flies. AI counts and classifies. Detections placed approximately at the instructed patrol point (D63), or the operator tags the zone. |
| **Tier 2: Video + telemetry** | **DJI Avata 360 (test drone, `.SRT` files)**; drones whose flight logs or stream carry GPS/altitude/heading | Video plus position and camera pose | Detections placed on the map; off-route, restricted-zone and obstruction alerts |
| **Tier 3: SDK-integrated consumer** (Phase 2, D64) | DJI drones supported by the DJI Mobile SDK (Mini 3, Mini 3 Pro, Mini 4 Pro, Air 2S, per DJI's current list). Neither test drone supports it. | Live video, telemetry, battery, gimbal control, waypoint missions | **Assisted** and **semi-autonomous** patrols: app guides or flies the patrol, returns home, battery planning |
| **Tier 4: Enterprise / thermal** | Mavic 3T, Matrice 4T/30T, Autel EVO II 640T / EVO Max 4T, Skydio X10 | Everything above plus thermal and zoom | Night detection (A12), thermal hazards (A9), long-range inspection |
| **Tier 5: Docked** | Matrice 4TD + DJI Dock 3, other drone-in-a-box systems (long-endurance aircraft out of scope, D24) | Scheduled autonomous launches, automatic charging | Scheduled autonomous patrols with minimal staff (subject to BVLOS approval) |

### 8.1 Operating modes
| Mode | Who flies | Software role |
|---|---|---|
| **Consumer (manual)** | Pilot | Watches, analyses and alerts |
| **Assisted** | Pilot | Tells the pilot which zone to fly next, altitude, camera angle and scan time; tracks coverage |
| **Autonomous** (Phase 2, D64) | Software (Tier 3+) | Runs waypoint patrols, returns, reports |
| **Enterprise / docked** | Software + dock (Tier 5) | Multi-drone scheduling, docks, thermal, BVLOS |

**Patrol instruction example (assisted mode):**
> PATROL ZONE 4 · Fly to marked area · Altitude 40 m · Camera trail-facing, −60° · Scan 30 s · Expected: Group G-12 (6), Group G-15 (4)

### 8.2 Reference hardware for the prototype
The Phase 1 test drones are the **Potensic Atom 2** (Tier 1: live video through an off-the-shelf relay app, approximate placement) and the **DJI Avata 360** (Tier 2: RTMP live view, `.SRT` location data, 360° recordings analysed after landing). Profiles, video paths and the checks to run on the real devices: [architecture doc 12](architecture/12-test-drones.md).

---

## 9. Functional requirements

Priority: **P0** = core Phase 1 (Phase 1a). **P1** = Phase 1b. **P2** = Phase 2. Each requirement also shows the **release** that delivers it (R1–R4 or Phase 2, D66, Section 13).

### 9.1 Site, route and map setup
| ID | Requirement | Priority |
|---|---|---|
| F-MAP-1 | Draw or import a route (GPX/KML/GeoJSON) and set a corridor width | P0 · R1 |
| F-MAP-2 | Split the route into zones automatically (by length) or by hand | P0 · R1 |
| F-MAP-3 | Place checkpoints with expected travel times between them | P0 · R1 |
| F-MAP-4 | Draw restricted areas and hazard areas | P0 · R1 |
| F-MAP-5 | Download map tiles and terrain for offline use. **As D72:** made on the field station while online (OpenStreetMap base map, Copernicus GLO-30 terrain), then used offline | P0 |
| F-MAP-6 | Store reference imagery per zone for change detection (A10) | P1 · R4 |
| F-MAP-7 | Support multiple routes per site | P1 · R4 |
| F-MAP-8 | Support multiple sites, each with its own routes, staff, drones and field station (D14) | P0 · R1 |

### 9.2 Registration integration (D12)
| ID | Requirement | Priority |
|---|---|---|
| F-REG-1 | **Booking API**: authenticated REST endpoint and webhook that booking platforms push registrations to, with a fixed, personal-data-free schema; API keys per booking partner (D22) | P0 · R1 |
| F-REG-2 | Reject any field that looks like personal data (name, phone, email, ID numbers) | P0 · R1 |
| F-REG-3 | CSV upload as a fallback for partners not yet on the API | P1 · R4 |
| F-REG-4 | Connectors for specific booking platforms (to be named) | P2 · Phase 2 |
| F-REG-5 | Generate anonymous Trekker IDs and Group IDs at check-in | P0 · R1 |
| F-REG-6 | Print or display QR codes for wristbands; register NFC tags | P0 · R1 |
| F-REG-7 | Count trekkers per trek per operator for **per-trekker billing** (D17) | P0 · R1 |

### 9.3 Trekker tracking (D3, D11)
| ID | Requirement | Priority |
|---|---|---|
| F-TRK-1 | QR/NFC scan at checkpoints from a phone or tablet, working offline | P0 · R1 |
| F-TRK-2 | Optional lightweight GPS sharing for trekkers or group leaders (installable web app; no account, no personal data) | P0 · R1 |
| F-TRK-3 | Link a wearable to each Trekker ID at check-in and ingest its data through a **generic device adapter** (position, last-seen, battery); first concrete device chosen during pilot preparation (D25) | P0 · R1 |
| F-TRK-4 | Compute each trekker's or group's expected position and arrival window | P0 · R1 |
| F-TRK-5 | Flag overdue at checkpoint, no GPS update, off-corridor GPS | P0 · R1 |
| F-TRK-6 | Reconcile counts: registered vs checked in vs seen vs checked out | P0 · R1 |

### 9.4 Drone integration and patrols (D4, D5)
| ID | Requirement | Priority |
|---|---|---|
| F-DRN-1 | Register drones with a capability profile (Section 8) | P0 · R1 |
| F-DRN-2 | Ingest live video over RTMP/RTSP | P0 · R1 |
| F-DRN-3 | Upload recorded video/images and flight logs for periodic analysis | P0 · R1 |
| F-DRN-4 | Patrol planner: zone order, interval (e.g. every 3–5 min), altitude, camera angle, scan duration | P0 · R1 |
| F-DRN-5 | Assisted mode: next-zone instructions and coverage tracking for the pilot | P0 · R1 |
| F-DRN-6 | Android companion app using DJI Mobile SDK for Tier 3 drones (telemetry, video, waypoint patrols) | P2 (D64) · Phase 2 |
| F-DRN-7 | Battery and flight-time planning per patrol | P1 · R4 |
| F-DRN-8 | Drone speaker / spotlight control where hardware supports it | P2 · Phase 2 |
| F-DRN-9 | Enterprise and dock integrations (e.g. DJI Cloud API / FlightHub, Skydio) | P2 · Phase 2 |
| F-DRN-10 | Multiple drones on one site | P1 · R2 |
| F-DRN-11 | **Live video through off-the-shelf relay apps** (screen broadcast or mirroring): field station accepts RTMP/RTSP/SRT and window capture, applies a crop mask per drone app, and keeps an approved relay-app list per site (D63) | P0 · R1 |
| F-DRN-12 | Approximate placement of detections at the instructed patrol point for drones without live location data (D63) | P0 · R1 |
| F-DRN-13 | Analysis of 360° recordings after landing (Avata 360) as extra coverage near the drone; coverage counted only where visible and within the measured detection range (D65) | P1 · R4 |
| F-DRN-14 | Per-drone profiles for both test drones: flight time, weather limits, lens, regulatory class, FPV observer rule (D62) | P0 · R1 |
| F-DRN-15 | **Pilot web page**: next patrol instruction, Start scan and I'm elsewhere, on any phone, tablet or laptop; the operator can also press Start scan on the dashboard (D63) | P0 · R1 |

### 9.5 AI analysis (D7, D8)
| ID | Requirement | Priority |
|---|---|---|
| F-AI-1 | Live analysis of incoming video at a configurable frame rate | P0 · R1 |
| F-AI-2 | Periodic analysis of uploaded clips and images, queued | P0 · R1 |
| F-AI-3 | Detections A1, A2, A3, A6, A7, A11 | P0 · R1 |
| F-AI-4 | Detections A4, A5, A8 | P1 · R4 |
| F-AI-5 | Detections A9, A10, A12 | P1 · R4 |
| F-AI-6 | Project detections to map coordinates using telemetry and terrain | P0 (Tier 2+) · R1 |
| F-AI-7 | Each observation stores class, confidence, location, timestamp, evidence frame and model version | P0 · R1 |
| F-AI-8 | Run on a local field machine without internet (Section 10) | P0 · R1 |
| F-AI-9 | Operators can mark detections as correct/incorrect to build an evaluation set | P1 · R4 |

### 9.6 Alerts, incidents and escalation (D10)
| ID | Requirement | Priority |
|---|---|---|
| F-ALT-1 | Alert rules with thresholds per site (e.g. off-route distance, stationary minutes) | P0 · R1 |
| F-ALT-2 | Each alert shows location, evidence clip or frame, confidence, related trek or group | P0 · R1 |
| F-ALT-3 | Operator actions: dismiss (with reason), request closer drone inspection, escalate to incident | P0 · R1 |
| F-ALT-4 | **No escalation to ground or rescue teams without an operator's confirmation** | P0 · R1 |
| F-ALT-5 | Incident lifecycle: Open → Team notified → Team en route → On scene → Resolved / False alarm | P0 · R1 |
| F-ALT-6 | Notify ground teams through: (a) a **radio script** shown to the operator (location, grid reference, landmark, what to look for); (b) **SMS/push**, sent when any signal exists and queued otherwise; (c) an **on-screen briefing** for a team stationed at the control point (D16) | P0 · R1 |
| F-ALT-7 | Automatic re-inspection request: when an alert fires, the patrol planner puts that zone next | P1 · R4 |
| F-ALT-8 | Alert de-duplication so the same person does not create repeated alerts | P0 · R1 |

### 9.7 Edge-case behaviours (D28–D38)
| ID | Requirement | Priority |
|---|---|---|
| F-EDGE-1 | Supervisor override to check in more people than booked; extras tracked and flagged for billing reconciliation (D28) | P0 · R1 |
| F-EDGE-2 | Guide can split a group in the Checkpoint App; sub-group linked to parent with its own expected position (D29) | P1 · R2 |
| F-EDGE-3 | Allowed areas drawn on the map, each with a time limit; inside them no off-route alert, but a stationary alert after the limit (D30) | P0 · R1 |
| F-EDGE-4 | Trek close is blocked while any trekker is unaccounted for or any incident is open (D31) | P0 · R1 |
| F-EDGE-5 | Unacknowledged high-severity alerts: escalating sound, full-screen banner, then a page to a backup staff member's phone; staff only (D32) | P0 · R1 |
| F-EDGE-6 | Required shift handover screen, acknowledged by the incoming operator (D33) | P0 · R1 |
| F-EDGE-7 | Site-wide no-fly flag with reason; zones show "aerial unavailable" (D34) | P0 · R1 |
| F-EDGE-8 | Trek start blocked if the field station clock is off by more than 60 s (D35) | P0 · R1 |
| F-EDGE-9 | Count-mismatch warning when the drone sees fewer people than expected in a zone (D36) | P0 · R1 |
| F-EDGE-10 | Backup for total field station failure: printable paper pack, read-only phone/tablet copy, spare station restore (D37) | P0 · R1 |
| F-EDGE-11 | Provisional registration at check-in when the booking hasn't reached the field station, matched on sync (D38) | P0 · R1 |

### 9.8 Shared trails, other people and companies (D40–D50)
| ID | Requirement | Priority |
|---|---|---|
| F-SITE-1 | Zones are drawn per site; routes list the zones they pass through, in order. Expected presence per zone sums every group of every route and company (D40) | P0 · R1 |
| F-SITE-2 | Site setting: closed or open trail (D41) | P0 · R2 |
| F-SITE-3 | Populated areas on the map; people inside are not counted and raise no off-route or stationary alerts (D42) | P0 · R1 |
| F-SITE-4 | Staff (guide, porter, cook, handler) added to groups at check-in with role and wristband; counted, not billed (D43) | P0 · R1 |
| F-SITE-5 | Wildlife alerts only for a fixed list of dangerous animals; other animals ignored (D44) | P1 · R4 |
| F-SITE-6 | Per-company view: own bookings, groups, progress and incident notices only (D45) | P0 · R2 |
| F-SITE-7 | Incident notice to the company after escalation, in its view and by webhook, without evidence (D46) | P0 · R2 |
| F-SITE-8 | Routes with several entry and exit points and an optional turnaround point (D47) | P0 · R1 |
| F-SITE-9 | On-site registration as a normal check-in flow; import adapters for permit portals per site (D48) | P0 (on-site), P1 (imports) · R1 (on-site) · R4 (imports) |
| F-SITE-10 | Billing payer for trekkers without a company set per site (D49) | P0 · R2 |
| F-SITE-11 | Group codes (G-12) are generated by the system and unique per trek; a company's own label is kept only as a note | P0 · R1 |
| F-SITE-12 | Site onboarding requires a valid drone permission (D50) | P0 · R1 |

### 9.9 Trek types, multi-day treks and turning back (D51–D56)
| ID | Requirement | Priority |
|---|---|---|
| F-MD-1 | Turn back action with reason, escort and exit; operator approval without escort (D51) | P0 · R1 |
| F-MD-2 | Unwell or injured turn-backs raise an alert (D52) | P0 · R1 |
| F-MD-3 | Multi-day itinerary of stages and camps, per group, shiftable for delays (D54) | P0 · R3 |
| F-MD-4 | Camp roll calls on arrival and departure; missed roll call = overdue (D54) | P0 · R3 |
| F-MD-5 | Camp kits running the field software, each covering assigned zones, with group handover (D55) | P0 · R3 |
| F-MD-6 | LoRa data link and satellite status/SOS from camps (D56) | P1 · R3 |
| F-MD-7 | Night: aerial checks marked unreliable after dark without a thermal camera | P0 · R1 |

### 9.10 Weather, power, rescue agencies and minors (D57–D60)
| ID | Requirement | Priority |
|---|---|---|
| F-OPS-1 | Weather limits (rain, wind, temperature) stored per drone; patrol blocked outside limits; cold shortens battery estimates (D57) | P0 · R1 |
| F-OPS-2 | Live weather forecast when online, cached for offline use; pilot enters conditions when offline (D57) | P1 · R4 |
| F-OPS-3 | Battery level of each control point and camp kit shown, with a low-battery warning; power setup decided per site (D58) | P0 · R1 |
| F-OPS-4 | Outside agency contacts per site; after escalation, a handover summary and a record of who was told and when (D59) | P0 · R1 |
| F-OPS-5 | Bookings say whether minors are present; partner confirms parental consent; shortest evidence retention for those groups (D60) | P0 · R1 |

### 9.11 Roles (D61)
| ID | Requirement | Priority |
|---|---|---|
| F-ROLE-1 | Roles and scopes as in architecture doc 11, enforced in the data layer | P0 · R1 |
| F-ROLE-2 | Company guides can act only on their own company's groups | P0 · R2 |
| F-ROLE-3 | Authority view: zone counts, escalated incidents, hazards, wildlife, restricted-area events, reports | P0 · R2 |
| F-ROLE-4 | Step-up second-factor check for configuration, users, keys, retention and evidence exports; never for escalation or incident actions | P0 · R1 |
| F-ROLE-5 | Guide PIN sessions on shared Checkpoint phones | P0 · R1 |
| F-ROLE-6 | Evidence export: request, approval and execution by different roles, with chain of custody | P0 · R2 |
| F-ROLE-7 | Break-glass access for support, time-limited and visible | P1 · R4 |

### 9.12 Command-centre dashboard (D2, D13)
| ID | Requirement | Priority |
|---|---|---|
| F-UI-1 | Single all-in-one screen with configurable, resizable panels; layout saved per site. **Amended by D68:** fixed layouts per page that adapt to the screen | P0 · R1 |
| F-UI-2 | **Map panel**: route, corridor, zones coloured by status, checkpoints, restricted areas, drones, detections, GPS points, alerts | P0 · R1 |
| F-UI-3 | **Live video panel** with AI overlays (boxes, labels, confidence) | P0 · R1 |
| F-UI-4 | **Zone status panel**: per zone, people seen, last confirmed time, status (Clear / Warning / No confirmation) | P0 · R1 |
| F-UI-5 | **Trek and group panel**: expected vs actual, overdue, counts | P0 · R1 |
| F-UI-6 | **Alerts and incidents panel** with the actions in 9.6 | P0 · R1 |
| F-UI-7 | **Drone panel**: connection, battery, mode, current patrol | P0 · R1 |
| F-UI-8 | Sync status indicator (online / offline / items waiting to sync) | P0 · R1 |
| F-UI-9 | Daily and per-trek reports (export PDF/CSV) | P1 · R2 |
| F-UI-10 | Works on a laptop in the control room; usable on a tablet in the field | P0 · R1 |
| F-UI-11 | **Plan a trek from the trail list (D73):** choose the organiser, the trail, group size, start date and time; see the trail's facts, sources, "drone permission not checked" and its offline map; link the trail to a route on the site's map before scheduling | P1 · after R4 |

---

## 10. Offline-first architecture (D9)

Trekking routes often have no mobile coverage, so the system is split into a **field station** that works fully on its own and a **cloud hub** that it syncs with.

```
 Drone ──video/telemetry──► Pilot phone / controller
                                   │ (Wi-Fi hotspot / LAN)
                                   ▼
 ┌─────────────────────── FIELD STATION (laptop / mini-PC + GPU) ───────────────────────┐
 │  Video ingest (RTMP/RTSP, uploads)                                                    │
 │  AI inference (detection, tracking, classification)                                   │
 │  Rules engine (route, zones, expected positions, alerts)                              │
 │  Local database + evidence storage + offline map tiles                                │
 │  Command-centre dashboard (served locally)                                            │
 │  Sync queue                                                                           │
 └──────────────────────────────────┬────────────────────────────────────────────────────┘
                                    │ when any link is available
                                    │ (mobile data or Wi-Fi)
                                    ▼
                       CLOUD HUB, India region (multi-site, booking API,
                       billing, reports, backups, remote viewing)

 Checkpoint phones/tablets ──(LAN or later sync)──► Field station
 Trekker/leader GPS ──(when signal)──► Cloud hub ──► Field station
```

Requirements:
- Everything in Section 9 marked P0 must work with **no internet**.
- Routes, maps, registrations and models are pre-loaded on the field station before a trek.
- Observations, alerts, incidents, scans and audit logs are queued locally and synced automatically, with conflict-free merge (records are append-only or last-writer-wins with full history).
- Checkpoint devices store scans offline and forward them when they reach the field station network or the internet.
- GPS from trekker phones only arrives when the phone has signal; the app should buffer points and upload in bursts.
- Getting an alert **out** of a site with no signal is handled by: a handheld-radio script for the operator, SMS/push queued until any signal appears, and a ground team stationed at the control point (D16).
- Wearables report to the field station where the device allows it (e.g. through a local gateway). Otherwise their data arrives when they reach a network.
- Multi-day treks add **camp kits** at each camp (D55). They run the same software offline for the whole trek and reach the base by LoRa data radio and a satellite messenger (D56); full sync happens when they return.

---

## 11. Non-functional requirements

| Area | Requirement |
|---|---|
| **Privacy** | No personal data stored. No facial recognition. Retention of video and evidence frames is **configurable per customer** (D23), with automatic deletion. Designed to be compliant with India's Digital Personal Data Protection Act 2023. |
| **Safety** | Human-in-the-loop for every escalation. AI output is always labelled as a suggestion with confidence. |
| **Regulation** | Supports, but does not replace, drone regulations. In India, drone operations fall under the Drone Rules 2021 and Digital Sky (registration, remote pilot certificate, airspace zones). BVLOS and continuous/docked operations need specific permissions. Forest and protected areas need the land authority's permission. Permissions are shared (D19): our team holds drone registrations and remote pilot certificates, and the site authority grants area access. The platform records pilot, drone and permission details for each patrol and warns if a permission has expired. |
| **Performance** | Live AI overlay latency under ~1 s on the field station; alert raised within 5 s of detection. |
| **Reliability** | Field station keeps running if the cloud, drone link or a checkpoint device drops. No data loss on power cut (write-ahead, durable queue). |
| **Hardware** | Any standard laptop or desktop: Linux, macOS or Windows (D74). On the processor alone, person detection analyses about 1 frame a second (enough for walking trekkers); an NVIDIA GPU or edge AI box gives 5. The benchmark command reports each machine's real rate. |
| **Security** | Encrypted sync, signed device enrolment, scoped roles with least privilege (D61, architecture doc 11), full audit log. |
| **Multi-site** | Multiple sites from Phase 1a (D14). All data is keyed by Site, and the cloud hub serves all sites. |
| **Data residency** | Cloud hosted in an **India region** (D20). |
| **Localisation** | English first; UI text externalised for Kannada, Hindi and others. |

---

## 12. Example end-to-end scenario

1. A booking platform pushes 100 registrations through the booking API for "Route A", 08:00 start, in 18 groups. No names or numbers arrive.
2. At the base, guides scan each group in. Each person gets a QR wristband and a wearable, both linked to an anonymous Trekker ID. Group leaders open the GPS web app.
3. The route has 12 zones and 4 checkpoints. The patrol planner tells the pilot to sweep zones 1–4 every 5 minutes with the Avata 360, while a second pilot covers zones 5–8 with the Atom 2.
4. 10:58 – Zone 4 sweep: AI counts 14 people; 13 inside the corridor, 1 person 82 m outside. GPS shows Group G-12 nearby.
5. 11:09 – Next sweep: the same person has not moved. Alert: *"Possible lost/injured trekker, 82 m off-route, stationary 11 min (confidence 0.78)."*
6. The operator watches the evidence clip and requests a closer inspection. The pilot flies to the location; the AI flags *"possible person lying down."*
7. The operator escalates. There's no mobile signal, so the operator reads the generated radio script to the ground team stationed at the control point; an SMS with coordinates is queued and sends when signal returns. The incident is tracked until the trekker is reached and marked resolved.
8. At 17:00, check-out shows 100 of 100 returned. The day's report, the billable trekker count and all evidence sync to the cloud when the field station gets signal.

---

## 13. Roadmap (D66)

The product is delivered in releases, not all at once. Each release has an exit test that must pass before the next starts. Phase 1a (all P0 requirements) is delivered across R1–R3, and Phase 1b (P1) is R4.

```mermaid
flowchart LR
  R0["R0 Foundations<br/>+ device checks"] --> R1["R1 Day-trek pilot<br/>one site"]
  R1 --> R2["R2 Several companies<br/>+ authorities"]
  R2 --> R3["R3 Multi-day treks<br/>camps, camp kits"]
  R3 --> R4["R4 Smarter detection<br/>+ integrations"]
  R4 --> P2["Phase 2<br/>Scale"]
```

### R0 — Foundations and device checks (no trekkers involved)
- **Device checks V1–V7** on the Potensic Atom 2 and DJI Avata 360: live paths, approved relay apps, `.SRT` accuracy, `.OSV` conversion, detection range, weather limits.
- **Collect and label footage** from both drones; benchmark 2–3 permissively licensed detection models and pick one (D39).
- Repository, CI, the **full data model** (everything to D66), roles and login core, field station install.
- The design system (`packages/ui`) is already built.
- **Exit test:** both drones stream into the field station, the AI counts people in the test footage to the agreed accuracy, and the data model passes review.

### R1 — Day-trek pilot (one site, one trekking company, day treks, closed trail)
- **Site:** map with site-level zones, routes with entry/exit/turnaround points, checkpoints, restricted, allowed and populated areas; offline maps; drone permission check.
- **People:** bookings through the API, on-site and provisional registration, minors flag; check-in with staff; QR wristbands; leader GPS (Tracker App); wearables through the generic adapter once a device is chosen (O2); checkpoint scans; **turn back** with escort; check-out at exits.
- **Drones and AI:** DJI Fly RTMP and approved relay apps, pilot web page with Start scan, approximate placement, Avata 360 `.SRT` uploads (single-lens mode), person counting, off-route, stationary, overdue, restricted-area and crowding rules, count mismatch, pilot-entered weather limits, night rule.
- **Safety workflow:** alerts, human escalation, radio script, on-site briefing, SMS queue, outside-agency handover, attention paging, shift handover, no-fly flag, readiness check, trek-close rules, paper pack, read-only replica.
- **Roles:** our team only (platform admin, site lead, operator, pilot, guide, compliance, support). The trekking company gets **status updates and a daily report**, not yet a live view.
- **Platform:** offline field station, cloud with booking API, sync and backups.
- **Exit test:** a full season of day-trek batches with the success measures in Section 15 met, and no trekker ever "unknown" without the dashboard showing it.

### R2 — Several companies and site authorities
- Company manager, viewer and guide roles; **live company view** and incident notices.
- Authority view and the evidence-export workflow.
- Open-trail mode for busy trails; billing per site policy; reports; group split from the app; several drones per site.
- **Exit test:** two companies share a trek without seeing each other's data; the forest department uses its view.

### R3 — Multi-day treks
- Stages and camps, camp roll calls, stage shifts for weather holds, evacuated outcome.
- **Camp kits** owning their zones, hand-over between camps, camp status at the base.
- LoRa data links and satellite messengers from camps.
- **Exit test:** a 3–5 day trek runs end to end with camp kits offline and merges cleanly at the base.

### R4 — Smarter detection and integrations (Phase 1b)
- Fall, group-separation (visual), dangerous-wildlife, fire/smoke and obstruction detection; thermal drone support.
- 360° analysis of Avata 360 recordings as extra coverage near the drone (after TQ8).
- Live weather forecast; permit-portal imports, CSV and NFC; AI feedback labels; automatic re-inspection; authority approver; break-glass in the UI.

### Phase 2 — Scale
- Cross-site central monitoring and seasonal analytics.
- Responder app; live map in the authority view; company self-service API keys.
- DJI Mobile SDK app and autonomous waypoint missions (D64); docks and BVLOS; booking-platform connectors.

### Requirements by release
| Release | Requirements |
|---|---|
| R1 | F-MAP-1, F-MAP-2, F-MAP-3, F-MAP-4, F-MAP-5, F-MAP-8, F-REG-1, F-REG-2, F-REG-5, F-REG-6, F-REG-7, F-TRK-1, F-TRK-2, F-TRK-3, F-TRK-4, F-TRK-5, F-TRK-6, F-DRN-1, F-DRN-2, F-DRN-3, F-DRN-4, F-DRN-5, F-DRN-11, F-DRN-12, F-DRN-14, F-DRN-15, F-AI-1, F-AI-2, F-AI-3, F-AI-6, F-AI-7, F-AI-8, F-ALT-1, F-ALT-2, F-ALT-3, F-ALT-4, F-ALT-5, F-ALT-6, F-ALT-8, F-EDGE-1, F-EDGE-3, F-EDGE-4, F-EDGE-5, F-EDGE-6, F-EDGE-7, F-EDGE-8, F-EDGE-9, F-EDGE-10, F-EDGE-11, F-SITE-1, F-SITE-3, F-SITE-4, F-SITE-8, F-SITE-11, F-SITE-12, F-MD-1, F-MD-2, F-MD-7, F-OPS-1, F-OPS-3, F-OPS-4, F-OPS-5, F-ROLE-1, F-ROLE-4, F-ROLE-5, F-UI-1, F-UI-2, F-UI-3, F-UI-4, F-UI-5, F-UI-6, F-UI-7, F-UI-8, F-UI-10, F-SITE-9 (on-site) |
| R2 | F-DRN-10, F-EDGE-2, F-SITE-2, F-SITE-6, F-SITE-7, F-SITE-10, F-ROLE-2, F-ROLE-3, F-ROLE-6, F-UI-9 |
| R3 | F-MD-3, F-MD-4, F-MD-5, F-MD-6 |
| R4 | F-MAP-6, F-MAP-7, F-REG-3, F-DRN-7, F-DRN-13, F-AI-4, F-AI-5, F-AI-9, F-ALT-7, F-SITE-5, F-OPS-2, F-ROLE-7, F-SITE-9 (imports) |
| After R4 (D72–D73) | F-UI-11 (F-MAP-5 extended to trail packs) |
| Phase 2 | F-REG-4, F-DRN-6, F-DRN-8, F-DRN-9 |

---

## 14. Remaining open items

The 14 earlier open questions were answered on 2 Dec 2026 and are now decisions D14–D27. These details are still to be filled in. Technical open items (SMS, cloud, weather and camp-link providers, the test-drone streaming checks, map tiles) are in TRD §20.

| # | Item | Needed by |
|---|---|---|
| O1 | Exact Karnataka trail for the pilot, and the authority to approach | Before pilot planning |
| O2 | Wearable device to buy for the pilot (BLE tag, GPS tracker, LoRa tracker…) | Before pilot hardware order |
| O3 | Field station hardware. **Answered for the pilot (D74):** any laptop or desktop, processor only at 1 frame a second; GPU optional. Confirm on the pilot laptop with its own footage | Before pilot |
| ~~O4~~ | **Decided (D39):** permissive-licence models; the specific model is chosen by benchmark in build step 5 | — |
| O5 | Per-trekker price, and default retention period for new customers | Before first contract |
| O6 | First booking platforms to onboard to the booking API | Before pilot |

## 15. Success metrics (proposed)

| Metric | Target for pilot |
|---|---|
| Zones visually confirmed within their patrol interval | ≥ 90% of the time during trek hours |
| Person detection recall on evaluation footage (daylight, open trail) | ≥ 90% |
| Time from detection to operator alert | < 10 s |
| Overdue/missing trekkers flagged before a manual report | 100% of cases in the pilot |
| False alerts per operator hour | Tracked; target set after first week of data |
| Data loss during offline periods | Zero |
| Personal data stored | Zero |

---

## 16. Building it with Claude — suggested approach

This is a recommendation for how to split the work so Claude (Claude Code) can build it in steps. It is not a confirmed decision.

**Suggested stack**
| Layer | Suggestion | Why |
|---|---|---|
| Field station backend | Python (FastAPI) | Same language as the AI and video tooling |
| AI | PyTorch / ONNX Runtime detection + tracking behind a **swappable model interface** (D26); OpenCV; GStreamer/FFmpeg for RTMP/RTSP | Runs on GPU or CPU, works offline; model can change once the licence is chosen |
| Local database | PostgreSQL + PostGIS (or SQLite + SpatiaLite for very light setups) | Spatial queries for corridors, zones, polygons |
| Dashboard | React + TypeScript; MapLibre GL with the site's offline map pack (D72); plain map from the site's own geometry when there is no pack (D69) | Fixed layouts per page (D68), works without internet |
| Sync | Append-only event log with an outbox queue to the cloud hub (India region) | Simple, reliable offline sync |
| Checkpoint & GPS apps | Installable web app (PWA) with offline storage | No app-store install needed for trekkers |
| Live relay (1a) | Off-the-shelf relay apps (screen broadcast or mirroring + OBS); no custom app | Live video from any drone app (D63). DJI Mobile SDK app moves to Phase 2 (D64). |
| Packaging | Docker Compose for the field station | One-command install on a laptop |

**Build order:** see TRD §18, grouped by release (Section 13).

Each step should come with automated tests and sample data (a sample route, a sample registration CSV and short sample drone clips) so progress can be checked without flying.

---

## Appendix A — Hardware price reference (US, Aug 2026, approximate)

Collected during discovery. Prices vary by bundle and dealer.

| Item | Type | Approx. US price |
|---|---|---|
| DJI Mavic 3T | Thermal drone | ~$6,800+ |
| DJI Matrice 4T | Thermal enterprise drone | ~$7,000–8,000 |
| DJI Matrice 4TD | Dock-ready thermal drone | ~$9,800 |
| DJI Dock 3 + Matrice 4TD | Docked system | ~$23,400 before installation |
| DJI Matrice 30T | Thermal enterprise drone | ~$9,600–12,600 |
| DJI Mavic 2 Enterprise Advanced | Thermal drone (legacy) | ~$6,500–7,000 new; mostly used now |
| DJI Zenmuse H20T / H30T | Thermal payload (not a drone) | ~$10–11k / ~$11–13k |
| DJI Zenmuse XT2 / XTR / XTS | Thermal payloads (older) | ~$4k–10k+ |
| Autel EVO II Dual 640T V3 | Thermal drone | ~$3,700–4,800 |
| Autel EVO Max 4T | Thermal enterprise drone | ~$5,700–9,000 |
| Skydio X10 | Autonomous thermal drone | ~$15,000; $20–25k+ with dock/software |
| FLIR AX8 / B60 / E40 / T650sc | Fixed or handheld thermal cameras (not drone payloads) | ~$1,250 / ~$8k / ~$4k / ~$22.5k |

**Hardware progression for customers:** consumer RGB drone (₹30–80k, daylight) → Autel 640T (~$3.7k, thermal) → Mavic 3T (~$6.8k) → Matrice 4T (~$7–8k) → Skydio X10 (~$15k) → docked system ($20k+, 24/7). Same platform throughout; more hardware unlocks more features.

## Appendix B — References from discovery
- ABC News (June 2026): AI thermal drone finds hikers 500 m off-track in Kosciuszko National Park.
- Times of India: drone monitoring of pilgrim route at MM Hills after leopard attack.
- Indian Express: Karnataka Forest Department SOP on trail access, permits, guides and GPS monitoring.
- DJI Mobile SDK documentation and product compatibility list.
- Eagle Eyes Search, DroneSAR, TEXSAR ADIAT, ClearSpot, DroneSense, DJI FlightHub 2, Skydio X10 product pages.
- U.S. National Park Service guidance on uncrewed aircraft.

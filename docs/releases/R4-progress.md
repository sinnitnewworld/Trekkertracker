# Release R4: Smarter detection and integrations — build notes

| | |
|---|---|
| **Release** | R4 (PRD §13, TRD §18), the last release of Phase 1 |
| **Date** | 3 December 2026 |
| **Status** | **Software built and tested.** The detection rules are ready, but no hazard detection model has been chosen or tested on real footage. 360° analysis waits for TQ8. See "Waiting for you". |

> **QA pass, 4 December:** a full check against the PRD, TRD, scenarios, architecture, design system, accessibility and security, with fixes. See [docs/qa/qa-report.md](../qa/qa-report.md), the [traceability matrix](../qa/traceability.md) of all 333 requirements, and the [acceptance testing checklist](../qa/uat-checklist.md).
>
> **Try it on GitHub, 4 December:** a codespace on this repository builds and starts the station with the demo site (`.devcontainer/`, `deploy/field-station/codespace.sh`, README part D). GitHub's own HTTPS link replaces the station certificate; drone video can't reach a codespace. CI checks the codespace config; it hasn't been run in a real codespace yet (UAT I1b).
>
> **Installer, 4 December (ADR-030, T-OPS-1):** the field station now installs with one command on Ubuntu LTS (`sudo deploy/field-station/install.sh`): HTTPS on the site Wi-Fi with the station's own certificate, start at boot and after a power cut, disk encryption required, daily backup, and `trekker-station` for status, logs, backup, restore and updates. To try it on your own laptop, Docker Desktop and `try.env` run the same containers. See [deploy/field-station/README.md](../../deploy/field-station/README.md) and UAT section 0.

> **Any laptop or desktop, and person detection, 4 December (ADR-031, D74):** the station now installs on a Mac (`install-mac.sh`), Windows (`install-windows.ps1`) or Linux (Ubuntu, Debian and others), all with Docker. It downloads a person-detection model once, D-FINE small (Apache-2.0), checks it and uses it: it cuts each frame into 6 overlapping tiles and analyses 1 frame a second on a laptop processor, 5 with an NVIDIA GPU. In tests on drone footage it found about four in five of the people a model 7 times slower finds. It is trained on everyday photos whose commercial terms are still being checked, so it's for the pilot. Your MacBook Pro is the first station: UAT I1c and I1d, and README part B2 and E.
>
> **Kannada and Hindi, 4 December (T-UI-10):** the guides' checkpoint screens, the group leaders' tracker page and the pilot page are in English, Kannada and Hindi. A phone set to Kannada or Hindi opens in that language; **Language · ಭಾಷೆ · भाषा** on each screen switches it. The dashboard is still English, and so are messages from the station. The translations were written without a native speaker: have guides check them (UAT C10). See [qa-report.md §4c](../qa/qa-report.md).
>
> **Plan a trek from the trail list, 4 December (D73):** the Treks page now lists 40 trails that 16 organisers run, including Indiahikes, Trek The Himalayas, Bikat Adventures, Trekup India, YHAI, Bangalore Mountaineering Club, Plan The Unplanned, Bengaluru Trekkers, Muddie Trails, Tripbae and Treks and Trails India. Pick the organiser, the trail, the group size and the start date and time; the trail's facts and its offline map load beside the form. Drone permission is marked not checked for every trail. See [qa-report.md §4b](../qa/qa-report.md).
>
> **Offline map pack, 4 December (D72, closes TQ5):** each site can now have an offline map made once on the field station while it is online: an OpenStreetMap base map cut to the site's area, and Copernicus terrain for hill shading, contour lines and placing drone sightings on the ground. Make it on the Map page (**Make the offline map**) or with `tt-admin map-pack --site-id …`. The demo has made-up terrain, labelled as such. See [qa-report.md §4a](../qa/qa-report.md).

## What is new

| What | Who uses it | What it does |
|---|---|---|
| **Hazard alerts** (A4 fall, A8 dangerous animal, A9 fire or smoke, A10 trail blocked) | Operator | When the drone's model reports one of these classes above the site's confidence setting, it raises an alert with the zone, the position and the evidence picture. These alerts go through the same steps as every other alert: acknowledge, dismiss, look again, escalate. Fire is critical; smoke, wildlife and obstruction are warnings. |
| **Wildlife list** (dashboard → Setup) | Site lead | The drone alerts only for the animals on this list, and only within 300 m of the trail. Every other animal is ignored (D44). It starts with elephant, leopard, tiger, bear, gaur, bison, wild boar and king cobra. Changing it needs a fresh authenticator code. |
| **Group spread out** (A5, from GPS) | Operator | "G-1 is spread over 640 m of trail: 1 person ahead of the rest". It uses individual GPS fixes along the route, needs two checks in a row, and ignores fixes older than 15 minutes. |
| **Look again automatically** (F-ALT-7) | Pilot | A zone with an open alert, or with a "look again" request newer than its last check, goes to the top of the pilot's list, marked **Look again**. At night only a thermal drone gets zones. |
| **Was the drone right?** (Alerts) | Operator | Drone alerts have **Right / Wrong / Not sure** buttons. **Setup → Detection feedback** shows how often each model was right at this site. The CSV download is the evaluation set for checking a new model before it is used. It holds no personal data: class, confidence, time, model and the evidence hash only. |
| **Zone reference pictures** (Setup) | Site lead | A picture of each zone on a normal day, to compare with the live view when the trail may be blocked. Pictures are kept until retired; retention never deletes them. |
| **Weather forecast** (pilot page) | Pilot | When the station is online it fetches the forecast for the site every 30 minutes and keeps it for when the link drops. The pilot sees what the weather is now, the next 6 hours, how old the forecast is, and whether the chosen drone is within its limits (gusts count too). A patrol start uses a forecast under an hour old if the pilot leaves wind and temperature blank. What the pilot sees on site comes first. |
| **This flight** (pilot page) | Pilot | Before take-off: about how many minutes this battery gives (less in the cold), the minutes kept for the way back, and the zones that fit, in priority order. |
| **Import bookings (CSV)** | Site lead (Setup), company manager (company page) | For companies not on the booking API yet. **Check file** runs every row through the same checks as the API and changes nothing; then **Import N bookings** imports the rows that passed. Columns that aren't in the template (phone numbers, for example) are listed as "not read and not stored". |
| **Permit portal export** (Setup) | Site lead | Say once which of the portal's columns hold the permit number, date, number of people and trek, and how its dates are written. After that the portal's export is uploaded as it is. Every other column (names, ID numbers) is dropped unread (D48). |
| **NFC wristbands** (Checkpoint App) | Guides | A **Tap** button next to Scan reads an NFC tag: the wristband code written on it, or else the tag's serial number. Only in Chrome on Android; other phones don't show the button. |
| **Support access (break-glass)** | Support engineer, site lead, everyone at the site | A support engineer sees no site data. They ask for access with a reason, for 1 to 4 hours. The site lead sees **Review** on the dashboard, approves or refuses it (fresh code), and can end it early. While it lasts, everyone at the site sees an amber banner: "Support access is on", who has it, until when, and why. Access is read only, and every request made with it is written to the audit log (F-ROLE-7, T-ROLE-10). |

The site lead's new **Setup** page holds support access, both imports, the wildlife list, detection feedback and zone pictures.

| Setup (desktop) | Setup (phone) | Pilot: forecast and this flight | Support engineer |
|---|---|---|---|
| ![Setup](screens/dashboard-setup-desktop.png) | ![Setup phone](screens/dashboard-setup-phone.png) | ![Pilot](screens/pilot-forecast-plan-phone.png) | ![Support](screens/support-request-desktop.png) |

## Requirements

| Requirement | State |
|---|---|
| F-AI-4 (A4, A5, A8), F-AI-5 (A9, A10, A12) | Rules built and tested with simulated detections. A12 (people at night) is A1 on a thermal model's detections, and thermal drones get zones at night. **No model for these classes is chosen yet** (see below). |
| F-AI-9 feedback labels | Built |
| F-ALT-7 automatic re-inspection | Built |
| F-SITE-5 wildlife list | Built |
| F-MAP-6 reference pictures | Built: stored, shown, kept. Comparison is by eye; there is no automatic change detection. |
| F-MAP-7 several routes per site | Built (the demo has the Ridge trail and the Valley circuit) |
| F-DRN-7 battery and flight-time planning | Built: an estimate from the drone's rated flight time; the test drones don't report a live battery level |
| F-OPS-2 live forecast, cached offline | Built: Open-Meteo or any provider with a small HTTP adapter (`TT_WEATHER`) |
| F-REG-3 CSV, F-SITE-9 permit imports, NFC | Built |
| F-ROLE-7 break-glass | Built, with screens |
| F-DRN-13 360° analysis (Avata 360) | **Not built: waits for TQ8**, a way to convert `.OSV` files. Uploading one gives a clear message. Until then the Avata 360 flies in single-lens mode, and any 360° coverage would only ever count near the drone. |

## Tests

* Server: **142 tests pass** (12 new for R4). They cover hazard rules and the wildlife distance limit, the 2-in-a-row rule for group spread, look again, labels and the CSV, reference pictures, the forecast for Open-Meteo and for an HTTP provider (including offline), the flight plan in the cold, CSV and permit imports (dry run, row problems, dropped columns, personal-data screening), and break-glass (who can ask, approve and end; read only; audited).
* Browser: **47 checks pass** on a fresh demo database. These 6 are new:
  * the pilot's forecast and flight plan
  * marking a drone alert as right (a GPS alert doesn't ask)
  * the site lead approving support access, with the banner appearing
  * the wildlife list, a CSV import with one good row and one bad, and the feedback table
  * the support engineer's request page and their read-only dashboard
  * ending access early, and the Setup page on a phone with no sideways scrolling

## Demo

The demo also has:
* an acknowledged "Trail may be blocked (fallen tree)" alert, as if seen by the drone
* a pending support request from `demo-support-engineer`
* a sample forecast, labelled "Sample forecast (demo data, not real)"

## Known limits

* **No hazard models yet.** The rules take whatever classes a detector reports (fall, fire, smoke, obstruction, animal names). A model for them still has to be chosen from permissively licensed ones (Apache-2.0, MIT or BSD) and measured on your footage with the feedback CSV before it is trusted.
* **Open-Meteo's free tier is for non-commercial use.** A commercial operator needs Open-Meteo's paid plan or another provider. No forecast source is on by default.
* **NFC** works only in Chrome on Android, over HTTPS. iPhones type or scan the printed code.
* **Reference pictures** are compared by eye, not automatically.
* The **flight plan** is an estimate from rated flight time and cruise speed; wind isn't modelled.

## Waiting for you

* **Drone tests (V2):** the relay apps for the Potensic Atom 2, and the HDMI capture card with the DJI Avata 360 on the MacBook. The pilot page's capture-device field takes `avfoundation:0`.
* **TQ8:** a way to convert Avata 360 `.OSV` recordings, before 360° analysis.
* **Hazard models:** choose them, then label a few hundred detections from your sites to check them.
* **Weather provider and plan** (`TT_WEATHER=open-meteo` or `http:<url>`).
* Each site's **wildlife list** and **zone reference pictures**.
* **NFC tags**, if you use them, written with the wristband code as a text record.

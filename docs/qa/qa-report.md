# QA report: full build (R1–R4)

| | |
|---|---|
| **Date** | 4 December 2026; second full pass 9 December 2026 (§0) |
| **Branch** | `ccr-0764290e-nwsxvq` |
| **Scope** | Everything built for PRD §13 / TRD §18, releases R1 to R4 (software parts) |
| **Verdict** | **Ready for your acceptance testing on the demo. Not ready for a live site.** The software does what the documents ask for most requirements, and every gap is listed below. A live site still needs real drone and footage tests, the AI models chosen, signed updates and an independent penetration test. The installer (with TLS on the field network) is built and must be tried on the station laptop. |

## 0. Second full QA pass, 9 December 2026 (after D74–D81)

85 commits and about 13,000 changed lines since the pass below: person detection (D-FINE), installers for Mac, Windows
and Linux, map packs and the trail list, recordings and replay, the second look, the Review page, search help and
the training kit.

| Check | Result |
|---|---|
| Server tests (real Postgres + PostGIS) | **235 pass** |
| Browser tests (fresh demo, axe on every screen, phone/tablet/desktop) | **62 checks pass** |
| Lint and type checks (ruff, TypeScript), translations complete (kn, hi) | Clean |
| Python packages (pip-audit) | No known vulnerabilities |
| Web packages (npm audit, including build tools) | 2 found in the build tool, fixed (Vite 6.4.6, esbuild 0.25.12); now 0. They affected only the developer's preview server, never the station |
| Installer scripts (shellcheck) | Clean after one rename |
| Every API route checked for a login and a permission (232 routes, automated listing) | All guarded. The 29 without a user login use a device, partner, sync-node or tracker token, or are the health check, the CSV template, and two internal routes the web front blocks from outside |
| Every route that loads a record by its id checked for a site check | One gap, fixed (1 below) |
| Requirements | 343 IDs: 268 built and tested, 40 partly, 17 need hardware or footage, 12 not built, 6 Phase 2 ([traceability.md](traceability.md)) |

**Found and fixed in this pass**

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | Camp links (security) | On a server not tied to one site (the cloud), an operator of any site could list and mark every site's satellite messages | Messages are shown only to the site of the camp that sent them; test added |
| 2 | CSV downloads (security) | Text typed by people (trek, group, company names) went into CSV files as is; a value starting with `=` would run as a formula when opened in Excel | Such cells get a leading apostrophe and open as plain text; test added |
| 3 | Overview | "On the trail" counted trekkers only, while the groups table below counted staff too, so the two numbers disagreed | The card counts everyone out there and says how many are staff; test checks both agree |
| 4 | Zone lists | Zones were sorted as text: Zone 1, Zone 10, Zone 11, Zone 2 | Number order everywhere zones are listed; test added |
| 5 | Build tools | Known vulnerabilities in Vite and esbuild | Upgraded |

**Seen, not changed (minor)**
* On a phone, wide tables (groups today) scroll sideways inside their box, with no hint that they do.
* New wristband codes are 22 characters: fine for printing or scanning, too long to write on a blank band by hand.
* The pilot page's file picker is the browser's plain button.
* The 4 December "still open" items below are unchanged: real drones, real footage measurements, signed updates,
  an independent penetration test. The internal one follows this pass ([security-review.md](security-review.md)).

## 1. What was checked

| Check | How | Result | Details |
|---|---|---|---|
| Requirements (PRD, TRD, edge cases) | Every one of the 337 requirement IDs looked up in the code and tests | 262 built and tested, 40 partly, 17 built but need hardware or footage to prove, 12 not built, 6 Phase 2 by plan (updated after the offline map pack, D72, the trail list, D73, the installer, ADR-030, and Kannada and Hindi on the phone screens) | [traceability.md](traceability.md) |
| Scenarios (SCENARIOS.md) | All 41 scenarios against the decisions in §0 | 24 handled, 11 partly, 2 not handled, 3 out of scope by decision, 1 site-setup task | [scenarios-and-architecture.md](scenarios-and-architecture.md) §1 |
| Architecture | Containers, communication, deployment compared with docs/architecture | 8 differences (the map difference is closed by D72, the installer by ADR-030); signed updates and mutual TLS remain | [scenarios-and-architecture.md](scenarios-and-architecture.md) §2 |
| Design system | Rules checked in code and on screenshots: icon + word for status, red only for action now, 44 px touch targets, no sideways scroll, banner on every screen, sentence case, 24-hour time | 3 breaks found and fixed (below) | §3 |
| Accessibility | axe-core (WCAG 2.1 A and AA) on every screenshot, light and dark mode; touch-target size check on phones and tablets | No serious or critical findings | `apps/web/e2e/run.mjs` |
| Security | Code review: auth on every route, cross-site ids, sessions, uploads, XML, headers, logs, dependencies | 6 problems found and fixed; 6 items open | [security-review.md](security-review.md) |
| Privacy | No personal data of trekkers in any table, log, export or sync payload | Pass; draft record of processing for legal review | `test_schema.py`, `test_r4.py`, [../compliance/record-of-processing.md](../compliance/record-of-processing.md) |

## 2. Automated tests

| Suite | Result |
|---|---|
| Server (pytest, real Postgres + PostGIS) | **173 pass** |
| Browser (Playwright, fresh demo database, axe on every screen) | **57 checks pass** |
| Field station install (CI: builds the image, starts it with Docker Compose, checks HTTPS, the HTTP redirect, the certificate download and the security policy, loads the demo; Trivy image scan) | **Passes** (4 Dec 2026). The first runs found and fixed: the certificate download was redirected, the demo loader couldn't run on an installed station, and the scan flagged old MediaMTX, Debian and pip packages (now MediaMTX 1.21.4, Python 3.13.17 with Debian security updates, no pip or uv in the image: 0 high or critical findings) |
| Lint (ruff) and type checks (TypeScript, web and design system) | Clean |
| Dependency audit | `npm audit`: 0 known issues. `pip-audit` (CI) found known vulnerabilities in Starlette and pytest; both upgraded |

## 3. Problems found and fixed in this QA pass

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | Map page | After a successful **Check and publish**, the page showed "This version is already published" as an error instead of the success message. **Discard draft** had the same fault. | The page no longer reloads a draft that has just been published or discarded. Browser test now covers publishing. |
| 2 | Map preview | The size cap was on the whole figure, so the legend was drawn over the map. | The cap is on the drawing only. |
| 3 | Status banner | It said "All systems working" in green next to a warning such as "Background checks not started". | With a warning it now says "Working. Something needs a look" in amber. |
| 4 | Alerts | The alert sound and banner were checked every 5 s, which alone could use the whole 5-second alert budget (T-ALT-2). | Every 2 s. |
| 5 | Design system | Two buttons used the red "danger" style, which is only for Escalate (**Stop sharing**, **End patrol**). | Secondary and primary. |
| 6 | Design system | Some status badges showed colour and word but no icon. | Ok, warning and alert badges always have an icon. |
| 7 | Sync tooltip | "Last synced" time could show in 12-hour format. | 24-hour, like everywhere else. |
| 7a | Status banner | "Background checks stopped at" was in UTC; every other time is the site's local time. It also didn't say what stops working. | Site time, and "no overdue or missed-checkpoint alerts until restarted". |
| 7b | Admin, People | The platform admin's row put its buttons beside the role, unlike every other row. | Buttons always on their own line. |
| 8–13 | Security | Body size, XML entities, video overlay across sites, satellite messages across sites, browser headers, vulnerable Starlette and pytest versions | See [security-review.md](security-review.md) |

## 4. Not built, or not proven

The full list is in [traceability.md](traceability.md) under "Open items". The ones that matter most:

**Blocks a live site**
* ~~Installer (T-OPS-1)~~ **built 4 Dec 2026** (ADR-030, `deploy/field-station`): one command on Ubuntu LTS, HTTPS on the site Wi-Fi with the station's own certificate, start at boot and after a power cut, disk encryption required, daily backup. **Not tried on a real station laptop yet** (UAT section 0). **Since 4 Dec (ADR-031, D74):** also Mac and Windows installers, Debian and other Linux, and person detection with D-FINE small (6 tiles, 1 frame a second on a processor), installed and benchmarked in the station image in CI; the Mac and Windows installers are parsed and dry-run on GitHub's Mac and Windows machines, and a CUDA image is built (not run on a real GPU). UAT I1c–I1e.
* **Signed updates** (T-OPS-2) and infrastructure as code (T-OPS-5).
* **AI models**: people are detected with D-FINE small (Apache-2.0; D74), off the shelf and trained on everyday photos whose commercial terms are still being checked, so pilot only; not yet measured on your own trail footage. Hazard models must still be chosen (Apache-2.0, MIT or BSD only) and measured.
* **Real drones**: the video path, relay apps and 360° handling are tested with simulated streams only (V1–V7, TQ4, TQ8).

**Built differently, now accepted and recorded** (PRD D67–D71, ADR-024–028, 4 Dec 2026)
* Screens refresh by polling (2 s for alerts, 10–30 s elsewhere), not one WebSocket (D67).
* Fixed layouts per page instead of resizable panels (D68).
* The map is drawn from the site's own geometry (D69). **Since D72** a site can have an offline map pack (OpenStreetMap base map, Copernicus terrain with hill shading and contours); the plain map is the fallback.
* One background process instead of separate services (D70).
* Evidence pictures around alerts instead of continuous video recording (D71).

**Not built**
* Translations for the dashboard (the phone screens are in Kannada and Hindi since 4 Dec 2026, §4c).
* MQTT wearable ingest, UPS and temperature readings, "camera not facing the ground" warning, automatic zone check from telemetry, erasure requests, moving a station to another site, season calendar and quotas, "not visible from the air" zones, the "Record a turn back?" suggestion.

## 4a. Offline map pack (added after the QA pass, D72)

Built: the pack maker on the station, the detailed map with hill shading and contour lines, the Offline map card on the Map page, and sightings placed on the terrain. Tested with a made-up world map and made-up terrain, and with a real Copernicus terrain download (10 × 9 km: 3 seconds, about 0.5 MB). **Not tried yet:** the real OpenStreetMap download from build.protomaps.com, which the build environment could not reach. Try it once on the station (UAT A14).

| Detailed map (demo terrain, made up) | Plain map (no pack) | Offline map card |
|---|---|---|
| ![Detailed map](../releases/screens/dashboard-map.png) | ![Plain map](../releases/screens/dashboard-map-plain.png) | ![Map pack card](../releases/screens/dashboard-map-pack-desktop.png) |

## 4b. Plan a trek from the trail list (added after the QA pass, D73)

Built: a catalogue of 40 trails run by 16 organisers (national companies, YHAI, and Bengaluru and Maharashtra weekend groups), grouped by where the organiser is based and by state, a **Plan a trek from the trail list** form on the Treks page (organiser, trail, group size, start date and time), the trail's facts and sources, its offline map, linking the trail to a route on the site's map, and a warning when that route is more than 5 km from the trail's known points. Tested in test_map_pack and the browser suite (e2e: plan from the trail list). **Drone permission is not checked for any trail.** 14 trails have no reliable points yet and need a GPX track. The demo's trail map (Kudremukh) uses made-up terrain; make real packs on the station (UAT A16).

![Plan a trek](../releases/screens/dashboard-plan-trek-desktop.png)

## 4c. Kannada and Hindi on the phone screens (added after the QA pass, T-UI-10)

Built: the guides' checkpoint screens, the group leaders' tracker page and the pilot page are in English, Kannada and Hindi. A phone set to Kannada or Hindi opens in that language; a **Language · ಭಾಷೆ · भाषा** switch on each screen changes it. The Kannada and Devanagari letters come with the app (Noto Sans, OFL), so they show on phones and laptops without those fonts. The texts live in `apps/web/src/locales/kn.json` and `hi.json` (English is the key, so a missing word shows in English, never blank), and CI fails if any text on these screens has no translation (`scripts/check-locales.mjs`). The browser suite switches the guide screens to Kannada and Hindi and the tracker page to Kannada, with the accessibility audit on each.

**Not done:** the dashboard and the other office screens are English. Messages that come from the station (for example "Wrong PIN") are English. Lines already under **Recent** on a guide's phone stay in the language they were written in. **The translations were written without a native speaker:** have a Kannada-speaking and a Hindi-speaking guide check them before a site relies on them (UAT C10).

| Checkpoint, Kannada | Checkpoint, Hindi | Tracker, Kannada |
|---|---|---|
| ![Checkpoint in Kannada](../releases/screens/checkpoint-kn-phone.png) | ![Checkpoint in Hindi](../releases/screens/checkpoint-hi-phone.png) | ![Tracker in Kannada](../releases/screens/tracker-kn-phone.png) |

## 5. Your acceptance testing

See [uat-checklist.md](uat-checklist.md): about 2 hours on the demo, no drone needed. The drone tests (V1–V7) come after, at a permitted site.

## 6. Screens added in this pass

| Admin: sites | Admin: a new login, shown once | Admin on a phone | Map editor |
|---|---|---|---|
| ![Admin sites](../releases/screens/admin-sites-desktop.png) | ![New login](../releases/screens/admin-new-login-desktop.png) | ![Admin phone](../releases/screens/admin-sites-phone.png) | ![Map editor](../releases/screens/dashboard-map-editor-desktop.png) |

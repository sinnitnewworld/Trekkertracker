# Acceptance testing checklist (UAT)

For you to try the whole build on the demo, without a drone. About 2 hours. Tick each row, or note what went wrong and on which device.

**Start it** with the installer: on your own laptop with Docker Desktop (quickest), or on the Ubuntu station laptop. Steps in [deploy/field-station/README.md](../../deploy/field-station/README.md); section 0 below checks the install itself. The developer way (build, migrate, run the server and `tt-worker` by hand) is in the [R1 build notes](../releases/R1-progress.md#how-to-try-it-now-acceptance-testing).

**What to look for everywhere:** plain words, no jargon; a status always has an icon and a word; red only when something needs action now; nothing scrolls sideways on a phone; times in 24-hour format; the status line at the top of every staff screen.

## 0. Install

| # | Who | Do this | You should see | ✓ |
|---|---|---|---|---|
| I1 | You, own laptop with Docker Desktop | In `deploy/field-station`: `docker compose --env-file try.env up -d --build`, then `docker compose --env-file try.env exec app python -m tt_server.demo` | The demo logins printed; https://localhost:8443 opens after the certificate warning | |
| I1b | You, any browser, no install | GitHub → Code → Codespaces → create a codespace on this branch (README part D); wait for "Trekker Tracker is running" | The link opens the login page; `codespace.sh code operator` gives a code that logs you in; `/checkpoint.html` works on your phone once the port is public or you are signed in to GitHub | |
| I1c | You, your Mac (FileVault on, Docker Desktop running) | In Terminal, in the repository: `deploy/field-station/install-mac.sh --demo` | Each step ticked; "D-FINE small installed"; the addresses and "Demo logins (private)"; after a restart and sign-in the station is back by itself || **5 Dec 2026, MacBook Pro 16" 2019 (Intel, 12 threads, macOS 26.4.1, Docker Desktop 4.101):** installed and running; model installed; start, backup and keep-awake items loaded. Found two gaps, now in the installer: Docker Desktop needs *Allow privileged port mapping* for phones to reach ports 80/443, and the station certificate is now added to the keychain. Later the same day: with privileged port mapping on, `https://192.168.0.105/health` and `/station-ca.crt` answer 200 from the network. The sign-in start item failed (`docker: command not found`: sign-in items don't see Docker's folder), and so would the backup; fixed in the installer (PATH for sign-in items, opens Docker Desktop itself). Reinstalled on the Mac with that fix: passwords and data kept, the installer confirmed the network address and the keychain trust, and all three sign-in items (start, backup, keep-awake) now finish with exit code 0. Phone test and restart test still to do |
| I1d | You, your Mac, with one of your own drone clips | `~/TrekkerStation/bin/trekker-station admin benchmark --video <clip> --detector dfine-s --fps 1` (copy the clip into the station first, see README part E), then watch Activity Monitor and the Mac's temperature for 20–30 minutes of a live patrol | About 1 analysed frame a second or more; the dashboard's frames-analysed number stays steady; the Mac doesn't slow down from heat || **5 Dec 2026, same Mac, generated test clip:** 0.7 analysed frames a second with Docker limited to 4 CPUs (p50 latency 1.4 s). Second run 0.78 (p50 1.23 s, p95 1.47 s). Re-run with 8 CPUs and with your own drone clip; heat run still to do |
| I1e | Someone with a Windows 10/11 PC (BitLocker or Device encryption on, Docker Desktop running) | PowerShell as administrator: `powershell -ExecutionPolicy Bypass -File deploy\field-station\install-windows.ps1 -Demo` | Same as I1c; Windows asks nothing about the firewall; the site Wi-Fi is set to Private | |
| I2 | Site lead, Ubuntu station laptop (encrypted disk) | `sudo deploy/field-station/install.sh --demo` | Each step ticked, then the addresses, "Demo logins (private)" and the backup and BIOS notes | |
| I3 | Site lead | Run it once on an **unencrypted** test laptop without `--allow-unencrypted` | Stops: "the system disk is not encrypted…" | |
| I4 | Guide, phone | Open `http://<station>/station-ca.crt`, install the certificate, then `https://<station>/checkpoint.html` | No certificate warning; the camera scan works | |
| I5 | Site lead | Pull the station's power plug, then switch it on again | Within about 2 minutes the dashboard is back with the same data, no one ran a command | |
| I6 | Site lead | `sudo trekker-station backup`, then `trekker-station status` | A backup file in /var/lib/trekker-station/backups; every part "running" | |
| I7 | Site lead, during a running trek | `sudo trekker-station update <folder>` | Refused: "a trek is running; updates wait until every trek is closed" | |

## A. Set up (platform admin and site lead)

| # | Who | Do this | You should see | ✓ |
|---|---|---|---|---|
| A1 | Platform admin, laptop | Open `/admin.html`, log in as `demo-platform-admin` | Sites page: the demo site, live, with retention and permission to fly | |
| A1a | Any staff member, laptop | Log in with username and password only | No code box; the dashboard opens. Changing settings, people or exports then asks for the 6-digit code from the authenticator app (works with the phone offline) | |
| A1b | Operator, laptop | Open Overview while a drone patrol is live | Map on the left; alerts and the drone's live video with boxes on the right, without scrolling on a 1440×900 screen | |
| A1c | Site lead, laptop | Open Treks | **Plan a trek from the trail list** is the first card: pick an organiser, then a trail; each trek's readiness list shows only items still to do | |
| A2 | Platform admin | People → Add a person "Ravi (operator)", username `ravi.op` | Asks for your code, then shows the login **once**: temporary password and a QR code for the authenticator app | |
| A3 | Platform admin | Give Ravi the Operator role at the demo site | The role appears on his row | |
| A4 | Platform admin | Companies → make an API key for Trek Co, then revoke it | The key is shown once; after revoking it shows "Revoked" | |
| A5 | Platform admin, phone | Repeat A1 on a phone | Same pages, no sideways scrolling | |
| A6 | Site lead, laptop | Dashboard `/`, log in as `demo-site-lead`, Map → Edit the map | "Draft started… Nothing changes on the trail until you publish" | |
| A7 | Site lead | Add a route from a GPX or KML file (one from your phone's GPS app, or Google Earth) | "Route imported", the route on the preview | |
| A8 | Site lead | Check and publish straight away | A plain list of what's missing, e.g. "Add at least one entry point" | |
| A9 | Site lead | Split into zones; add an entry and an exit; add a checkpoint at 45 minutes; Check and publish | "Version N is published. Treks scheduled from now use it." | |
| A10 | Site lead | Setup → On duty now: put Ravi on duty as operator | He appears in the list | |
| A11 | Site lead | Setup → Checkpoint phones and tracker gateways: set up a tracker gateway | Its token is shown once | |
| A12 | Site lead | Setup → Outside agencies: add the forest range office with a phone number | It appears in the table | |
| A13 | Site lead | Treks → Schedule a trek for tomorrow on your new route | It's in "Scheduled from today" | |
| A14 | Site lead, laptop **online** with `tt-worker` running | Map → Offline map → **Make the offline map** | "Making the map pack…" with steps, then Contents, size and date. The map now shows roads, rivers and villages with hill shading, and the credits "© OpenStreetMap contributors" and Copernicus. No country borders anywhere | |
| A15 | Site lead | Turn off the laptop's internet, reload the dashboard | The same detailed map, still complete | |
| A16 | Site lead, laptop **online** with `tt-worker` running | Treks → Plan a trek from the trail list → pick an organiser and a trail with known points → **Make the trail's map**; then link the trail to a route and schedule a trek for 10 people | The trail's facts and sources show, with "Drone permission not checked". The map opens on the trail's area. The trek appears under upcoming treks with the organiser, trail and 10 people. If the linked route is far from the trail, a warning says so | |

## B. Control room (operator)

| # | Who | Do this | You should see | ✓ |
|---|---|---|---|---|
| B1 | Operator, laptop | Log in as `demo-operator` | Status line at the top; two alerts for G-1 (late at Stream crossing, off the trail) and a sound | |
| B2 | Operator | Shift → Station health | A row per check: background checks, disk, AI hardware, media server, drones, cloud, clock | |
| B3 | Operator | Stop `tt-worker` for 2 minutes, then look at the status line | Red: "System down. Use the paper pack and radio." with "Background checks stopped at HH:MM" (no overdue alerts fire without it). Start it again: back to normal within a minute | |
| B4 | Operator | Acknowledge the off-trail alert | Marked Acknowledged; the sound stops | |
| B5 | Operator | Escalate the late alert | Incident INC-n with a radio script and the last known position | |
| B6 | Operator | Queue an SMS, then **Cancel waiting SMS** | The message shows Cancelled | |
| B7 | Operator | Record a handover to the forest range office | "Handed to Forest range office" with the time | |
| B8 | Operator | Shift → hand over to another operator | They see the open items and take over | |
| B9 | Operator | Treks → Close trek | Refused, with who is still on the trail | |
| B10 | Operator | Set no-fly (weather), then allow flying again | Zones show "No drone check"; the status line says no drone | |
| B11 | Operator, tablet and phone | Repeat B1 | Same information, no sideways scrolling | |

## C. Trail (guide and group leader)

| # | Who | Do this | You should see | ✓ |
|---|---|---|---|---|
| C1 | Guide, phone 1 | `/checkpoint.html`, device code, `demo-guide` with the PIN | "Day list loaded", "Everything sent" | |
| C1a | Site lead and guide, phone 2 | On the station: `trekker-station add-phone "Gate phone 2"` (or dashboard → Setup → Checkpoint phones → Set up). Scan the QR code with the phone's camera app and open the link | The Checkpoint page opens straight at "Guide name and PIN", with no device code to type; the address bar no longer shows the code | |
| C2 | Guide | Check in BK-102 with one more person than booked | Asks for a supervisor; the site lead's PIN approves | |
| C3 | Guide | Give the group a GPS tracker (optional card) | Treks → GPS trackers shows it bound to the group | |
| C4 | Guide | Airplane mode on, scan a wristband at Stream crossing, then off | "1 waiting to send", then "Everything sent" | |
| C5 | Guide | New wristband tab: replace a lost wristband | The new code works; the old one is refused | |
| C6 | Guide | Split the group, then join it again | Both groups on the dashboard, then one | |
| C7 | Guide | Turn back two trekkers with no escort | "The control room must approve"; the operator approves from the alert | |
| C8 | Leader, phone 2 | `/tracker.html`, a wristband code, Start sharing | Position sent; "Waiting to send: None" | |
| C9 | Guide | Check the group out at the exit | Tracker App stops sharing; the GPS tracker is unbound | |
| C10 | Guide who reads Kannada (then one who reads Hindi) | On the checkpoint phone: Language → ಕನ್ನಡ (then हिन्दी); check in a group and scan a wristband | Every word on the screen is in that language, and reads naturally to them. Note any word that is wrong or unclear: the translations were written without a native speaker | |
| C11 | Leader, phone with Kannada or Hindi as its language | Open `/tracker.html` | The page opens in that language by itself | |

## D. Drones without a drone

| # | Who | Do this | You should see | ✓ |
|---|---|---|---|---|
| D1 | Pilot, phone | `/pilot.html`, `demo-pilot`, Atom 2, wind 12 | Refused with the reason | |
| D2 | Pilot | Wind 3 | The forecast, how many zones this battery covers, then Start patrol | |
| D3 | Pilot | Start scan, Scan done, "The whole zone" | The zone counted; the map colours it | |
| D4 | Pilot | End patrol | The patrol ends; the Drones page shows no live patrol | |
| D5 | Operator | After D3, before D4: dashboard → Review | "Second look" shows a look "after a zone scan" (on a real station it turns into a verdict within a minute or two); "Check what the AI found" shows close-ups with Person / Not a person / Can't tell | |
| D6 | Operator | Press "Not a person" on a snapshot | It leaves the list; the zone's count drops by one on the Overview | |
| D7 | Operator, on a real station after a flight | Review → Recorded video → a minute button | The video plays; pieces older than the site's video retention are gone | |
| D8 | Pilot | Pilot page during D5 | The pilot page has no Review panel and no snapshots to answer | |
| D9 | Operator, on a real station after a scan with someone standing half-hidden under trees | Review → a look "after a zone scan" → **Replay and look** → **Show** on a place | The video jumps to that moment at half speed with an orange box; the look says the size analysed (e.g. 1920×1080) | |
| D10 | Operator | In D9, press **Person here**, drag a box around the person, press **Save: person here** | "An alert is raised … The box is kept"; Overview shows the alert "Person seen on a replay"; the place shows "Person marked" | |
| D10a | Site lead, after D10 | `trekker-station admin labels export --out …` | The count includes "missed_by_ai: 1" | |
| D10b | Operator | In D9, a place with **Another model agrees** | It is at the top of the list, with the medium and heavy models' percentages | |
| D11 | Site lead | Upload the drone's own 4K recording of the same flight; when it is analysed, open Review | The upload finishes (slower than live: minutes per minute of video on a laptop). **The drone's own recordings** lists it with "searched at 3840×2160" (or the size it was analysed at) and its places; **Replay and look** plays it at half speed with the places marked; marking works as in D10. If it won't play, the recording is H.265: open the dashboard in Safari on the Mac, or set the drone to record H.264 | |
| D12 | Site lead | Only after a GPU training run (tools/training/README.md): `tt-admin model add dfine-s-aerial --file model.onnx --source "..."`, then `tt-admin model compare --labels <labels from days after training> --candidate dfine-s-aerial` | The model is added but the station keeps using the old one. Compare prints both models' results on your own footage, including missed people found; switch only if better | |

## E. Companies, authority, multi-day, reports

| # | Who | Do this | You should see | ✓ |
|---|---|---|---|---|
| E1 | Company manager | `/company.html`, `demo-company-manager` | Only Trek Co's bookings, with group progress; no video, no other company | |
| E2 | Authority viewer | `/authority.html`, `demo-authority-viewer` | Counts by zone, incidents, the 7-day report; no names, no video | |
| E3 | Operator | Camps page | Camp kits, the 3-day plan with roll calls, camp messages | |
| E4 | Operator | Paste a text that isn't a camp message | Refused in plain words | |
| E5 | Site lead | Reports | Evidence exports and billing (only the site lead sees these) | |
| E6 | Site lead | Setup → Import bookings (CSV) with one good and one bad row | Check file lists the bad row; import brings in the good one | |
| E7 | Support engineer, then site lead | `demo-support-engineer` asks for access; the site lead approves, then ends it | Amber "Support access is on" banner for everyone at the site while it lasts | |

## F. After this: field tests at a drone-permitted site

These need the drones and are in the R1 and R4 notes: V1–V7 device checks, streaming from the relay app or capture card, an SRT upload from the Avata, ground-marker accuracy, and measuring the time from a person appearing on video to the alert sound (target 5 s).

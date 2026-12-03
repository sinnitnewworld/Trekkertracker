# Release R2 — Companies, authority and open trails: build progress

| | |
|---|---|
| **Release** | R2 (PRD §13, TRD §18) |
| **Date** | 3 December 2026 |
| **Status** | **Built and tested in software.** Nothing in R2 needs a drone. What needs real people or decisions is under "Waiting for you". |

## What is new

| What | Who uses it | What it does |
|---|---|---|
| **Company page** (`/company.html`) | Booking companies | Their own bookings for a day, each group with its size, staff, progress along the route (percent and zone), last checkpoint, and whether it is late. Incident notices appear only after the site's operator escalates, with group, zone and status, never photos. Another company's bookings are never shown, not even as counts. |
| **Authority page** (`/authority.html`) | Forest department, police, district office | People on the trail by zone (counts only), open incidents, treks running, whether drones may fly, escalated incidents, hazard/wildlife/restricted-area events, and a 7-day table. No names, no booking refs, no evidence. Works on a phone. |
| **Evidence export with chain of custody** | Site lead, authority, compliance officer | Someone asks (with a reason and recipient), someone else approves or refuses (never the person who asked), the compliance officer prepares a zip. Each frame is checked against the hash taken when it was captured; the manifest lists every file's SHA-256 and every step; the zip's own SHA-256 is recorded and sent with the download. Each step needs a fresh second-factor check and is in the audit log. |
| **Open trails** | Site lead, operator | A site can be marked open (walk-ins allowed). Then the "fewer people than expected" and "unaccounted person" checks are off, because they would fire all day. When someone is reported missing, the operator starts a search of one zone for a set time and the full checks come back on there. |
| **Who pays for walk-ins** | Site lead | The billing policy for people registered at the gate (D49), shown in the billing counts. |
| **Reports** (dashboard → Reports) | Site lead, operator | Daily summary (CSV or printable page) and per-trek reports with counts, alerts, incidents, zone checks and billing count. Print to PDF from the browser. |
| **Group split and join** (Checkpoint App → Split or join) | Guides | A group splitting on the trail (faster and slower walkers) becomes two groups, each tracked on its own; they can join up again later. Same booking and trek only. Audited. |
| **Several drones** | Pilots, operator | Two drones on patrol at once each get their own next zone; tested. |
| **Nearest zone for off-trail incidents** | Companies, authority, webhooks | An incident from someone off the trail names the nearest zone instead of showing "–". |

## Tests

* Server: **125 tests pass** (9 new for R2: company isolation, authority counts-only, the export workflow including a tampered file, open trail and searches, billing policy, reports, split and join, two drones).
* Browser: **37 checks pass** on a fresh demo database, including the new Split or join tab, the Reports page (the operator does not see exports; the site lead does), the company page (no other company visible) and the authority page on desktop and phone with no sideways scrolling.

| Company | Authority (phone) | Reports | Split or join |
|---|---|---|---|
| ![Company](screens/company-desktop.png) | ![Authority](screens/authority-phone.png) | ![Reports](screens/dashboard-reports-desktop.png) | ![Split](screens/checkpoint-split-phone.png) |

## Demo logins

`python -m tt_server.demo` now also makes `demo-company-manager` (Trek Co) and `demo-authority-viewer`, with the same demo password and their own authenticator secrets in the demo file.

## Waiting for you

* Real accounts for the companies and the authority, and who at the authority may approve exports (the `authority_approver` role).
* Who your compliance officer is (they execute exports).
* Whether each site is a closed or open trail, and who pays for walk-ins.
* PDF reports are made by printing the page from the browser; a server-made PDF was not built.

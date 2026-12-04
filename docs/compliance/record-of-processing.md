# Record of processing activities (draft)

**Status: draft for legal review before the pilot (TRD T-PRV-5).** It describes what the software as built stores
and why. It is not legal advice. The legal basis, the data fiduciary and processor roles, and the grievance contact
must be confirmed by counsel under the Digital Personal Data Protection Act 2023 and its rules.

Trekker Tracker is built so that it holds **no directly identifying data about trekkers** (no names, phone numbers,
email addresses, ID numbers or photos as fields: T-PRV-1, D12). Drone video and evidence pictures can still show
identifiable people, so they are treated as personal data.

## 1. Processing activities

| # | Activity | Data held | Whose | Purpose | Retention (per site, set by the platform admin) | Who can see it |
|---|---|---|---|---|---|---|
| 1 | Bookings from trekking companies | Booking reference, trek date and time, number of people, whether under-18s are present and that guardian consent was confirmed. Fields that look like names, phones, emails or ID numbers are refused (T-REG-2); CSV columns not mapped are not read. | Trekking companies (no trekker identity) | Know who is expected on the trail; billing count | Kept with the trek's records | Site staff; the company sees its own bookings |
| 2 | Check-in and wristbands | Anonymous trekker and group codes (T-12, G-3), role (trekker, guide, porter, cook), wristband token, scan times and places | Trekkers and trail staff, pseudonymous | Safety: who entered, who passed checkpoints, who came out | With the trek's records | Site staff; companies see their own groups' progress |
| 3 | GPS positions | Positions from the Tracker App or a GPS tracker, linked to a group or trekker code; tracker battery | Groups and trekkers, pseudonymous | Find late or off-route groups | `position_fix_days`; unbound tracker readings 24 h | Site staff |
| 4 | Drone video and evidence pictures | Live and recorded drone video, evidence frames around alerts and checks, counts of people per zone. No face detection, face crops or re-identification (T-AI-8). | Anyone on the trail who is filmed | Safety checks of zones; evidence for incidents | Raw video `raw_video_days`; evidence `routine_evidence_days`; held for incidents `incident_evidence_days`; shorter `min_evidence_days` where a group with minors was in the zone | Site staff; leaves the system only by an approved evidence export (T-ROLE-8). Authorities see counts and incidents, not pictures. |
| 5 | Detection feedback | Operator's right / wrong / not sure on a detection, with the evidence reference | Staff (who labelled) | Measure and improve detection accuracy (evaluation set) | As the evidence it refers to | Site lead, our team |
| 6 | Incidents and notifications | Incident timeline, radio script text (location and group code), SMS to duty staff, handovers to agencies | Staff and agencies (work contacts) | Run and record the response | `incident_evidence_days` | Site staff; the company gets a notice without evidence (D46) |
| 7 | Staff and partner accounts | Username, display name, role, password hash, authenticator secret, checkpoint PIN hash, phone for duty SMS | Our staff, site staff, company and authority users | Log in, permissions, paging | While the account is active | Platform admin; site lead for their site's roster |
| 8 | Audit log | Who did what and when (no request bodies) | Staff | Accountability, security | Append-only, hash-chained (T-SEC-6) | Compliance officer, platform admin |
| 9 | Technical logs and metrics | Request method, route template, status, time; station health | — (no personal data: no query strings, bodies, frames or positions, T-PRV-4) | Operations | Rotated by the host | Our team |

Not personal data, so not listed above: the trail list (organisers' public business names, bases and websites, and trail facts, D73) and a trek's plan (organiser, trail, group size). A trek's plan never holds names or contacts of trekkers or staff.

## 2. Recipients and transfers

- Field station and cloud are run by us. Cloud region and hosting provider: **to be confirmed** (record here).
- SMS provider: **not chosen yet (TQ1)**. When chosen, it receives duty staff phone numbers and the radio script text.
- Weather provider: receives the site's coordinates only.
- Trekking companies: their own bookings and group progress, and incident notices without evidence.
- Site authorities: zone counts, escalated incidents, hazards, reports. No video or pictures.
- Outside agencies: what the operator tells them in a handover; recorded.

## 3. Security measures (summary)

Roles and scopes enforced per request (doc 11); a fresh authenticator code for settings, people, keys, retention and
exports; login and code throttling; per-key rate limit on the booking API; device tokens revocable; audit log with a
hash chain; retention job daily on station and cloud; evidence export only with approval and a checksum per file.
To be completed at installation: full-disk encryption on the field station and TLS on the field network (T-SEC-4,
T-SEC-5).

## 4. Open items for counsel

1. Legal basis for aerial imagery of people on the trail, and the notice shown at the trailhead.
2. Roles: who is the data fiduciary (site authority, us, or jointly) for each activity.
3. Retention periods per site (no defaults are shipped: O5).
4. Rights requests: how a person filmed can ask about footage, given that we hold no identity to search by.
5. Children's data: minors' evidence uses the shorter period; confirm it meets the Act's rules on children.

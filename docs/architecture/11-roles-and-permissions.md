# 11. User roles and permissions

Decision: PRD D61. Requirements: TRD §10.8 (T-ROLE-*). This replaces the Phase 1 "single role" model (D2, TRD T-SEC-2). D2's single *operator dashboard* still holds; what changes is who can log in and what each person can do.

---

## 11.1 Principles

| # | Principle | Why |
|---|---|---|
| R1 | **Least privilege.** Each role gets only what its job needs. | Limits mistakes and data exposure. |
| R2 | **The human gate stays with operators.** Only `operator` and `site_lead` can escalate an alert into an incident (D10). | Escalation is a safety decision that needs training and context. |
| R3 | **Roles are scoped.** A role always applies to a place: the whole platform, one site, one control point, or one trekking company at a site. | One person can be a site lead at one trail and have no access at another. |
| R4 | **Outsiders see only their slice.** Companies see their own groups. Authorities see site-level safety information. Neither sees other companies' data, raw person alerts, drone video or photos. | Commercial confidentiality, privacy, and avoiding panic from unconfirmed AI alerts. |
| R5 | **Evidence (drone video and photos) is the most protected data.** Only people who act on it (operators, site leads, pilots for their own stream) see it. Everyone else gets it only through a formal export. | Imagery of people is personal data (DPDP Act). |
| R6 | **Speed where it matters, extra checks where it doesn't.** Escalation is one click. Changing configuration, users, keys, retention or exporting evidence needs a fresh second-factor check (step-up). | A rescue must never wait on a password. A data export can. |
| R7 | **Works offline.** Logins and roles are cached on field stations and camp kits. Revocations apply on the next sync, and a site lead can lock an account locally at once. | Camps can be offline for days. |
| R8 | **Every account belongs to one person.** No shared logins on the dashboard. Shared phones use a device login plus a personal PIN. | The audit trail must show who did what. |
| R9 | **One person, several roles.** At a small camp the pilot may also be the operator. Roles combine; permissions add up. | Real staffing at remote camps. |

---

## 11.2 The roles

### Our team (the Trekker Tracker service team, D15)

| Role | Who | Scope | What they do | Can't do |
|---|---|---|---|---|
| **Platform admin** | Our head-office administrators | Platform | Create sites; manage staff accounts and role assignments; enrol field stations and camp kits; onboard trekking companies and authorities; issue partner API keys; publish models and releases | Make operational decisions at a site (no escalation, no alert handling) unless also given a site role |
| **Site lead** | The person in charge of a site | Site | Everything an operator can do, plus: publish map and rule changes; set the open/closed trail mode; manage the site's duty roster, outside agency contacts and device enrolments; approve check-in overrides and turn backs without escort; resolve unaccounted trekkers and close treks; lock a user locally; approve evidence exports | Platform settings, other sites |
| **Operator** | Control-room operators at the base or a camp | Site, or one control point | Watch the dashboard; acknowledge, dismiss, re-inspect and **escalate** alerts; run incidents, radio scripts, briefings and agency handovers; set the no-fly flag; shift stages; take over shifts; approve turn backs without escort | Change map or rules, manage users, export evidence |
| **Pilot** | Drone pilots | Site, or one control point | Start and end patrols; follow the planner; upload footage; manual zone checks; see the live video and AI overlay of their own patrol; see alerts in their area | Acknowledge, dismiss or escalate alerts, unless also an operator |
| **Guide (our team)** | Our guides and check-in staff | Site | Check-in, on-site and provisional registration, checkpoint scans, camp roll calls, group split and merge, turn back, check-out, for **every** group at the site | Dashboard functions |
| **Compliance officer** | Our privacy and compliance lead | Platform, or listed sites | Handle deletion requests and evidence exports (chain of custody); read the audit log; check retention | Operational actions; changing retention (that's a contract change by the platform admin) |
| **Support engineer** | Our technical support | Platform, or listed sites | Fleet view, health pages, logs, sync status, deploy approved releases | See trekker data, alerts, incidents, evidence or video. A logged, time-limited **break-glass** grant (approved by a site lead or platform admin) is needed to see more. |
| **Finance** | Our billing staff | Platform | Billing counts, reconciliation, invoices per company and site | Anything operational |

### Trekking companies (D45, D46)

| Role | Who | Scope | What they do | Can't do |
|---|---|---|---|---|
| **Company manager** | The company's owner or operations head | Their company | Everything a company viewer can do, plus: manage their own company users (add, remove, assign company roles); see their billing; ask us to rotate their API key | See other companies; see drone video, photos or raw alerts |
| **Company viewer** | The company's office staff | Their company | Company view: own bookings, groups, progress, overdue state, incident notices after escalation, reports | Any change |
| **Company guide** | Guides employed by the company, using our Checkpoint App | Their company's groups at a site | Check-in, roll calls, scans, split, merge, turn back and check-out, **only for their own company's groups** | Check in or move other companies' groups; dashboard |

### Site authority (forest department, temple board, village council)

| Role | Who | Scope | What they do | Can't do |
|---|---|---|---|---|
| **Authority viewer** | Forest officials and similar | Site | Read-only authority view: people on the trail by zone (counts only), escalated incidents and their status, hazard, wildlife and restricted-area events, no-fly status, daily and seasonal reports | See groups by company, raw person alerts, drone video or photos (evidence only through a formal export request) |
| **Authority approver** (optional) | A designated officer | Site | Authority viewer, plus: approve or refuse evidence export requests, and record permit numbers against the site | Operational actions |

### People and machines without a login

| Identity | Who / what | How it authenticates | What it can do |
|---|---|---|---|
| **Trekker / group leader** | Trekkers | Scans the group QR in the Tracker App (session ends at check-out) | Share GPS for their group; stop sharing |
| **Ground team / responder** | Our rescue team, outside agencies | No login in Phase 1: radio script, on-site briefing, SMS | Receive information |
| **Booking partner** | A company's booking system | Partner API key | Booking API for its own account only |
| **Field station / camp kit** | Our computers at the base and camps | Node certificate (mTLS) | Sync for its own site |
| **Checkpoint device** | Shared guide phones and tablets | Device token, **plus each guide's personal PIN** per session | Whatever the logged-in guide's role allows |
| **Replica device** | Staff phone or tablet backup | Device token, plus a staff login | Read-only snapshot |
| **Relay app** (third-party, Phase 1a) | Pilot's phone or a laptop | No login: the per-patrol stream key in its stream address (expires at patrol end) | Send the live video of one patrol. Start scan is done on the pilot web page with the pilot's own login. Pilot Companion (with device token) is Phase 2. |
| **Wearable gateway** | Tracker hub | Gateway credentials | Send device readings |

---

## 11.3 What each role can do

✅ = allowed · ⚠️ = allowed with a fresh second-factor check (step-up) · 👁 = read only · — = not allowed. Company and authority views show only their own slice (R4).

| Action | Platform admin | Site lead | Operator | Pilot | Guide (ours) | Company guide | Company manager | Company viewer | Authority viewer | Compliance | Support | Finance |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| See live dashboard (map, zones, groups, alerts) | — | ✅ | ✅ | ✅ own area | — | — | — | — | — | — | — | — |
| See drone video and AI overlay | — | ✅ | ✅ | ✅ own patrol | — | — | — | — | — | — | — | — |
| See evidence photos and clips | — | ✅ | ✅ | ✅ own patrol | — | — | — | — | — | 👁 for exports and deletions | — | — |
| Acknowledge, dismiss, re-inspect alerts | — | ✅ | ✅ | — | — | — | — | — | — | — | — | — |
| **Escalate an alert (create an incident)** | — | ✅ | ✅ | — | — | — | — | — | — | — | — | — |
| Run incidents: radio script, briefing, SMS, agency handover | — | ✅ | ✅ | — | — | — | — | — | — | — | — | — |
| Set the no-fly flag | — | ✅ | ✅ | ✅ | — | — | — | — | — | — | — | — |
| Start and end patrols, upload footage | — | ✅ | — | ✅ | — | — | — | — | — | — | — | — |
| Check-in, scans, roll calls, turn back, check-out | — | ✅ | ✅ | — | ✅ all groups | ✅ own groups | — | — | — | — | — | — |
| On-site and provisional registration | — | ✅ | ✅ | — | ✅ | ✅ own company | — | — | — | — | — | — |
| Approve check-in override (more people than booked) | — | ✅ | — | — | — | — | — | — | — | — | — | — |
| Approve turn back without escort | — | ✅ | ✅ | — | — | — | — | — | — | — | — | — |
| Shift a stage (weather hold, early stop) | — | ✅ | ✅ | — | — | — | — | — | — | — | — | — |
| Resolve unaccounted trekkers, close a trek | — | ✅ | ✅ close only | — | — | — | — | — | — | — | — | — |
| Edit map, zones, routes and rules (draft) | — | ✅ | ✅ draft only | — | — | — | — | — | — | — | — | — |
| **Publish map and rule changes** | — | ⚠️ | — | — | — | — | — | — | — | — | — | — |
| Set open/closed trail, duty roster, agency contacts | — | ⚠️ | — | — | — | — | — | — | — | — | — | — |
| Take over a shift | — | ✅ | ✅ | — | — | — | — | — | — | — | — | — |
| Company view (own bookings, groups, notices) | — | 👁 all | 👁 all | — | — | — | 👁 own | 👁 own | — | — | — | — |
| Authority view (counts, incidents, hazards) | — | 👁 | 👁 | — | — | — | — | — | 👁 | — | — | — |
| Manage own company's users | ⚠️ | — | — | — | — | — | ⚠️ | — | — | — | — | — |
| Reports | ✅ | ✅ | ✅ | — | — | — | 👁 own | 👁 own | 👁 site | — | — | 👁 billing |
| Billing and reconciliation | ✅ | 👁 site | — | — | — | — | 👁 own | — | — | — | — | ✅ |
| Request an evidence export | — | ⚠️ | — | — | — | — | — | — | ✅ request | ⚠️ | — | — |
| Approve an evidence export | — | ⚠️ | — | — | — | — | — | — | — (approver role ✅) | — | — | — |
| Execute exports and deletion requests | — | — | — | — | — | — | — | — | — | ⚠️ | — | — |
| Read the audit log | ✅ | 👁 site | — | — | — | — | — | — | — | ✅ | — | — |
| Fleet health, logs, deploy releases | ✅ | 👁 site health | 👁 site health | — | — | — | — | — | — | — | ✅ | — |
| Create sites, manage staff, enrol devices, issue API keys | ⚠️ | ⚠️ own site devices | — | — | — | — | — | — | — | — | — | — |
| Publish AI models and releases | ⚠️ | — | — | — | — | — | — | — | — | — | — | — |
| Lock a user locally (offline) | — | ✅ | — | — | — | — | — | — | — | — | — | — |
| Grant break-glass access | ⚠️ | ⚠️ own site | — | — | — | — | — | — | — | — | — | — |

---

## 11.4 Rules that make the roles work

| Topic | Rule |
|---|---|
| **Scope** | Each role assignment has a scope: `platform`, `site`, `control_point` or `company@site`. Data queries are filtered by scope in the data layer (extends ADR-014 and ADR-018), not only in the screens. |
| **Combining roles** | A person can hold several roles; permissions add up. Typical camp: one person is `pilot` + `operator` for that camp's control point. |
| **Time limits** | Assignments can have start and end dates (seasonal staff, contract guides). Break-glass grants last at most 4 hours. |
| **Step-up** | ⚠️ actions require the TOTP code again if the last check was more than 10 minutes ago. **Escalation, incident actions and alert handling never require step-up.** |
| **Shared phones** | Checkpoint phones are enrolled devices. Each guide unlocks a session with their personal 6-digit PIN, verified offline. The session locks after 10 minutes idle and at the end of a shift. The audit log records the guide, not just the device. |
| **Dashboard sessions** | Personal accounts only. A session on a field station lasts one shift (max 12 hours), with re-entry of the password after a locked screen. |
| **Active operator** | At each control point, one operator is the active one (shift handover, D33); the duty roster sets the backup for attention paging (D32). Other operators can still act; the active operator gets the attention escalation. |
| **Offline** | Field stations and camp kits cache password and PIN verifiers and the role assignments for their site. Changes apply on the next sync. A site lead can lock any account locally right away (synced up later). |
| **Leaving** | Disabling a user removes all their assignments everywhere on the next sync, and revokes their sessions. Company managers can remove their own users. |
| **Company guides** | Can only see and act on their own company's registrations at check-in and on the trail. A company guide's scan of another company's wristband is rejected ("Not your group. Ask the site guide."). |
| **Authority view** | Shows only escalated incidents (after the human decision), hazards, wildlife and restricted-area events, and zone counts. Never unconfirmed person alerts. This avoids alarm over AI false positives. |
| **Evidence export** | Requested by the site lead, an authority viewer or the compliance officer. Approved by the site lead or an authority approver. Executed by the compliance officer. Every step is audited with chain of custody (hash). |
| **Break-glass** | Support needing to see more (e.g. debugging a misbehaving rule) asks for a time-limited grant. The site lead or platform admin approves it; it is visible on the site dashboard while active and logged in full. |
| **Audit** | Every permission check that allows a sensitive action, every role change and every break-glass session goes into the hash-chained audit log (TRD T-SEC-6). |

---

## 11.5 Phasing

| Phase | Roles available |
|---|---|
| **1a** | **R1:** platform admin, site lead, operator, pilot, guide (ours), compliance officer, support engineer; trekker sessions; machine identities. **R2:** company manager, company viewer, company guide, authority viewer, finance. |
| **1b (R4)** | Authority approver; break-glass self-service in the UI (before that, break-glass is granted by the platform admin directly) |
| **2** | Ground team / responder app with a login (assigned incidents only); live map in the authority view; company self-service API key rotation; custom roles |

---

## 11.6 Data model

| Table | Columns |
|---|---|
| `user` | id, kind (`staff`/`company`/`authority`), display_name (staff and contacts only; never trekkers), auth fields (password hash, TOTP secret, PIN hash), disabled_at |
| `role_assignment` | user_id, role, scope_type (`platform`/`site`/`control_point`/`company_site`), scope_id, operator_account_id (for company roles), valid_from, valid_until, granted_by, granted_at |
| `authority_account` | site_id, name (e.g. "Karnataka Forest Department, Chikkamagaluru division") |
| `break_glass_grant` | user_id, scope, reason, approved_by, starts_at, ends_at |
| `permission` (static, in code) | The permission names below; roles map to permission sets in code, so changes go through review |

**Permission names** (replace the earlier `ops`, `ops.supervisor`, `checkin`, `pilot`, `replica`, `admin`, `company` in the API documents):

`dashboard.view` · `video.view` · `evidence.view` · `alert.handle` · `alert.escalate` · `incident.manage` · `noflight.set` · `patrol.fly` · `checkin.all` · `checkin.own_company` · `checkin.override.approve` · `turnback.approve` · `stage.shift` · `trek.close` · `trekker.resolve` · `config.edit` · `config.publish` · `site.settings` · `shift.take` · `company.view` · `company.users` · `authority.view` · `report.view` · `billing.view` · `billing.manage` · `evidence.export.request` · `evidence.export.approve` · `evidence.export.execute` · `erasure.execute` · `audit.view` · `fleet.view` · `release.deploy` · `platform.admin` · `model.publish` · `user.lock_local` · `breakglass.grant`

Machine identities keep their own scopes: `tracker`, `partner`, `device_gateway`, `node`, `replica`.

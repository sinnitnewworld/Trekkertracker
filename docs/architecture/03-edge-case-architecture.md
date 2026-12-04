# 3. Edge-case & resilience architecture

This is a safety system. Its worst failure isn't a crash. It's **showing "all clear" when nobody actually knows**. This document sets out how the system behaves when something goes wrong, so that every failure is either handled or visibly shown to the operator.

---

## 3.1 Fail-safe rules

| # | Rule | Example |
|---|---|---|
| R1 | **Unknown is never shown as safe.** Status values are `clear` / `warning` / `alert` / **`unknown`**, and `unknown` always looks different from `clear`. | A zone not checked within its interval turns amber ("Check overdue"), never green. |
| R2 | **Losing an input lowers confidence instead of hiding the data.** | Telemetry drops: detections still count but aren't placed on the map, and `geo_quality = none` is shown. |
| R3 | **Failures are visible.** Every component failure shows on the dashboard health strip within 10 s. | "Vision: stream 2 stalled 40 s". |
| R4 | **No silent drops of durable data.** Durable writes either succeed or are retried. Lossy paths (overlay) are labelled lossy. | |
| R5 | **Automation can't make things more dangerous.** Automation may raise attention (alerts, re-inspection priority) but never lowers it (auto-dismiss) or acts outward (dispatch). | Alerts are never auto-closed. Dedup only merges. |
| R6 | **Everything has a manual fallback.** Every automated step has a manual equivalent the operator can use when it fails. | No drone video → manual zone check with notes. No SMS → radio script. |
| R7 | **Recover on your own, then tell someone.** Services restart themselves, and the restart is logged and shown. | |

---

## 3.2 Degradation levels

The field station is always at exactly one level. The level is shown at the top of the dashboard.

```mermaid
stateDiagram-v2
  direction LR
  L0: L0 Full\ncloud + video + telemetry + GPS + AI
  L1: L1 Offline\nno cloud, everything local works
  L2: L2 Reduced perception\nvideo but no telemetry, or AI degraded
  L3: L3 No aerial\nno drone or video, GPS + scans only
  L4: L4 Manual\nfield station down, paper and radio
  L0 --> L1: uplink lost
  L1 --> L0: uplink back
  L0 --> L2: telemetry lost / GPU lost
  L1 --> L2
  L2 --> L3: no video source
  L3 --> L2: video back
  L2 --> L1: telemetry/AI back
  L3 --> L4: field station failure
  L4 --> L3: field station restored
```

| Function | L0 | L1 | L2 | L3 | L4 |
|---|---|---|---|---|---|
| Check-in / scans (Checkpoint App) | ✅ | ✅ | ✅ | ✅ | ✅ offline on phones; syncs later |
| Expected presence, overdue (A6) | ✅ | ✅ | ✅ | ✅ | ❌ paper log |
| GPS rules (A2/A3/A5/A7 via GPS) | ✅ | ✅ LAN/MQTT only; phone GPS arrives late | ✅ | ✅ | ❌ |
| Visual count (A1, A11) | ✅ | ✅ | ✅ (zone tagged by hand) | ❌ | ❌ |
| Visual map placement (A2/A7/A10) | ✅ | ✅ | ❌ | ❌ | ❌ |
| Alerts + incidents | ✅ | ✅ | ✅ | ✅ | ❌ radio procedure |
| Radio script / on-site briefing | ✅ | ✅ | ✅ | ✅ | printed template |
| SMS | ✅ | queued | per uplink | per uplink | ❌ |
| Booking intake | ✅ (cloud) | ✅ cloud accepts; field gets it later | ✅ | ✅ | ✅ cloud |
| Remote view | ✅ | stale, with "as of" banner | ✅ | ✅ | stale |

**L4 backups** (D37, TRD T-EDGE-10). There are three layers: (1) a **read-only replica** of the dashboard on a staff phone or tablet, showing the last state it received ("as of HH:MM"); (2) a **spare field station** restored from the cloud (E-HW-3); (3) a **printed paper pack** generated at pre-trek readiness: route map with zones, expected groups with QR codes, radio log sheet and incident forms. After recovery, the operator records what happened on paper as backdated incidents, which are marked `entered_after_outage`.

---

## 3.3 Edge-case catalogue

Each entry gives the scenario, how it is detected, what the system does, and how it is tested. IDs are stable so tests and runbooks can reference them.

### 3.3.1 Connectivity

| ID | Scenario | Detection | Behaviour | Test |
|---|---|---|---|---|
| E-NET-1 | No uplink for the whole trek | Sync agent has had no successful round trip for over 60 s | L1. All local functions continue. Outbox grows and the "N queued / oldest" counter is shown. SMS queued. | e2e offline suite |
| E-NET-2 | Uplink flaps every few seconds | Many short sessions | Batches stay small (≤ 1 MB) and are idempotent, so a cut mid-batch is harmless. Exponential backoff with jitter. | Network chaos test |
| E-NET-3 | Uplink back after days offline | Large outbox | Event data syncs first, then evidence (lowest priority). Uploads are rate-limited so they don't starve SMS sending. | Backlog test (24 h+) |
| E-NET-4 | Field LAN router fails | Devices disconnect; health check on gateway | PWAs keep working offline. The pilot can't stream, so the site drops to L3. Dashboard shows "LAN down". The operator can use the laptop's built-in hotspot as a fallback (runbook). | Manual drill |
| E-NET-5 | A booking arrives after the field station went offline | Pre-trek readiness shows registrations missing, or a guide can't find the booking | **Provisional registration** (D38, TRD T-EDGE-11): head count only, tracked normally, matched to the cloud booking on next sync. Unmatched ones go to reconciliation and aren't billed until matched. | Match, no-match and duplicate tests |

### 3.3.2 Power and hardware

| ID | Scenario | Detection | Behaviour | Test |
|---|---|---|---|---|
| E-PWR-1 | Power cut on the field station | UPS signal if available; otherwise boot after a crash | Postgres WAL + fsync means committed data survives. On boot, the stack auto-starts, the rules worker replays from its cursor, and the vision worker reconnects to the live edge. The gap is shown in the timeline as "station offline 10:41–10:47". | Power-pull test |
| E-PWR-2 | UPS battery low | UPS signal / OS battery level | Warning at 30 %. At 10 %, clean shutdown with a final sync attempt. | Simulated |
| E-HW-1 | GPU missing or driver fault | ONNX Runtime falls back to CPU | Switches to the CPU provider automatically, lowers sampled fps, shows "AI degraded (CPU)" and moves to L2. | Inject provider failure |
| E-HW-2 | Disk nearly full | Disk usage over 80 % / over 95 % | At 80 %, prune raw video early (it's the only data that doesn't need sync acknowledgement). At 95 %, stop recording raw segments but keep events and evidence, and raise an alert. Event tables are never pruned unless already synced. | Fill-disk test |
| E-HW-3 | Field station laptop dies completely | — | L4 manual procedure. A spare laptop can be enrolled as the site's field station and restored from the cloud: config, registrations, and data up to the last sync. Data after the last sync, on the dead disk, is recovered later if the disk survives. | DR drill (doc 7) |
| E-HW-4 | Overheating (sun, enclosed space) | CPU/GPU temperature | Warn, then reduce sampled fps. Runbook: shade and ventilation. | Monitored |

### 3.3.3 Drone and video

| ID | Scenario | Detection | Behaviour | Test |
|---|---|---|---|---|
| E-VID-1 | Live stream stalls or drops | No frames for over 5 s | Vision worker waits for reconnect. Patrol shows "video lost". **Zone checks made before the drop stand. Zones not reached go stale on their normal timer** (R1). | Kill stream mid-patrol |
| E-VID-2 | Stream is high latency (DJI Fly RTMP, seconds of delay) | Frame timestamp vs wall clock | Delay measured and shown on the video panel. Overlay is matched to the frame, not the wall clock, so boxes still line up. Alert timestamps use frame time. | Recorded high-latency stream |
| E-VID-3 | Drone can't stream at all (unsupported model, TQ4) | No RTMP connection during patrol | The pilot records on the drone, uploads after landing (periodic analysis, D8), and the zone check is timestamped with **capture time**, not upload time. | Upload path test |
| E-VID-4 | Pilot streams the wrong camera or points at the sky | Detector finds nothing; telemetry gimbal pitch near 0° or above | "Camera not facing ground" warning. `coverage_fraction` = 0 for that check, so the zone is **not** marked checked. | Synthetic |
| E-VID-5 | Drone flies over a zone without the pilot pressing "start scan" | Telemetry footprint overlaps the zone (Tier 2+) | Automatic zone check from telemetry. On Tier 1 nothing is recorded, and the zone stays stale (R1). | Telemetry replay |
| E-VID-6 | Battery low mid-patrol | Telemetry battery level, or flight-time estimate (T-PAT-4) | Planner removes far zones and shows "return now". Zones not reached stay stale. | Simulated |
| E-VID-7 | Two drones over the same zone | Overlapping patrol footprints | Each source tracks people separately, so one person seen by two drones could be counted twice. The zone count uses the **most recent single-source check**, never a sum across sources. | Multi-source replay |
| E-VID-8 | Drone permission or pilot certificate expired | Pre-patrol check (TRD T-DRN-7) | Patrol start is blocked, naming the expired item. No override in software; the regulatory process takes over. | Unit |

### 3.3.4 Telemetry and georeferencing

| ID | Scenario | Detection | Behaviour |
|---|---|---|---|
| E-GEO-1 | No telemetry (Tier 1) | `telemetry = none` | Counts only, assigned to the operator-tagged zone. No map-placed alerts (A2/A7/A10 visual off). The UI says why. |
| E-GEO-2 | Position but no heading or gimbal pitch | Missing fields | Nadir assumption, `coarse` quality, wide error radius. Off-route and restricted alerts only fire beyond the error radius (TRD T-GEO-3). |
| E-GEO-3 | SRT and video out of sync | Time offset check (first frame vs first SRT entry) | Auto-align using a known start offset. If it can't align, downgrade to `coarse`. |
| E-GEO-4 | DEM missing or wrong (steep valleys) | No offline pack / sanity check fails (ray never hits terrain) | Fall back to flat ground at take-off altitude with a wider error radius. Pre-trek readiness fails if the DEM is missing. |
| E-GEO-5 | GPS on drone weak (canyon, tree cover) | Telemetry satellite count / position jumps | Telemetry smoothed. Large jumps are rejected and quality lowered. |

### 3.3.5 AI and perception

| ID | Scenario | Detection | Behaviour |
|---|---|---|---|
| E-AI-1 | False positives (rocks, bushes look like people) | Operator dismissals tagged `false_positive` | Dismissal requires a reason. Dismissals feed the evaluation set (T-AI-6). Thresholds are tuned per site. Alerts are never auto-suppressed by a learned rule (R5). |
| E-AI-2 | False negatives (people under trees) | Expected presence vs visual count mismatch | When GPS or scans say a group should be in a zone and the drone sees fewer, a **"count mismatch" warning** is raised instead of marking the zone clear (A5 visual path). Thermal helps where available. |
| E-AI-3 | Crowds (pilgrimage routes) cause tracker ID switches | Track churn rate | Counts use the *peak simultaneous count* in a stable window, not the number of unique IDs, when churn is high. A11 crowding still fires. |
| E-AI-4 | Night with an RGB-only drone | Low frame brightness, no thermal source | Visual detections marked low-confidence. Zones show "visual unreliable (night)". A12 needs thermal; without it, GPS and scans are the main signals. |
| E-AI-5 | Model file missing or corrupt | sha256 mismatch on load | Field station refuses to start that model. Pre-trek readiness fails and shows the reinstall command (`trekker-station model install <id>`). A new model is switched on only after its download matches its checksum, so a failed download leaves the working one in use. |
| E-AI-6 | Inference can't keep up | Frame queue depth | Drop frames (TRD T-VID-3) and lower fps. Shown as "AI running at N fps". |
| E-AI-7 | Animal detected that's actually a person (or the reverse) | Class confusion | Both classes alert. Wildlife alerts are not treated as lower priority by default. |

### 3.3.6 Identity, check-in and devices

| ID | Scenario | Behaviour |
|---|---|---|
| E-ID-1 | More people turn up than booked | Check-in refuses beyond `participant_count` without a supervisor override. The override is recorded and flagged for billing reconciliation. |
| E-ID-2 | Fewer people turn up | Unused places stay unissued. Billing counts only checked-in trekkers (T-REG-6). Expected group size is updated from actual check-ins, not the booking. |
| E-ID-3 | Wristband lost or damaged on trail | Guide marks the trekker by short code (manual entry, recorded as `credential_kind = manual`). A new credential can be issued; the old one is revoked. |
| E-ID-4 | Checkpoint phone offline for hours | Scans stored in IndexedDB with their real capture time. Overdue rules use capture time once synced. **Until then, A6 may fire for a group that was actually scanned.** The alert shows "checkpoint device not synced since HH:MM" so the operator can judge. |
| E-ID-5 | Checkpoint phone lost or broken with unsynced scans | Scans lost. Those trekkers appear overdue, which is the fail-safe direction (R1). The device is revoked remotely. |
| E-ID-6 | Group splits on purpose (faster and slower walkers) | Guide can split a group in the app: a new `trek_group` linked to the parent, with expected presence calculated separately. Without a split, A5 separation fires, which is correct. |
| E-ID-7 | Trekker leaves the trail legitimately (toilet, viewpoint) | Known spots are `allowed` areas (D30): no off-route alert inside them, but a stationary alert once someone stays longer than the area's time limit. Elsewhere A2 fires and the operator dismisses with reason "legitimate". |
| E-ID-8 | Trekker exits by another route or vehicle and never checks out | End-of-day reconciliation lists "checked in, not checked out" as **open items that block closing the trek**. The operator must resolve each one (confirmed by group leader / guide / other). |
| E-ID-9 | Wristband reused on another day | Credential revoked at check-out, so the scan is rejected with "expired credential". |
| E-DEV-1 | Wearable battery dies | Last-seen time and last battery level shown. "Device silent" is a **warning, not an alert** (it's common), but it removes that trekker's GPS confidence, so overdue rules rely on scans and drone. |
| E-DEV-2 | Wearable reports from another site or an unbound device | Rejected (site scope), or held 24 h then discarded (TRD T-DEV-2). |
| E-DEV-3 | Tracker App killed by phone OS / battery saver | Gaps in fixes. The app warns the leader at setup to keep it in the foreground. Same handling as E-DEV-1. |

### 3.3.7 Booking API and partners

| ID | Scenario | Behaviour |
|---|---|---|
| E-BK-1 | Partner sends personal data | `422` naming the field. Nothing stored. A counter per partner is shown to our team for follow-up. |
| E-BK-2 | Partner retries the same request | Same response from the `Idempotency-Key` store (kept 7 days). |
| E-BK-3 | Cancellation arrives after check-in | Check-in stands. A reconciliation item goes to the operator ("Booking X cancelled after check-in"). Billing follows checked-in reality. |
| E-BK-4 | Booking for a route or date with no trek | `422 unknown_trek`, or auto-create the trek if the site allows it (a site config flag). |
| E-BK-5 | Partner API key leaked | Revoke the key and issue a new one. Requests from the old key are logged with the source IP. |
| E-BK-6 | Partner floods the API | Rate limit per key (`429`). The WAF protects the rest. |

### 3.3.8 Sync and data

| ID | Scenario | Behaviour |
|---|---|---|
| E-SYN-1 | The same config edited on field and cloud while offline | Newest version wins. The other is kept and flagged. Running treks are unaffected (pinned). |
| E-SYN-2 | Incident updated on field and viewed in the cloud | Cloud is read-only for incidents in Phase 1, so there's no conflict. |
| E-SYN-3 | Field station clock wrong by hours | Clock offset vs GPS and cloud is detected. The dashboard blocks trek start if the offset is over 60 s until it's corrected. HLC keeps ordering correct anyway. |
| E-SYN-4 | Cloud rejects some records (schema) | Rejected rows are parked with their reason and shown to our team. Other rows continue (no head-of-line blocking). |
| E-SYN-5 | Field station on an old schema version (N-2) | Sync refused with "update required". The site keeps working offline. |
| E-SYN-6 | Same position fix arrives via field and cloud | Deduplicated by `id` (UUIDv7 created on the device). |

### 3.3.9 Alerts, incidents and people

| ID | Scenario | Behaviour |
|---|---|---|
| E-ALT-1 | Alert storm (many alerts at once) | Dedup + grouping by zone. Alerts are ordered by severity, then age. A storm banner shows the count. Nothing is auto-dismissed (R5). |
| E-ALT-2 | Operator away from the screen | Unacknowledged high-severity alerts: sound, then louder sound and full-screen banner, then a **page to the on-duty backup staff member's phone** (D32, TRD T-EDGE-5). The page goes through the staff-only `attention` module and can never reach rescue contacts or create an incident (P2). |
| E-ALT-3 | Operator escalates by mistake | Incident can be moved to `false_alarm` with a note. If an SMS is still queued, it can be cancelled; already-sent messages can't be. Audit keeps everything. |
| E-ALT-4 | Two operators act on the same alert | Optimistic concurrency (version column). The second gets "already escalated by X" and is shown the current state. |
| E-ALT-5 | Incident is never closed | Open incidents block closing the trek. A daily report lists them. |
| E-ALT-6 | SMS fails permanently (bad number, provider down) | `failed` after N retries. Shown on the incident. The radio script stays the primary channel (D16). |
| E-ALT-7 | Shift change | Handover view: open alerts, open incidents, stale zones, unsynced devices. The incoming operator must acknowledge it. |

### 3.3.10 Time, place and multi-site

| ID | Scenario | Behaviour |
|---|---|---|
| E-TIM-1 | Trek runs past midnight | Day partitions are by UTC timestamp. The trek is keyed by `trek_id`, not date, so queries span partitions. |
| E-TIM-2 | Site in a different timezone from the cloud | Everything stored in UTC. Displayed in `site.timezone`. |
| E-MS-1 | Staff member works at two sites | `user.site_ids[]`. The dashboard has a site switcher. Field station data is scoped to its own site. |
| E-MS-2 | Field station moved to a different site | Re-enrolment required. The old site's data is synced and wiped first. |

### 3.3.11 Regulatory and privacy

| ID | Scenario | Behaviour |
|---|---|---|
| E-REG-1 | Authority asks for footage | Export of evidence with chain of custody (sha256, audit trail). Raw video only if still within its retention period. |
| E-REG-2 | Person asks to have imagery of them deleted | Evidence isn't searchable by person. Our team locates it by time and place, and deletes or redacts it with an audit entry. If an incident hold applies, the hold is explained. |
| E-REG-3 | Drone ops temporarily prohibited (weather, VIP movement, NOTAM) | Operator sets a site-wide "no flying" flag. All zones show "aerial unavailable" (L3), not amber "Check overdue", so the reason is clear. |

---

## 3.4 Safety-critical state machines

### 3.4.1 Zone status

```mermaid
stateDiagram-v2
  [*] --> Unknown
  Unknown --> Clear: zone check, coverage ≥ threshold,\ncount consistent with expected
  Unknown --> Warning: check with mismatch / low confidence
  Clear --> Stale: interval elapsed
  Warning --> Stale: interval elapsed
  Stale --> Clear: new good check
  Stale --> Warning: new weak check
  Clear --> Alert: open alert in zone
  Warning --> Alert
  Stale --> Alert
  Alert --> Clear: all zone alerts closed AND fresh good check
  Clear --> AerialUnavailable: no-fly flag / L3
  Stale --> AerialUnavailable
  AerialUnavailable --> Unknown: flag cleared
```

Note that **Alert → Clear requires a fresh check**. Closing the alert alone doesn't make a zone clear (R1).

### 3.4.2 Trekker state

```mermaid
stateDiagram-v2
  [*] --> Registered
  Registered --> CheckedIn: check-in at an entry
  CheckedIn --> OnTrail: first checkpoint / GPS on route
  OnTrail --> AtCamp: camp roll call (multi-day)
  AtCamp --> OnTrail: camp departure roll call
  OnTrail --> Returning: turn back (D51)
  Returning --> CheckedOut: check-out at an exit
  OnTrail --> Overdue: arrival window missed (A6)
  Overdue --> OnTrail: scan / GPS / drone match
  OnTrail --> CheckedOut: check-out at an exit
  Overdue --> CheckedOut: check-out at an exit
  Overdue --> Evacuated: incident resolved as evacuated
  Evacuated --> [*]
  OnTrail --> Unresolved: day closing, no check-out
  Overdue --> Unresolved: day closing, no check-out
  Unresolved --> ClosedManual: operator resolves with reason
  CheckedOut --> [*]
  ClosedManual --> [*]
```

### 3.4.3 Incident (TRD §9.3, with guards)

```mermaid
stateDiagram-v2
  [*] --> Open: operator escalates (user action only)
  Open --> TeamNotified: radio script read out / briefing shown / SMS sent
  TeamNotified --> EnRoute
  EnRoute --> OnScene
  OnScene --> Resolved
  Open --> FalseAlarm
  TeamNotified --> FalseAlarm
  EnRoute --> FalseAlarm
  OnScene --> FalseAlarm
  Resolved --> [*]
  FalseAlarm --> [*]
```
Moving backwards (e.g. OnScene → EnRoute) is allowed only with a note (TRD §9.3).

---

## 3.5 Resilience patterns used

| Pattern | Where |
|---|---|
| Transactional outbox | All durable events (sync, NOTIFY bus) |
| Idempotent consumers keyed by UUIDv7 | Sync, device ingest, booking API (Idempotency-Key) |
| Replay from cursor | Rules worker, projections, sync |
| Leader lock (Postgres advisory lock) | Rules worker, sync agent, notifier: one active instance per site |
| Bulkheads | One vision process per stream, so a bad stream can't take down the others. Evidence upload is separate from event sync. |
| Backpressure by dropping (lossy path only) | Live frames, overlay |
| Retry with exponential backoff and jitter | Sync, SMS, uploads |
| Health checks + supervisor restart | Every container; systemd watchdog for Docker |
| Graceful degradation levels | §3.2 |
| Manual fallback | §3.2 L4, radio script |

---

## 3.6 Edge-case product decisions

The product behaviours behind several responses above (X1–X10 and TQ2) were decided on 2 Dec 2026 as PRD D28–D38 and specified in TRD §10.4. See [08-decisions.md](08-decisions.md#edge-case-product-decisions).

## 3.7 Verification

- Every `E-*` ID above has at least one automated test or a named drill in the pilot runbook. The test file names include the ID, e.g. `test_E_VID_1_stream_drop_keeps_stale.py`.
- **Pre-pilot drills:** power pull, uplink off for 24 h, LAN router off, GPU disabled, disk filled, checkpoint phone offline for 4 h, field station replaced from cloud backup.

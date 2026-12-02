# 10. Trek types, multi-day treks and turning back

Decisions: PRD D51–D56. Requirements: TRD §10.6 (T-TB-*, T-MD-*). Scenarios: S11, S13, S20–S22, S29, S33 in [SCENARIOS.md](../SCENARIOS.md).

---

## 10.1 Trek types in scope (D53)

| Type | Example | What's different | How the design handles it |
|---|---|---|---|
| **Day trek** | Kumara Parvatha (day), Kalsubai | One day, one control point | Current design |
| **Night trek** | Sahyadri night climbs for sunrise | Darkness. RGB drones see little. | Aerial checks automatically marked unreliable at night without a thermal camera (T-MD-9). GPS and scans lead. Thermal recommended for sites with night sections. |
| **Overnight** | One night at a camp or fort | One planned stop | A trek with two stages and one camp |
| **Multi-day, camp to camp** | Har Ki Dun, Goechala, Roopkund | Several stages, camps, long distance | Itinerary of stages (§10.3), camp kits (§10.4), camp roll calls |
| **Base camp with a summit day** | Kedarkantha, Stok region | Groups sleep at the same camp twice and make a pre-dawn summit push | A stage that starts and ends at the same camp, with a turnaround point, at night |
| **Hut-to-hut / homestay** | Some Himachal and North-east routes | Camps are buildings or villages | Camp points inside populated areas (D42) |
| **Out-and-back / loop / traverse** | Most treks | Direction and exits | Entry, exit and turnaround points (D47) |
| ~~Mass pilgrimage (crowd mode)~~ | Sabarimala, Kedarnath | Thousands an hour | **Not now** (D53) |

---

## 10.2 Turning back (D51, D52)

A guide takes some people out of a group and sends them back. Example: 2 of 10 trekkers in G-12 want to return.

```mermaid
sequenceDiagram
  autonumber
  participant G as Guide (Checkpoint App)
  participant F as Control point
  participant O as Operator
  participant C as Company view
  G->>G: Turn back: scan 2 wristbands, pick reason, scan escort's wristband, pick exit
  alt no escort scanned
    G->>F: request approval
    F->>O: Approval needed: 2 people returning without escort
    O-->>G: approve or refuse (audited)
  end
  G->>F: turn_back {group G-12, trekkers, reason, escort, exit}
  F->>F: new group G-12-R (2 + escort), direction = return, exit = Base
  F->>F: expected presence: G-12 now 8 (+ staff), G-12-R walks back to the exit
  alt reason is unwell or injured
    F->>O: Alert (warning): "2 returning from Zone 4, unwell". Operator decides.
  else other reasons
    F->>O: Information on the dashboard
  end
  F-->>C: "2 people from BK-88231 returning to Base"
  Note over F: G-12-R must check out at the exit.<br/>If late, the normal overdue alert fires.
```

### Rules
| Rule | Detail |
|---|---|
| Who can do it | A guide on the Checkpoint App, or an operator on the dashboard (when a guide radios it in) |
| What's recorded | Trekker codes, the reason (fixed list: tired, unwell, injured, weather, personal, other), the escort, the target exit and the time. No free-text medical details. |
| Escort (D51) | A guide or staff member must go with them; their wristband is scanned into the returning group. With no escort, an operator must approve, and the approval is audited. |
| Expected route | The returning group's expected position runs **backwards** from where it turned, at the group's observed pace, to the chosen exit (or the nearest exit if none is chosen). |
| Alerts (D52) | "Unwell" or "injured" raises a **warning alert** for the operator. The operator can look again with the drone, escalate, or acknowledge. Other reasons show as information. |
| The rest of the group | Continues with a smaller expected size, so drone counts and separation checks stay correct. If the escort was the only guide, the app warns that the main group has no guide. |
| Check-out | The returning group checks out at the exit. Until then it's on the trail like any other group: overdue, off-route and stationary rules apply. |
| Billing | Unchanged. They checked in, so they count. |
| Company | Sees "2 people returning to Base" and later "checked out". No reason is shown to the company if it is unwell or injured, unless an incident is escalated (D46). |
| Multi-day | The same action works from a camp. The returning group's route back passes through earlier camps' zones, so those camp kits expect them. |
| Without the action | If a guide forgets, GPS shows people moving backwards and the visual count drops. The group-separation alert fires and suggests "Looks like people are returning. Record a turn back?" |

---

## 10.3 Multi-day treks: itinerary and camps (D54)

A multi-day trek is a sequence of **stages**. Each stage runs from one point to the next: entry → camp → camp → … → exit.

```mermaid
flowchart LR
  E["Entry<br/>Day 1 07:00"] -->|"Stage 1<br/>Zones 1–4"| C1["Camp 1<br/>arrive 14:00"]
  C1 -->|"Stage 2<br/>Zones 5–8"| C2["Camp 2<br/>arrive 13:00"]
  C2 -->|"Stage 3: summit and back<br/>Zones 9–11, turnaround"| C2b["Camp 2<br/>arrive 12:00"]
  C2b -->|"Stage 4<br/>Zones 8–1"| X["Exit<br/>Day 4 16:00"]
```

| Element | Design |
|---|---|
| **Camp** | A route point of kind `camp` with an area (polygon). The area acts like an allowed area with an overnight stay: no stationary alerts during the planned stay. |
| **Stage** | From point, to point, day number, planned departure and arrival windows. The expected-presence engine runs per stage. |
| **Roll call** | At camp arrival and before departure, the guide scans everyone (trekkers and staff). Anyone in the group not scanned within the arrival window is **overdue**, the same rule as a checkpoint (A6). |
| **Overnight** | Between the arrival and departure roll calls, the group is "at camp". Drone patrols around the camp continue in daylight; at night only where a thermal camera is available. |
| **Delays** | The operator (or the camp kit) can **shift a stage**: a weather hold adds a day, or a group stops at an earlier camp. The itinerary for that group changes; other groups keep theirs. Audited. |
| **Groups out of step** | Each group has its own itinerary copy, so a slow group a day behind is tracked correctly. |
| **Closing** | The trek closes only when every group has checked out at an exit (D31). That applies across all days. |

---

## 10.4 Control points: base station and camp kits (D55)

```mermaid
flowchart TB
  subgraph BASE["Base field station (existing)"]
    BFS["Full field station<br/>dashboard, AI, rules, sync to cloud"]
  end
  subgraph CAMP1["Camp 1 kit"]
    K1["Camp kit: edge box or laptop,<br/>drone + pilot, tablet, radio,<br/>LoRa radio, satellite messenger,<br/>solar + battery"]
  end
  subgraph CAMP2["Camp 2 kit"]
    K2["Camp kit"]
  end
  CLOUD["Cloud hub"]
  BFS <-. "mobile data when available" .-> CLOUD
  K1 <-- "LoRa data link (small messages)" --> BFS
  K2 <-- "LoRa via Camp 1 relay, where terrain allows" --> K1
  K1 -. "satellite: status + SOS" .-> CLOUD
  K2 -. "satellite: status + SOS" .-> CLOUD
  K1 <-- "full sync when back at base or in signal" --> BFS
```

| Topic | Design |
|---|---|
| **What a camp kit is** | The same field-station software in a `camp` role on lighter hardware (edge box or laptop, O3), with its own drone and pilot from our team (D15), a tablet for the dashboard, a handheld radio, a LoRa radio, a satellite messenger, and solar plus battery power. |
| **Who covers which zones** | Each zone is assigned to one control point (base or a camp). That control point patrols it, runs its rules and raises its alerts. |
| **Handover** | When a group leaves the base's zones for Camp 1's zones, Camp 1 takes over that group. The group's expected presence, open alerts and status move with it (they're already in Camp 1's copy, from pre-trek sync). |
| **Before the trek** | Every camp kit gets the full trek data before it leaves the base: registrations, groups, credentials, itinerary, config, maps and models. It can run for days with no link. |
| **Escalation at a camp** | A camp operator escalates exactly as at the base. The radio script goes to the camp's ground team or the nearest team. The human-approval rule (D10) is unchanged. |
| **The base view** | The base dashboard shows each camp's last report: groups at or between camps, open alerts and incidents, and "last heard 2 h ago". A camp not heard from within its expected interval shows as amber: "No update from Camp 2". |
| **Night** | Without a thermal camera, a camp kit's aerial checks after dark are marked unreliable automatically, and zones show "No drone check (night)" instead of turning amber. |

---

## 10.5 Links between camps and the base (D56)

D16 ruled out satellite communication. For **camps only**, D56 changes that.

| Link | Carries | Not carried |
|---|---|---|
| **Handheld radio (voice)** | Everything urgent, read from the radio script | — |
| **LoRa data link** (long-range, low-bandwidth radio; terrain permitting, relayed through intermediate camps) | Compact event messages: roll calls, scans, group status, turn-backs, alert and incident summaries, camp heartbeats | Video, images, observations, telemetry |
| **Satellite messenger** (one per camp) | Very short status every few hours ("Camp 2: G-12 8/8 + 2 staff, 0 alerts") and SOS summaries for escalated incidents | Everything else |
| **Full sync** | Everything, when the kit is back at the base or in mobile signal | — |

Rules:
- Messages over LoRa and satellite use a **compact binary or short-text format** with the same IDs as the full records, so the full sync later merges cleanly (no duplicates, ADR-005).
- **Priority on a constrained link:** escalated incidents → open alerts → overdue and turn-backs → roll calls → heartbeats.
- A satellite message is still sent **only after a human escalates** an incident (P2). The satellite status heartbeat carries only counts, never evidence.
- Satellite device and service plan: chosen with the wearable decision (O2), because some trackers do both.

---

## 10.6 New edge cases

| ID | Scenario | Behaviour |
|---|---|---|
| E-MD-1 | Camp kit not heard from for longer than its interval | Base shows "No update from Camp 2 since 14:10" in amber. The operator tries radio, then the satellite status. Groups at that camp keep their last known state; nothing is shown as "all clear". |
| E-MD-2 | Group doesn't arrive at camp | Overdue at camp roll call (A6). The camp operator sees it first; the base sees it on the next LoRa message. |
| E-MD-3 | Group stops at the wrong camp | The camp kit sees an unexpected group at roll call. The operator moves that group's itinerary (audited). The expected camp's overdue alert is resolved. |
| E-MD-4 | Weather hold: everyone stays an extra day | Operator shifts the stage for all groups at that camp. No overdue alerts for the held day. |
| E-MD-5 | Evacuation from a camp (helicopter or mule) | Incident resolved with outcome "evacuated". The trekker is closed as evacuated, not overdue. The site's no-fly flag is set while a helicopter operates nearby. |
| E-MD-6 | Camp kit power fails overnight | Same as E-PWR-1. Roll call data is kept on the guide's Checkpoint App and synced when the kit is back. |
| E-TB-1 | Turn back without an escort | App warns. An operator must approve over the radio or the dashboard. Audited. |
| E-TB-2 | Returning group doesn't reach the exit | Normal overdue rule on the return leg. |
| E-TB-3 | Returning person changes their mind and rejoins | The guide merges the groups again (D29). |
| E-TB-4 | The only guide escorts the returners | App warns that the main group has no guide. The operator decides. |

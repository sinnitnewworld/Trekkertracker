# Release R3: Multi-day treks and camps — build progress

| | |
|---|---|
| **Release** | R3 (PRD §13, TRD §18) |
| **Date** | 3 December 2026 |
| **Status** | **Built and tested in software.** Real LoRa radios and a real satellite messenger have not been tried (TQ7); see "Waiting for you". |

## What is new

| What | Who uses it | What it does |
|---|---|---|
| **Day-by-day plan** (stages) | Site lead | A multi-day trek is planned as stages from the entry, through camps, to an exit, each with a time window to leave and to arrive. The plan must chain correctly and can't be changed once anyone has reached a camp. Each group gets its own copy, so holding one group doesn't move the others. |
| **Roll call** (Checkpoint App → Roll call) | Guides at camps | Choose the camp, arriving or leaving, and the group; tick who is here ("All present" ticks everyone, guides and porters included) and send one batch. Works offline. Anyone not ticked is left out, so the control room sees who is missing. |
| **Overdue at camp** (alert A6) | Operator | Late at a camp, or part of a group missing from the roll call, after the arrival window. A group that hasn't left camp after its departure window is a warning, not an alarm. A planned night at camp is never "not moving". Recent GPS at or past the camp counts as arrived. |
| **Weather hold** (dashboard → Camps) | Operator, site lead | Moves a stage and every later one by some hours, for all or chosen groups, with a reason. Overdue alerts follow the new times. Audited. |
| **Camp kits** | Site lead, operator | A small station at a camp that keeps working with no link to the base. It is set up from the base before the trek (a one-time token and four settings), then takes over the zones near its camp: it runs the safety rules for the groups there, while the base stays quiet about them, so there are no false alarms for groups the base can't see. Hand-overs between base and camps are audited. |
| **Camps page** (dashboard → Camps) | Operator | One card per base and camp kit: when it was last heard and how (network, radio or satellite), "No update" in amber when it's quieter than its report interval, who is at the camp, walking and expected, and open alerts. Then each multi-day trek's plan per group with roll-call counts and state (Arrived, At camp, Walking, Not left yet, Late), and messages from camps. |
| **Radio (LoRa) messages** | Automatic | Camp kits send roll calls, alerts, incidents and a heartbeat as compact binary frames (a roll-call scan is 36 bytes), most urgent first, relayed through other camps up to 3 hops, never applied twice. |
| **Satellite texts** | Operator | Counts-only summaries such as `TT1 S camp-1a2b3c 031400Z G2 P14 C14 A0 I0`, and one per escalated incident. Sent through a provider gateway, or shown for the operator to send by hand. At the base they arrive by the gateway or are pasted on the Camps page. No names or personal data are ever in them. |
| **Merging after the trek** | Automatic | When camp kits are back on the network they sync with the base; everything merges by id. A days-old camp record never undoes a check-out at the exit. |

## Tests

* Server: **130 tests pass**, including the R3 exit test: a base and two camp kits as three separate databases, a 3-day trek run with the camps fully offline (guides log in with their PIN at a camp that has never been online), a missed roll call raised at Camp 2, then a merge. Afterwards every scan is at the base exactly once (24), everyone is checked out, Camp 2's alert is at the base, nothing was set aside, every node's audit chain verifies, and the trek closes.
* Browser: **41 checks pass** on a fresh demo database. New: a roll call with one person missing, the Camps page (No update, last heard by radio, 4 of 5 at the roll call, satellite message), a weather hold, a refused pasted text, and the Camps page on tablet and phone with no sideways scrolling.
* Phone layout fix found while testing: the dashboard's bottom bar hid every page after the fifth (Drones, Shift, Reports). It now scrolls sideways, and the top bar no longer clips.

| Camps (desktop) | Camps (phone) | Roll call |
|---|---|---|
| ![Camps](screens/dashboard-camps-desktop.png) | ![Camps phone](screens/dashboard-camps-phone.png) | ![Roll call](screens/checkpoint-rollcall-phone.png) |

## Demo

The demo now also has a 3-day "Valley circuit" trek that started yesterday: group G-1 (Hill Walkers, 4 trekkers and a guide) slept at Camp 1 and is walking to Camp 2. Camp 1 reported by radio 12 minutes ago; Camp 2 sent a satellite text 3 hours ago and shows "No update".

## Known limits

* **Radios and messenger not tried with real hardware.** The LoRa code was tested with a simulated radio and the serial driver expects a module that takes raw frames over a serial port; the satellite side was tested with the manual and HTTP adapters. Which radio and messenger to use is your choice (TQ7).
* **Audit chain from another node.** A camp's audit events can reach the base in pieces. Each piece is checked link by link and a forked chain is refused, but a single event missing from the middle of another node's chain can only be detected on that node, not at the base.
* A weather hold is entered at the base (or at the camp kit's own dashboard); a camp can't ask the base to shift stages by radio.

## Waiting for you

* Choose the LoRa modules and satellite messenger (and its gateway, if any), and test them at a site.
* Decide each camp kit's report interval and which zones each camp covers.
* Real multi-day itineraries for your treks.

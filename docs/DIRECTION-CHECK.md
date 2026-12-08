# Direction check: are we still building what we set out to build? (8 Dec 2026)

Written before building the next set of features (recordings, second look, review panel, controlled retraining),
at the owner's request. It compares everything built so far, and everything planned next, with the original idea
(the discovery conversation of 13 Aug 2026) and the [PRD](PRD.md).

## 1. The original motive, in one line

> **An aerial safety system that keeps watching a trekking corridor, compares what it sees with who is expected
> there, and warns people *before* someone becomes a rescue case.** A person supervises and makes the final call.

From the first conversation and PRD §1–3, the parts that make this idea *ours*:

1. **Proactive, not reactive.** Patrol known zones on a schedule; don't wait for a missing-person call.
2. **Expected vs seen.** Registrations, checkpoints and GPS say who should be where; the drone checks it.
   PRD §2.2: *"Detecting a person from a drone is a solved problem. What is missing is the operational workflow."*
3. **A human verifies.** PRD §7: *"Alerts go to the operator for human verification. Nothing is treated as certain."*
4. **Cheap consumer drones and a laptop**, working offline in forests.
5. **No personal data, no face recognition.** People are counted, never identified.
6. **A managed service, paid per trekker.** Trust from trekking companies and forest departments is what we sell.

## 2. What has been built (2–8 Dec 2026, 124 commits)

| Area | Built | Fits the motive? |
|---|---|---|
| Operations workflow (R0–R4 software) | Sites, routes, zones, checkpoints, bookings without personal data, check-in, wristbands, leader GPS, checkpoint phones, patrol planner, zone checks, alerts, human escalation, radio script, shift handover, paper pack, multi-day treks, camps, LoRa/satellite links, company and authority views, evidence export, retention | **Yes, this is the core.** It is the "operational workflow" the PRD says is missing elsewhere |
| Offline field station | Docker install on Mac, Windows, Linux; offline maps; cloud sync | Yes (motive 4) |
| Drone video and AI | Live video on the pilot page, person detection (D-FINE, tiled), fall check, tracking, placement on the map | Yes, as the *input* to the workflow |
| Trust work (D79) | Measured on real footage; nothing counted or alerted on one frame; the screen shows what is still being checked | **Better than planned.** Motive 3 and 6 made concrete |
| Trail catalogue, Kannada and Hindi | Organisers and trails to pick from; phone screens in local languages | Yes, makes the pilot practical in Karnataka |
| Marketing websites | A scroll-story site, three design directions, an immersive 3D site, a blog | **Not in the plan.** Useful for selling the service, but about a fifth of all commits went here |

## 3. Has the motive drifted, been made smaller, or improved?

### Where it improved
- **Trust is now designed in, not assumed.** The original idea said "AI analyses footage → operator gets alerts".
  We learned on real footage that a raw detector cries wolf and double-counts. D79 made the rule explicit:
  nothing on one frame, show what is uncertain, measure before claiming. That is a stronger product than first planned.
- **Runs on any laptop.** The PRD assumed a GPU might be needed; the station now runs on a plain processor.

### Where it drifted
1. **The conversation has narrowed to "is the AI accurate?"** The last week was almost all about detection.
   Accuracy matters, but it is not the moat: Eagle Eyes, TEXSAR and others already detect people from drones (PRD §2.2).
   Our moat is **expected vs seen, with a person checking**. A perfect detector without the trek workflow is just
   another detector; a good-enough detector inside our workflow is a safety service.
   **Correction:** every AI feature from now on must answer a workflow question ("are the 12 people expected in
   zone 3 there?"), not just draw better boxes. The second look below is designed that way.
2. **Marketing sites took real time** before the product had been used on a single real trek.
3. **Real-world proof is behind the software.** R0's exit test ("the AI counts people in our own test footage to
   the agreed accuracy") and the device checks V1–V7 are only partly done; no real trek has run through the system.
   Open items O1 (pilot trail and authority), O2 (wearable), O5 (price, retention period) are still open.

### Where it was weakened (and is being fixed)
- **Live recordings were kept forever**, against the privacy promise (motive 5): the recorder never deleted them.
  Fixed in this round: recordings follow the site's raw-video retention days.
- **The night rule is switched off** on the test Mac (`TT_NIGHT_RULE=false`, from testing). It must be switched
  back on before any real patrol: without a thermal camera, night patrols give false comfort.
- **R0 said "collect and label footage from our drones"**; we tuned on stock clips instead. The review panel below
  finally produces our own labelled footage.

## 4. Do the next features fit?

| Planned next | Fits? | Why, and the guard-rail |
|---|---|---|
| Recording clean-up and replay | Yes | Privacy promise (retention) and evidence for the control room |
| **Second look** at each finished scan | Yes, strongly | PRD goal 4 ("analyse live *and recorded* video") and T-TD-4 (a better analysis replaces the live count). Its answer is in the workflow's words: *"Zone 3: 11 of 12 expected seen. Recheck"* |
| **Review panel**: people confirm what the AI found | Yes, strongly | PRD §7 human verification, and R0's labelled footage. Guard-rail: **never on the pilot's screen** except falls; the pilot flies |
| **Controlled retraining** | Yes, with care | A model that changes itself silently would break trust. Guard-rail: a new model is used only after it beats the current one on footage it hasn't seen, and a person switches it. Snapshots are never used to identify anyone |

## 5. What should come right after this round

1. **Run the pilot (R1 exit test).** One real day trek on one trail, with the review panel collecting answers.
   Real footage will teach us more than any further feature.
2. Close O1, O2, O5.
3. Device checks V1–V7 on both drones, with the time from a person appearing to the alert sounding.
4. Only then new detection classes or more website work.

**Verdict:** the motive is intact. The core workflow that makes this a safety *service* is built, and the trust
work made it stronger. The risk is drifting into an AI-accuracy race and polishing before a real trek has been run.
This round's features pass the test because each one feeds the workflow and keeps a person in charge.

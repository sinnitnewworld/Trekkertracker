# Hazard detection check 2: falls and smoke (5 Dec 2026)

**What was checked:** whether one free, permissively licensed model can find **a person lying on the ground** (A4) and **smoke** (A9) well enough to raise alerts. No trained fall or smoke model with an approved licence was found: every permissively tagged smoke detector found is an Ultralytics YOLO derivative (AGPL, not allowed by D39).

**The model:** Grounding DINO tiny (Apache-2.0), ONNX export by onnx-community, revision `ff690b0a`. It finds whatever a short English phrase describes. Each phrase runs in its own pass: putting several phrases in one prompt gave wrong labels in this export (the first phrase took the others' scores).

**Test pictures (used for testing only, not kept in this repository):**
- **Falls:** 24 photos of a fallen person from `DeZan/fall-detection` (MIT), plus 3 of people not fallen. They are ground-level photos, **not drone views**.
- **Smoke:** 40 wildfire photos from `odiug77/wildfire` (Apache-2.0), with labels for fire and smoke. 9 are labelled as showing smoke.
- **False alarms:** 32 frames (one every 4 s) of the owner's sample drone clip, a crowded half-marathon. It has no smoke and nobody lying down.
- **Machine:** 4 processor cores, no graphics card.

## Results

| Check | Result |
|---|---|
| Fall photos found, at score 0.5 or above | **23 of 24** |
| People not fallen, flagged | 0 of 3 |
| Race frames flagged as "person lying", at 0.5 or above | **0 of 32** (the highest score was 0.41) |
| Smoke photos found, at 0.4 or above | 6 of 9 |
| Race frames flagged as "smoke", at 0.5 or above | **9 of 32**. It boxed the inflatable START arch at 0.86–0.89, more confidently than real smoke scored (0.4–0.8) |
| Time per look | ~4.6 s ("lying") and ~5.8 s ("smoke") per frame on 4 cores |

A simple colour check inside the box (grey, blurry) did not separate real smoke from the arch, so no setting gives useful smoke alerts.

## Decision (D78)

- **The fall check is in.** `trekker-station model install gdino-tiny` turns it on. It looks at **one frame every 10 seconds** beside the person model, with a score limit of 0.5, matching rule A4. A box covering almost the whole frame is ignored. Each stored sighting records which model made it.
- **The smoke check is left out.** It would cry wolf in crowds and camps. A9 still works with any future smoke model added to the registry.
- **Test:** `tests/test_grounding.py`.

## Not shown yet

- Falls seen **from a drone** at 30–120 m. All the fall photos were taken from the ground, and a lying person seen from above looks different. This is the next check, with staged falls (someone lying on a mat) filmed by the Avata and the Atom 2.
- People sitting or resting on the trail. They may be flagged; the operator dismisses the alert, and the feedback labels (R4) record it.
- Speed on the Mac station, and whether one look every 10 s slows the person model there.

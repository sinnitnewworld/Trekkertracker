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
- How the fall look affects live person detection on a real drone stream.

## On the owner's Mac (6 Dec 2026)

- Installed with `trekker-station model install gdino-tiny`; checksum passed.
- **One fall look takes about 10 s** on that Mac (4 processor threads for Docker); a normal frame takes about 1.4 s.
- Memory while a stream is analysed: about 2.8 GB for both models (of 7.75 GB for Docker).
- **Fixed after this:** the first version ran the look in line, so person detection stopped for ~10 s every 10 s.
  Live video now runs the look on its own thread: people keep being found, the fall result arrives a few seconds
  later and is stored with the time and drone position of the frame it was made on (not drawn on the live view;
  its alert is raised). Test: `test_a_slow_fall_look_never_holds_up_people_and_still_raises_its_alert`.
- **Also fixed:** `trekker-station update` now replaces the station's own command as well. The Mac still had the
  old command, which set the wrong setting on the first install (corrected there by hand).
- **More CPUs did not help** (Mac, Docker raised from 4 to 8): person frames during a fall look still took 3.7–6.4 s,
  and the plain person benchmark went from 0.78 to 0.69 frames a second. Cause: each model took every core, so the
  two fought. **Fixed:** when the fall check is on, the person model gets three quarters of the cores and the fall
  look a quarter (at least 1); alone, the person model keeps all of them. On a 4-core test machine, 15 frames at
  1 a second: person frames **1.0–1.5 s throughout** (before: up to 3.4 s during each look). The fall look itself
  is slower (about 13 s on 1 thread), so a new one starts every ~15 s instead of every 10 s. Test:
  `test_person_and_fall_models_get_their_own_share_of_the_processor`.
- **On the Mac after the fix** (8 Docker CPUs: 6 threads for people, 2 for the fall look), 15 frames at 1 a second:
  every frame took **1.2–1.9 s**, with no slowdown during the fall look (before: 3.7–6.4 s). A normal frame is about
  0.3 s slower than with all 8 threads. One fall look takes about 10 s, so a look about every 10–12 s. Plain person
  benchmark: 0.71 analysed frames a second (0.69 before).

## Can person detection get faster on a processor? (6 Dec 2026)

Measured on a 4-core test machine with the 32 frames of the owner's clip (test only, not kept here):

| Try | Speed | People found |
|---|---|---|
| Current: 6 tiles, one at a time | 1.05 s per frame | 1528 |
| All 6 tiles in one call | 1.01–1.07 s | the same 1528, same scores and boxes |
| 8-bit copy of the same model (`model_uint8`, same publisher and revision) | 1.09 s | 1361 of the 1528 (89 %), plus 370 boxes the current model doesn't make |
| 8-bit, signed (`model_int8`) | does not run on onnxruntime's processor backend | — |

- Where the time goes: preparing the tiles 0.04 s, the model 1.10 s, reading out the boxes 0.001 s per frame.
- **The 8-bit model is rejected:** it misses one person in ten and is not faster.
- **One call for all tiles is kept** (identical results, any model whose batch size is not fixed; a GPU gains from it),
  but it does not speed up a laptop processor. Test: `test_all_tiles_go_in_one_call_with_the_same_results`.
- Fewer or smaller tiles would be faster but would miss small, far-away people, so they were not tried.
- **Conclusion:** on a laptop processor about 0.6–0.7 analysed frames a second is the limit for this model without
  losing people. More speed needs an NVIDIA graphics card (the station already supports one; about 5 frames a second).

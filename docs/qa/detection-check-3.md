# Detection check 3: can the counts and alerts be trusted? (8 Dec 2026)

**Why:** on the station, the pilot page showed two people as three or more, and a scan counted more people than
were there. For a safety product a wrong number is worse than no number, so this check asked one question:
**when the screen says something, is it true?**

**Footage (test only, not kept in this repository):** 11 short drone clips of hills, trails and walkers, cut to
11–30 frames each at the live rate (1 frame a second, 960×540). 4 clips show hikers (1 or 2 people, counted by
hand from the frames); 7 show **no one** (ridges, forests, roads). A crowded race clip was used to check that a
crowd is still seen. Same machine as checks 1–2: 4 processor cores, no graphics card. The person model is D-FINE
small with tiles, as live. The detector's raw boxes were saved once and every rule below was scored on the same
boxes (`run_detect.py`, `score.py`, kept with the test footage, not in the repository).

## What was wrong

| Way the old version misled | Seen on real footage |
|---|---|
| **One person became several.** At 1 frame a second, a drone that drifts or turns moves a distant person by more than their own size between frames. The tracker matched by box overlap only, so it lost them and started a new "person" each time. | 2 hikers became **14, 14 and 39 tracks** in three clips; 1 hiker became **9**. A scan using tracks would count them all. |
| **One frame was enough.** Every box the model drew, even once, was drawn, counted on the live view and stored. | In empty scenes the model saw a "person" in rocks, bushes and a hillside: the live count was wrong in **81%, 95% and 55%** of frames of three of the seven empty clips. |
| **Faint boxes that keep coming back.** Some rocks look like a person frame after frame at 0.40–0.52, so "seen twice" alone doesn't stop them. | 3 of 7 empty clips. |
| **Giant faint "people".** A box covering half the frame at 0.3–0.46: a hillside or a cloud. | In 2 empty clips and 2 hiker clips. |
| **One fall look raised a critical alert.** The fall model looks once every ~10 s; one look over the line raised A4. | In 47 looks over all 11 clips, one "person lying" at 0.57 — a **walking hiker** (their person box was twice as tall as wide). The old rule would have raised a critical fall alert. |

## What changed (D79)

1. **Tracking follows the camera.** Before matching, the station measures how far the whole picture moved
   (phase correlation on a small grey copy) and takes that away. Small, distant people are matched by distance
   in their own box sizes and similar size, not overlap alone. A person missed for a few frames is kept where they
   should be.
2. **One frame never counts.** A box is *checking* until it is seen in 2 frames within 3, and at least once at
   **0.55** or above. Only confirmed people are counted, stored, put on the map or used in alerts.
3. **Implausible boxes are dropped:** a "person" taller than 40% of the frame unless the model is at least 0.6 sure.
4. **A fall needs two looks and the person model's agreement:** a second sighting at the same place (after taking
   away the camera's movement) within 60 s, each time with the person model seeing a person there who is **not
   clearly upright**. A single look is still stored and shown to the pilot as a card: "Seen once, not confirmed.
   Have a look." Smoke, fire and wildlife alerts also need two sightings.
5. **The scan count** is the most confirmed people seen together in one frame, held for two frames. A person
   counts if the AI was sure of them at some point (rule A1's limit), so a faint box of a confirmed person no
   longer makes the count dip.
6. **The screen is honest.** Counted people: solid yellow box. Still being checked: thin white box, "checking",
   not counted. A confirmed person the AI missed this frame: faded box, "hidden", still counted.

## Results (same boxes, old rules → new rules)

| Clip | People really there | Scan count, old (tracks) | Scan count, new | Live count exactly right, old → new | Live count too high, old → new |
|---|---|---|---|---|---|
| Hikers A | 2 | 39 | **2** | 60% → 96% | 32% → **0%** |
| Hikers B | 2 | 14 | **2** | 59% → 47% | 29% → **0%** |
| Hikers C | 2 | 14 | **2** | 43% → 62% | 5% → **0%** |
| Hiker D | 1 | 9 | **1** | 53% → 47% | 7% → **0%** |
| 7 empty scenes | 0 | 2, 2, 1, 0, 0, 0, 0 | **0 in all 7** | 3 clips mostly wrong → all 100% | up to 95% → **0%** |

**Falls:** the one false fall look (the walking hiker) would no longer raise an alert: it was seen in one look
only, and the person there was upright.

## Three more clips from the owner (8 Dec 2026, checked after the change)

| Clip | What it shows | Result |
|---|---|---|
| Group photo, drone rising and flying back | About 80 people on a lawn | Up close: up to 81 in view. From far away the group is a small patch and the scan count was 60: **too few, by about a quarter**. Before: 370 "tracks" for the same people. |
| Street procession (portrait video) | A crowd walking and on a cart | Up to 35 in view; scan count 29 (before: 117 tracks). Not counted by hand: too many people. |
| Phone video indoors | 2 people close up, plus 1–2 people far back in a doorway | Both near people found at 0.93–0.95 and kept (the "giant faint box" filter only drops faint boxes). The small far box was a **real person** in the doorway. One false box: a dark banner beside a man, at 0.53–0.59, confirmed in some frames. |

A stricter limit of 0.6 removed the banner box but lost about 1 in 8 real people in the crowds (81 → 70 up close).
Too few people in a scan can start a needless search, so 0.55 stays.

## What it still gets wrong (plainly)

- **It can count too few.** Where the live count is not exactly right it is now always *too low*, never too high:
  small, distant people are sometimes not seen in a frame, and a new person takes about 2 seconds to be confirmed.
  In two clips the live count was right in under half the frames. The scan count (over a whole scan) was right in
  every clip. The screen says "in view", not "in the zone".
- **Crowds:** in the race clip about a quarter fewer people were confirmed than before (the least clear ones).
  A crowd is still clearly a crowd; the exact number in a dense crowd is not reliable, before or now.
- **Small test set, tuned on itself.** The 0.55 and 40% limits were chosen on these 11 clips, so they fit them.
  They need checking on new footage from the sites, especially at dawn, dusk and in mist.
- **No real fall on drone video was available.** The fall rule is now much harder to set off falsely; whether it
  still finds a real fallen person from the air is **not yet measured**.
- A real person standing still on a ridge who never scores 0.55 (very far, half hidden) stays "checking" and is
  not counted. The pilot still sees the white box.

## Tests

`tests/test_trust.py` (camera movement, one frame never counts, faint repeating boxes, giant boxes, fall support,
per-person confidence), plus the updated scan, search, fall-card and hazard tests in `tests/test_aerial.py` and
`tests/test_r4.py`.

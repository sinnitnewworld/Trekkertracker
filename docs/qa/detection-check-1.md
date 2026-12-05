# Person detection check 1: the owner's sample clip (5 Dec 2026)

**What was checked:** how well the station's person model (D-FINE small, D74) finds people in real drone video.

**The clip:** the sample video the owner shared, used **for testing only**. It is not in this repository and was not used to train anything. It is 2 min 8 s, 1280×720, of a **half-marathon start and course** in a town, filmed from a low drone (roughly 10–40 m). It is **not trek footage**: no trees over the path, and the people are larger and easier to see than on a forest trail.

**How:**
- 32 frames, one every 4 s, analysed at the station's live size (960×540, 3×2 tiles).
- Every box was drawn on its frame and checked by eye.
- People were counted by hand on the quieter frames.
- Machine: 4 processor cores, no graphics card.

## Results

| What | Result |
|---|---|
| People near and at mid-distance (walking, running, cycling, standing, seen only from the shoulders up) | Found in every frame checked, at 0.82–0.93 confidence |
| Boxes at 0.5 or above | Almost all are real people. Exception: an inflatable START arch was called "person" 3 times in 1 of 32 frames (0.72–0.81) |
| Boxes at 0.4–0.5 | Mixed: mostly tiny far-away people (right), some posts or signs (wrong) |
| Very small, far-away people (under about 15 pixels tall) | Often missed or weak (0.3–0.5) |
| Double boxes before the fix | 9% of boxes at 0.4 or above (102 of 1,148) were a head or half a body boxed again inside the same person's box. This happens where the model's tiles cut a person |
| Speed | ~0.9–1.2 s per frame on 4 cores (small model); the medium model is ~40% slower and finds ~9% more boxes |

## Changed after this check

- **Part-of-a-person merge (detector):** a smaller, weaker box is dropped when at least 70% of it lies inside a stronger box and its area is 5–60% of that box. This removed the 102 double boxes.
- **Tiny people are protected:** a box under 5% of the bigger box's area is never merged, so tiny people standing under a wrong large box are kept.
- **Known trade-off:** two people walking shoulder to shoulder can be merged into one (seen once in 32 frames). For safety this is the better mistake: one person too few raises a "count lower than expected" check, while one too many could hide a missing person.
- **Test:** `test_a_part_of_a_person_inside_their_box_is_not_counted_again`.

## Not shown by this clip (still to check on trek footage)

- People under tree cover, on hillsides, or seen from 60–120 m.
- Avata 360 and Potensic Atom 2 footage of a real trail.
- Night (needs a thermal camera; neither test drone has one).
- Large odd shapes in camp (tents, tarps), given the arch mistake above.
- Precision and recall in numbers (T-AI-7) need labelled trek clips. This check is by eye only.

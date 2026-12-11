# Detection check 4: people, not sightings (11 Dec 2026)

**Why:** an uploaded video's result said "{n} sightings": one line per person per stored second. A 2-minute video
of 10 people gave several hundred. On a field day with 30 trekkers, a screen that says "600" is useless. The
question here: **can the station say about how many different people a video showed?**

**Footage (test only, not kept in this repository):** 8 trek videos, analysed at 2 frames a second (as uploads and
second looks are), plus one hiking montage the model was never tuned on. The real number of people in each was
counted by hand from the frames; for the two crowds it is a range, because people overlap and leave the picture.
Same machine as checks 1–3 (4 processor cores, no graphics card), D-FINE small with tiles. The detector's boxes
were saved once and each rule scored on the same boxes.

## Two numbers, two jobs

| Number | What it is | Used for |
|---|---|---|
| **At least M seen together** | The most people confirmed in one frame (second highest, so one odd frame can't raise it) — `count_people`, unchanged since D79 | Headcount checks, zone checks, alerts, the second look's verdict. It can be too low, never much too high: the safe direction for a headcount. |
| **About N different people tracked** | Different people the tracker followed for at least 3 stored seconds — `count_tracked` (new) | What an operator reads for an uploaded video or a second look. Never less than M. |

A headcount that is too high is the dangerous mistake: it says everyone is there when someone is missing. So
alerts keep the conservative number, and the new one is shown beside it, worded "about".

## What changed in the tracker (D82)

1. **One person, one box.** A person box at least 70% inside a surer person box (a rucksack, legs, a shadow) is
   dropped before tracking.
2. **Stones aren't people.** A small box (under 3% of the frame height) that is roughly square (less than 1.8 times
   taller than wide) must reach 0.65, not 0.55, to be confirmed. These were stones beside a trail. Distant people
   seen from the side are tall and thin and keep the usual bar.
3. **One person, one id after a gap.** A confirmed person lost for up to 10 s and found again within 4 of their own
   box sizes of where they were heading, at a similar size, takes their old id. Someone found while the old
   track was still running is never joined to it, so two people seen at once are never merged.

## Results (2 frames a second)

| Video | Real people | At least seen together | About different people | Before (different track ids) |
|---|---|---|---|---|
| 1 — big camp crowd | 25–40 | 36 | 53 | far more |
| 2 — group on a slope | 30–50 | 20 | 31 | far more |
| 3 | 2 | 2 | 2 | |
| 4 | about 12 | 8 | 10 | |
| 5 | 2 | 2 | 3 | |
| 6 | 5 | 5 | 5 | |
| 7 | 3 | 4 | 4 | |
| 8 | 5 | 3 | 3 | |
| Hiking montage (unseen) | 59 over many short shots | 9 | 28 | |

The stone rule changed only video 7 (5 → 4) and video 2 (33 → 31); nothing on the montage or the stock clips.

## What this means

- For small groups (2–12 people) "about N different people" is right or within one.
- In a dense crowd it is about 30% over (53 for 25–40): people crossing behind each other lose their id. That is
  why it says "about" and why headcounts don't use it.
- In a montage of short shots it is well under (28 of 59): each person is on screen for a second or two, under the
  3-second minimum. A real patrol films longer than that.
- "Seen together" is still the safe number and is never above "different people".
- Not done: joining the same person across different drones, or by their place on the ground from the drone's
  position log (SRT). Each video source is counted on its own and the larger is taken, never the sum.

## Tests

`apps/server/tests/test_trust.py`: a box inside a surer box is dropped; a person hidden for a few seconds keeps
their id; someone found far away or much later is someone else; two people at once never share an id; small round
boxes need 0.65; `count_tracked` counts each person once and takes the larger video source, not the sum.
`test_second_look.py` and `test_search.py` check that the second look and the upload result carry the numbers.

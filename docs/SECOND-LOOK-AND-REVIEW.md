# Second look, recordings and the Review page (D80)

The live view on the pilot's phone is a **first guess**, made at about one frame a second while the drone flies.
D80 adds a calmer, second opinion and a person who checks, so the count the control room trusts is not
only what the live view thought it saw.

Why: our moat is trust (D79, docs/DIRECTION-CHECK.md). A system that is "usually right" is not enough on a
mountain. The live view must be quick; the second look can be careful; a person has the last word.

## In one picture

```
 drone video ──► live view (1 frame/s) ──► pilot page and dashboard: boxes, counts, "checking" boxes
      │
      └─► recorded in one-minute pieces (deleted after the site's video retention)
                 │
                 └─► second look (2 frames/s, careful) ──► one verdict on the Review page
                                                         └─► replaces the live count for that scan
 AI findings (one snapshot per person or hazard) ──► Review page: Person / Not a person / Can't tell
                                                         └─► "Not a person" corrects the count now
                                                         └─► answers are the training and test set
```

## 1. Recordings

- The media server records every live stream in **one-minute pieces** on the station
  (`data/recordings/live/<stream>/`, times in UTC).
- Pieces are **deleted after the site's raw-video retention** (`raw_video_days`, set on the Setup page; the demo
  uses 7 days). Before D80 they were kept forever by mistake; the nightly retention job now deletes them.
- Staff with video access open **Review → Recorded video** and press a minute to play it. Each viewing is
  written to the audit log. Only the patrol's own pieces can be opened.
- Recordings stay on the station. They are not sent to the cloud.

## 2. Second look

**When it runs**
- After every zone scan the pilot finishes (always).
- Every 3 minutes of flight, over the minutes just flown (skipped while an earlier look is still waiting, so a slow
  station never falls further and further behind).
- When someone presses **Look again at the last 3 min** on the Review page.

**What it does**
- Reads the recording of that time at **2 frames a second** (twice the live rate), with the same tracking and
  confirmation rules as live (D79). A site can choose a bigger, slower model for it (`TT_SECOND_LOOK_DETECTOR`,
  e.g. `dfine-m`).
- Looks for a person lying down every 5 seconds (if the fall model is installed).
- For a scan, its count **replaces** the live count for that zone check (an uploaded file, if any, still wins).

**The verdict** (one per look, in this order):

| Verdict | When | What to do |
|---|---|---|
| **Go there** (red) | A possible person lying down was seen in more than one look, at the same place, with a person there | Fly there and look. The map position is shown when the drone's position is known |
| **Check again** (amber) | Fewer people than expected; or a possible fall seen once; or live and second look differ by 2 or more | Fly the zone again, lower and slower |
| **Can move on** (green) | Nothing above | The drone can go on (or home if the round is done) |
| **No recording** | Nothing was recorded for that time | Rely on the live view |

Each verdict says how many frames it read and how long it took, so a slow station is visible.

## 3. The Review page (dashboard → Review)

For the people watching the drone video in the control room. **The pilot does not see it**: the pilot flies.
Operators and site leads can answer; others see the verdicts only.

- **Second look**: the verdicts above, newest first.
- **Check what the AI found**: one close-up for each person or hazard the AI followed in the last 24 hours that
  nobody has answered yet, possible falls first. Press:
  - **Person** (or **Yes** for a fall): it was right.
  - **Not a person** (or **No**): it was wrong. It is removed from the zone count **straight away**, for every
    frame of that track, and the affected scans are counted again.
  - **Can't tell**: kept for the record, changes nothing.
- **Recorded video**: the minutes of this patrol, to play.

A short guide for staff:
1. Keep the Review page open on a second screen during a patrol.
2. When a verdict turns red or amber, tell the pilot by radio. Don't wait for the pilot to notice.
3. Answer close-ups when there is a quiet moment. A minute of answers after each patrol makes the next model better.
4. If unsure, press **Can't tell**. A wrong "Not a person" removes a real person from the count.

## 4. Learning from the answers (controlled, never automatic)

The answers are the start of our own drone dataset (the release model in D39 must be trained on drone footage).

```
trekker-station admin labels export --out /var/lib/trekker/data/labels-2026-12     # answered close-ups, COCO-style labels
trekker-station admin model compare --labels /var/lib/trekker/data/labels-2026-12 --candidate dfine-m
```

`compare` scores the current model and the candidate on the answered pictures and says plainly which is better,
or that it is mixed. **Nothing switches by itself**: a site lead installs a new model only after it wins
(`trekker-station model install <id>`). The export contains frames from the drone video: treat it as evidence,
keep it on the station or an encrypted drive, never in a public place. No faces are cropped or stored (T-AI-8).

Limits, honestly:
- The export only labels what the AI found. People it **missed** are not in it, so a dataset built only from
  answers can't teach the model about misses. For that, someone must draw boxes on recorded frames (not built).
- Training a new model is not built into the station. It needs a GPU machine and care about dataset licences (D74).

## 5. Settings (station.env)

| Setting | Default | Meaning |
|---|---|---|
| `TT_SECOND_LOOK_FPS` | 2 | Frames a second the second look reads |
| `TT_SECOND_LOOK_EVERY_MIN` | 3 | Minutes of flight between timed looks |
| `TT_SECOND_LOOK_DETECTOR` | (same as live) | A different model for the second look, e.g. `dfine-m` |
| `TT_SECOND_LOOK_HAZARD_EVERY_S` | 5 | Seconds between fall looks in the second look |

It runs as its own service (`second-look`) so it never slows the live view.

## 6. What is tested and what is not

Tested (automated): recordings belong to their patrol, play back, and are deleted on time; the second look recounts
a scan and gives "check again", "can move on" and "no recording"; timed looks don't pile up; "Not a person" changes
the count and the pilot can't answer; export, scoring and compare; the Review page in the browser, with the
accessibility check.

**Not tested yet:**
- How long a second look takes on the Mac station. On a laptop processor, 2 frames a second of 6 tiles each may
  take longer than the flight it looks at. Each verdict shows `seconds taken`; if it is behind, set
  `TT_SECOND_LOOK_FPS=1`.
- Real drone footage through the whole loop (record → second look → verdict) at a site.
- Whether operators find the close-ups clear enough to answer quickly.

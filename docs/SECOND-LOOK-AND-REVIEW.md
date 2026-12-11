# Second look, recordings, the Review page and searching (D80, D81, D82)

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
- It says **about how many different people** it tracked and **at least how many were seen together** (D82,
  docs/qa/detection-check-4.md). The count, the verdict and the zone check use "seen together": the safer number. Uploaded
  drone videos say the same two numbers instead of a count of sightings.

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
| `TT_SECOND_LOOK_SEARCH_WIDTH` | 1920 | (D81) Widest the recording is read for scan and asked looks; 0 = the live size |
| `TT_SECOND_LOOK_TILE_PX` | 480 | (D81) About how wide each tile is when searching |
| `TT_UPLOAD_SEARCH_WIDTH` | 2560 | (D81) The same for uploaded drone recordings |
| `TT_UPLOAD_TILE_PX` | 480 | (D81) Tile width for uploads |
| `TT_LOOK_HERE_MAX` | 20 | (D81) Most look-here places per look or upload |
| `TT_SECOND_OPINION_MODELS` | auto | (D81) Models that check each place from a close-up; `auto` = `dfine-m` and the fall model if installed; empty = none |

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

## 7. Searching for people the AI can't see (D81)

The models find clear shapes but miss people a person watching spots at once: someone dark among trees, someone
small and far away. The live view can't fix that: it must keep up.
So the station now **points**, and **people look**.

1. **Full detail.** A scan's second look (or one you ask for) reads the recording at its own size, up to
   1920 pixels wide, and an uploaded drone recording up to 2560, instead of the live view's 960×540. It cuts each
   frame into tiles about 480 pixels wide, so a small person fills more of what the model sees. Each look shows the
   size it used. It costs time: 1920×1080 is 15 tiles a frame instead of 6 (about 2.5 times slower); a 2560 upload is
   about 28. Timed looks (every few minutes) stay at the live size so they keep up.
   *This only helps when the recording has more detail than the live view.* A 360p copy gains nothing.
2. **Movement as a second clue.** A weak "maybe a person" box that the tracker never confirmed is compared with the
   frames before and after it. The drone's own movement is taken out by lining up the surroundings. If what is in the
   box still changes 2.5 times more than its surroundings, it is marked **Moving** and put first. Movement on its own is
   never used: in forest footage the strongest moving things are sun on leaves and water. Boxes over 6 % of the frame
   are left out too: a person seen from a drone is small, and such boxes are the model guessing at patches of trees.
3. **Look here.** Up to 20 such places per look, one per place every 2 seconds. People the tracker confirmed are left
   out (they are already counted).
4. **A second opinion.** Each place is cut out of its frame as a close-up and shown to the slower models: D-FINE
   medium and the fall model (Grounding DINO), if installed. A close-up fills the model's whole picture, so a small
   person looks much bigger to it. If one of them is at least 40 % sure there is a person at the place, the place is
   marked **Another model agrees** and listed first, with what each model said. Only the places are checked, not the whole
   recording (which would take hours). On a laptop processor that is still about 15 seconds a place with both models,
   so up to 5 minutes: the verdict and the places show first, and the second opinions appear when ready.
   `TT_SECOND_OPINION_MODELS` (default `auto`) chooses the models.
5. **People's eyes.** Review → a look with places → **Replay and look**. **Show** jumps to the moment at half speed
   with an orange box; **Play slowly from here** starts 3 seconds before. Watch the whole picture, not only the box.
   - **Person here**: raises an alert, "Person seen on a replay", for the operators to act on (send someone or fly
     there). Then **drag a box around the person** on the picture (at a place, its box is shown to start with) and
     press **Save: person here**, or **Save without a box**. It works for someone outside every box too: pause where
     you see them and press it.
   - **The box teaches the next model.** With a box, the station saves that frame (full size, as evidence, kept for
     the site's evidence retention) and `labels export` includes it as a person **the AI missed**. `model compare` then
     reports how many of those missed people a new model finds. These are the most useful examples there are.
   - **Nobody there**: kept, so the place shows as looked at.
   Both are logged. Pilots can't mark (they fly).

**How much the second opinion helps is not measured yet either.** Close-ups cut from low-detail footage are
blurry, and the slower models often see nothing in them; 4K uploads should do better (untested). "Another model
agrees" is a hint about where to look first, never a reason to skip a place.

**How much it helps is not measured yet.** On test footage under forest it pointed at some people and not
others, and movement often doesn't help when the drone flies fast and low over trees (leaves move more than a
standing person). The replay and **Person here** are what make the rest findable: a person watching slowed-down video.

**The drone's own recordings.** A recording uploaded after the flight (the drone's 4K file) is searched the same
way, at up to 2560 pixels wide, and gets the same second opinion. The Review page lists it under **The drone's own
recordings** with its time span, the size it was searched at and its places; **Replay and look** opens the same
half-speed replay with the same marks. A drawn box saves that frame, read from the upload itself. Most drones record
H.265 by default, which Chrome and Edge often can't play: on the Mac, open the dashboard in Safari, or set the drone
to record H.264.

**A person model that has seen people from above.** `tools/training` is a kit to train one (item 6 of D81); its
README has the steps. It mixes a public aerial set (HERIDAL: drone photos of people in rough terrain, listed as CC BY
3.0, commercial use allowed with credit; read from the AIR project because the dataset page itself couldn't be
reached from here, so check it before use) with the people operators confirmed or boxed on the replay, fine-tunes
the station's own D-FINE on a rented graphics card, and checks the exported file gives the same answers in the
station's own runtime. `tt-admin model add` puts it beside the other models without switching it on; `model compare`
on footage it never trained on decides. Other sets: VisDrone gives no licence (ask the authors); WiSARD, SARD and
NOMAD: licence not confirmed. AIR (a model trained on HERIDAL) is Apache-2.0 code with CC BY 4.0 weights, but an older
Keras RetinaNet; not used. HERIDAL is Croatian scrub, not Western Ghats forest: our own labelled footage matters more.

**Not built yet, honestly:**
- The kit has only been run on a computer without a graphics card, on made-up pictures, to prove each step works
  (prepare, train, export, add, compare). No real training run has been done, so whether an aerial model finds more
  people here is unknown.
- Thermal cameras see people under thin canopy far better than any model on a colour picture. That is a drone choice,
  not software (the station can analyse a thermal stream as video, untested).


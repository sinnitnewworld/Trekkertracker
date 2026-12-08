# Trekker Tracker: one complete flow, start to finish

One walk-through of everything, in the order it happens: from an empty station to a trek day and a drone patrol,
to the end of the day. Each step says **who** does it and **where**. For each role on its own, see
[ROLE-GUIDE.md](ROLE-GUIDE.md).

The example: the site "Kumara Parvatha trail". **Asha** is the site lead, **Ravi** the operator, **Kiran** the
pilot, **Manju** the guide at the gate, and group **G-1** has 8 trekkers from Trek Co.

---

## Part 1. Get the station ready (once)

**1. Install the station.** *Who: the person setting up. Where: the station computer.*
- Mac: `deploy/field-station/install-mac.sh`. Windows: `install-windows.ps1`. Linux: `sudo install.sh`.
  The steps are in `deploy/field-station/README.md`.
- The disk must be encrypted. The installer downloads the person-detection model once; after that the station
  works without internet.
- Optional: the fall check, with `trekker-station model install gdino-tiny`.

**2. Remove any test or demo data before going live.** *Who: the same person. Where: the station computer.*
- `trekker-station reset-data`, then type `DELETE`.
- This deletes every site, person, trek, patrol, picture and recording, including the demo site. It makes a
  backup first.
- It keeps the settings, the certificate phones already trust, and the models.
- To keep the demo logins for practice and only clear what happened (treks, alerts, patrols, pictures,
  recordings), use `trekker-station reset-data --keep-logins` instead. Then skip step 3.

**3. Create the first admin.** *Where: the station computer.*
- `trekker-station first-admin asha.admin "Asha"`, and choose a password.

**4. Phones trust the station.** *Who: everyone with a phone or tablet. Where: each phone, once.*
- Open `http://<station>/station-ca.crt` and install the certificate.

## Part 2. Set up the site (once per site)

**5. Add the site.** *Who: platform admin. Where: `/admin.html` → Sites → Add a site.*
- Name, permission reference and expiry, power setup, and how long to keep pictures, video and GPS positions.

**6. Add the people.** *Where: `/admin.html` → People.*
- Add Asha as **site lead**, Ravi as **operator**, Kiran as **pilot**, and Manju as **guide** (press **New PIN**
  for Manju).
- Give each one their login face to face. Each sets up the authenticator app.
- Add **Trek Co** under Trekking companies, with its manager.

**7. Draw the trail.** *Who: Asha. Where: dashboard → Map.*
- Edit the map, import the trail (GPX or KML), split it into zones, and add the entry, the exit and checkpoints.
- **Check and publish.**
- **Offline map → Make the offline map** (needs internet once).

**8. Add the drone.** *Who: Asha. Where: dashboard → Drones → Add a drone.*
- Model, registration, and weather limits from the manual.

**9. Set up the gate phone and contacts.** *Who: Asha. Where: dashboard → Setup.*
- **Checkpoint phones → Set up.** Manju scans the QR code with the gate phone's camera.
- **Outside agencies:** add the forest range office, police and hospital with phone numbers.
- **Dangerous wildlife**, and **zone reference pictures** for the pilot.

## Part 3. The trek day

**10. Bookings arrive.** *Who: Trek Co, or Asha.*
- From Trek Co's booking system, or **Setup → Import bookings (CSV)**, or a walk-in at the gate.

**11. Plan the day.** *Who: Asha. Where: dashboard → Treks and Setup.*
- **Treks → Plan a trek from the trail list**: G-1, 8 people, today, on the published trail.
- **Setup → On duty now**: Ravi, Kiran and Manju.
- The trek's readiness list shows anything still missing.

**12. Start the shift.** *Who: Ravi. Where: dashboard.*
- Log in, take over the shift, check **Station health**, and keep the **Overview** open.

**13. Check the group in.** *Who: Manju. Where: the gate phone, Checkpoint App.*
- Log in with name and PIN, and find G-1 in the day list.
- Count 8 people. If 9 turn up, Asha approves the extra person with her PIN on Manju's phone.
- Give and scan 8 wristbands, and optionally a GPS tracker for the group.
- The group leader opens `/tracker.html`, enters their wristband code and presses **Start sharing**.

**14. The group walks.** *Where: the trail. The station does this by itself.*
- Each checkpoint scan, and each GPS position from the leader's phone or tracker, updates the map.
- The station knows when G-1 **should** be at each checkpoint. If G-1 is late, leaves the trail, or stops sending,
  an alert comes.

**15. Handle an alert.** *Who: Ravi. Where: dashboard → Alerts.*
- "G-1 late at Stream crossing". Ravi **acknowledges** it and radios Manju.
- If nobody answers, Ravi presses **Escalate**: an incident opens with a radio script and the last position.
- Ravi follows **Next step**: SMS, a call to the range office, and a handover if needed.
- Every step is timed. Ravi closes the incident when G-1 is safe.

## Part 4. A drone patrol

**16. Get ready to fly.** *Who: Kiran. Where: phone, `/pilot.html`.*
- Choose the drone, check the weather and enter the battery. The station refuses if the weather is outside the
  drone's limits.
- **Start patrol**. In DJI Fly, start live streaming to the short RTMP address shown.
- Wait for **"Video is arriving."**

**17. Scan a zone.** *Who: Kiran.*
- **Next check** shows the zone where G-1 should be now. Fly there and press **Start scan**.
- After the time shown, press **Scan done → The whole zone**.
- The result, e.g. **"Found 7 of 8 expected"**, appears straight away. This is the live view's first guess.

**18. The station looks again.** *Where: the station, by itself (D80).*
- Within a minute or two the station re-reads the recording of that scan, more carefully, and gives a verdict on
  the dashboard's **Review** page:
  - **Can move on**: e.g. it found all 8. Its count replaces the live count.
  - **Check again**: e.g. still 7 of 8. Ravi asks Kiran by radio to fly the zone again, lower and slower.
  - **Go there**: a possible person lying down, seen twice, with a person there. Ravi sends Kiran there at once.

**19. A person checks the AI.** *Who: Ravi. Where: dashboard → Review → Check what the AI found.*
- Ravi answers each close-up: **Person**, **Not a person** or **Can't tell**.
- A rock wrongly counted as a person? **Not a person** removes it from the count straight away.

**20. If someone is missing.** *Who: Ravi and Kiran.*
- The search starts from the last known position. Kiran flies the rings shown and presses **Found them** or
  **Not here, keep searching**. The control room sees every step.

**21. Land.** *Who: Kiran.*
- **Landed: end patrol**, then **Upload footage after landing** (with the `.SRT` file for exact positions).
- The recording stays on the station for the site's video retention, then it is deleted by itself.
  Staff can replay it on **Review → Recorded video**.

## Part 5. End of the day

**22. Check the group out.** *Who: Manju. Where: gate phone.*
- Scan all 8 wristbands at the exit. The Tracker App stops sharing and the GPS tracker is freed.

**23. Close the trek.** *Who: Ravi or Asha. Where: dashboard → Treks → Close trek.*
- It works only when nobody is left on the trail; otherwise it says who is still out.

**24. Hand over the shift.** *Who: Ravi. Where: dashboard → Shift.*
- Hand over with notes, or end the shift.

**25. Reports and records.** *Where: dashboard → Reports, or `/company.html` and `/authority.html`.*
- The daily summary is ready. Trek Co sees its own groups; the forest department sees counts and incidents (no
  names, no video).
- Evidence exports need a site lead's approval, and every step is logged.

**26. Every night, by itself.** *Where: the station.*
- A backup of the database and the pictures.
- Old pictures, recordings and GPS positions are deleted after the site's retention periods.

## Part 6. Getting better over time (optional, site lead)

**27. Test a better AI model on your own answers.** *Where: the station computer.*
- `trekker-station admin labels export --out /var/lib/trekker/data/labels-<date>`
- `trekker-station admin model compare --labels /var/lib/trekker/data/labels-<date> --candidate dfine-m`
- It says plainly which model did better on your own footage. Nothing changes until you install a model yourself.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| Red status line: "System down. Use the paper pack and radio." | Switch to paper and radio. Tell the site lead. The station restarts by itself after a power cut |
| "Video stopped arriving" on the pilot page | Check the phone's connection to the station Wi-Fi; restart streaming in DJI Fly |
| Second look says "No recording" | Rely on the live view; check the video was arriving during the scan |
| A phone says the connection is not private | Install the certificate (step 4) |
| A phone can't send ("N waiting to send") | Nothing to do: it sends when it has signal |

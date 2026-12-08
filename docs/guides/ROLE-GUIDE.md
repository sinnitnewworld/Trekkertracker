# Trekker Tracker: guide by role

A step-by-step guide for each person who uses Trekker Tracker. Find your role, then follow its steps.
For one walk-through of a whole day from start to finish, see [COMPLETE-FLOW.md](COMPLETE-FLOW.md).

**Addresses.** Every screen is on the field station. `<station>` below means its address on the site Wi-Fi,
for example `192.168.0.105`.

| Screen | Address | Who uses it |
|---|---|---|
| Admin | `https://<station>/admin.html` | Platform admin |
| Dashboard | `https://<station>/` | Site lead, operator, (pilot: read only) |
| Pilot page | `https://<station>/pilot.html` | Pilot, site lead |
| Checkpoint App | `https://<station>/checkpoint.html` | Guide |
| Tracker App | `https://<station>/tracker.html` | Group leader (a trekker) |
| Company page | `https://<station>/company.html` | Trekking company staff |
| Authority page | `https://<station>/authority.html` | Forest department or other authority |

**Every phone or tablet, once:** open `http://<station>/station-ca.crt`, install the certificate, then use
the `https://` addresses. Without it the browser shows a warning and the camera won't work.

**Logging in.** Staff use a username and password. Risky actions (changing settings, people, roles or exports)
also ask for the 6-digit code from an authenticator app; it works with the phone offline. Guides log in with their
name and a PIN on a checkpoint phone.

**On every staff screen**, the status line at the top says whether the station is healthy. Red means: use the paper
pack and radio.

---

## 1. Platform admin

Sets up the station's sites and people. Usually one person in our team.

**First time only (on the station computer):**
1. `trekker-station first-admin <username> "<Your name>"` and choose a password.
2. Open `/admin.html` and log in. Set up the authenticator app when asked.

**Add a site:**
1. **Sites → Add a site.** Fill in the site name, the permission reference (forest department or DGCA letter number)
   and valid-until date, the power setup, and how long to keep evidence pictures, incident evidence, raw drone
   video and GPS positions.
2. Press **Add site**.

**Add people:**
1. **People → Add a person.** Enter a name others will recognise, e.g. "Asha (site lead)", and a username.
2. **Add and make a login.** The temporary password and an authenticator QR code are shown **once**. Give them to
   the person face to face, never by message.
3. **Give a role**: choose the role and the site. Start with one **site lead** per site; the site lead runs the site
   from then on.
4. For a guide, press **New PIN** and give the PIN to the guide.

**Trekking companies:** **Trekking companies → Add**, then add the company's manager as a person with the
**company manager** role. An API key for their booking system can be made and revoked here.

---

## 2. Site lead

Runs one site. Has everything an operator has, plus setup, flying, approvals and exports.

**Before the season:**
1. **Map → Edit the map.** Nothing changes on the trail until you publish.
2. Import the trail from a GPX or KML file (from a phone GPS app or Google Earth).
3. **Split into zones**, add an **entry** and an **exit**, and add **checkpoints** (e.g. "Stream crossing, 45 min").
4. **Check and publish.** It lists anything missing in plain words.
5. **Map → Offline map → Make the offline map** (needs internet once). After that, the map works offline.
6. **Drones → Add a drone**: model, registration (not needed for nano), and weather limits copied from its manual.
7. **Setup**:
   - **Checkpoint phones**: **Set up**, then scan the QR code with each gate phone's camera. Or, on the station,
     run `trekker-station add-phone "Gate phone 1"`.
   - **Outside agencies**: the forest range office, police and hospital, with their phone numbers.
   - **Dangerous wildlife**: what to warn about on this trail.
   - **Zone reference pictures**: one photo of each zone helps pilots find it.

**Each day:**
1. **Treks → Plan a trek from the trail list** (or **Schedule a trek**) for each group, on the published route.
   Bookings also arrive from companies, or from **Setup → Import bookings (CSV)**.
2. **Setup → On duty now**: put today's operators, pilot and guides on duty.
3. Check each trek's readiness list. It shows only what is still to do.
4. During the day, do what the operator does (section 3), and also:
   - Approve check-ins that don't match the booking, using your PIN on the guide's phone.
   - Approve evidence exports (**Reports**).
5. At the end of the day, every trek must be closed. Updates and restores wait until then.

**Support access:** if our support team asks to look at the site, **Setup → Support access** shows the request.
Approve it for a set time, and end it early when they are done. While it is on, everyone at the site sees an
amber banner.

---

## 3. Operator (control room)

Watches the whole trail from the dashboard and acts on alerts.

**Start of shift:**
1. Log in on the dashboard. **Shift → take over** from the last operator, and read the open items.
2. **Shift → Station health**: every row should be green.
3. Keep the **Overview** open: the map, the alerts needing attention, and the drone in the air.
   During a patrol, keep the **Review** page open on a second screen (D80).

**When an alert comes** (there is a sound):
1. Read it. It says who, where and why, e.g. "G-1 late at Stream crossing".
2. **Acknowledge** it so others know you have it.
3. If it needs action, **Escalate**. An incident opens with a **radio script** and the last known position.
4. Follow **Next step**: radio the guide, send an SMS (**Tell people**; it waits for signal and can be cancelled),
   or hand over to an outside agency. Every step is timed and recorded.
5. Close the incident when the people are found and safe.

**Drone patrol (with the pilot):**
1. The **Drones** page shows the live video with the AI's boxes: solid boxes are confirmed people, thin white boxes
   are still being checked.
2. On the **Review** page:
   - **Second look** gives a verdict for each zone the drone scanned:
     - **Go there** (red): tell the pilot by radio.
     - **Check again** (amber): ask the pilot to fly the zone again, lower and slower.
     - **Can move on** (green): the drone can go on.
   - **Check what the AI found**: answer each close-up with **Person**, **Not a person** or **Can't tell**.
     "Not a person" removes it from the count straight away. If unsure, press Can't tell.
3. Bad weather: **No-fly → Set**. Zones then show "No drone check" and rely on GPS and checkpoints.

**End of shift:** **Shift → Hand over**, with notes. **Close trek** works only once nobody is left on the trail;
otherwise it shows who is still out.

---

## 4. Pilot

Flies the drone and follows the station's instructions. The pilot only sees what helps them fly: the next zone,
the count, and possible falls.

**Before take-off:**
1. On a phone, open `/pilot.html` and log in.
2. **Choose a drone.** Check the forecast, or enter the wind and temperature you see. The station refuses if the
   weather is outside the drone's limits and says why.
3. Enter the battery level. The page says how many zones this battery covers.
4. **Start patrol.** Then send the video to the station: in DJI Fly, open **Transmission → Live Streaming Platforms
   → RTMP** and type the **short address** shown (or scan the QR code). Wait for **"Video is arriving."**

**In the air:**
1. **Next check** shows the zone to scan, with **Fly here**, height and time.
2. At the point, press **Start scan**, and fly the zone for the time shown.
3. Press **Scan done**, then say how much of the zone you covered (e.g. **The whole zone**).
4. Read the result: "Found 8 of 8 expected" means go on. If fewer were found, the page says what to do.
5. A **possible person lying down** card:
   - **"Seen once, not confirmed. Have a look."** Look at the video and fly closer if you can.
   - **"Seen in two looks… The control room has been alerted."** Fly there.
6. If the control room starts a **search** ("Someone away from their group"), fly the rings shown. Press **Found
   them** if you see them, or **Not here, keep searching**.
7. **Skip zone** if you can't reach it. Swapped the battery? Enter the new level.

**After landing:**
1. **Landed: end patrol.**
2. **Upload footage after landing**, with the `.SRT` file if you have it. It gives exact positions on the map.

---

## 5. Guide (checkpoint phone)

Checks groups in and out at the gates, and scans wristbands at checkpoints. The phone works without signal and
sends everything when it can.

**Start of day:**
1. Open the Checkpoint App on the gate phone. (It was set up by the site lead with a QR code.)
2. Log in with your **guide name** and **PIN**. Wait for **"Day list loaded"**.
3. To change the language, use **Language** (ಕನ್ನಡ, हिन्दी, English).

**Check a group in (at the entry):**
1. Find the booking in the day list.
2. Count the people. If the count doesn't match the booking, a site lead approves with their PIN on your phone.
3. Give each person a wristband and scan it. Optionally give the group a GPS tracker.

**On the trail (at a checkpoint):** scan each wristband as the group passes. With no signal, the screen says
"N waiting to send"; it sends by itself later and then shows **"Everything sent"**.

**Problems:**
- **Lost wristband:** use the **New wristband** tab. The new one works and the old one stops working.
- **Group splits:** split it in the app, and join it again when it comes back together.
- **Someone turns back:** record it. If they have no escort, the control room must approve.

**Check the group out (at the exit):** scan everyone. The Tracker App stops sharing and the GPS tracker is freed.

---

## 6. Group leader (Tracker App)

One trekker per group shares the group's position from their phone.

1. Open `/tracker.html` (the guide shows you how), and enter your wristband code.
2. Press **Start sharing**. Keep the phone in a pocket; it sends when it has signal.
3. "Waiting to send: None" means everything has reached the control room.
4. It stops by itself when your group is checked out.

---

## 7. Trekking company (manager or viewer)

1. Open `/company.html` and log in.
2. See only your own company's bookings, and each group's progress on the trail.
3. Managers can add their own staff (company viewer, company guide).
4. You never see other companies, video, or other trekkers' details.

---

## 8. Authority (forest department)

1. Open `/authority.html` and log in.
2. See how many people are in each zone, incidents, and the 7-day report. No names, no video.
3. To see evidence for an incident, **request an export**. A site lead (or an authority approver) approves it, and
   every step is logged.

---

## 9. Other roles

- **Compliance officer:** handles evidence exports and erasure requests. Every action is in the audit log.
- **Finance:** billing and reports only.
- **Support engineer:** sees nothing at a site until a site lead approves support access. It is read-only and
  time-limited, and it is shown to everyone at the site.

## Who can do what (short)

| | Platform admin | Site lead | Operator | Pilot | Guide | Company | Authority |
|---|---|---|---|---|---|---|---|
| Add sites, people, roles | ✓ | | | | | own staff | |
| Edit and publish the trail map | | ✓ | edit only | | | | |
| Schedule treks | | ✓ | | | | | |
| See the dashboard and live video | | ✓ | ✓ | ✓ | | | |
| Handle alerts and incidents | | ✓ | ✓ | | | | |
| Answer the Review page | | ✓ | ✓ | | | | |
| Fly a patrol | | ✓ | | ✓ | | | |
| Check in and scan wristbands | | ✓ | ✓ | | ✓ | own company | |
| Approve check-in changes | | ✓ | | | | | |
| Approve evidence exports | | ✓ | | | | | approver |
| See counts and reports | ✓ | ✓ | ✓ | | | own | ✓ |

# Everyone together: one season, step by step

This is the whole system in the order things happen. Each step says **who** does it, **where**, shows a picture of
what they see, and **what everyone else sees at that moment**. Each role's own guide covers the same steps from that
person's side: [all guides](README.md).

The example: the site "Kumara Parvatha trail". **Asha** is the site lead, **Ravi** the operator, **Kiran** the
pilot, **Manju** the guide at the gate, and group **G-1** has 8 trekkers booked by Trek Co.

| | Platform admin | Site lead | Operator | Pilot | Guide | Group leader | Company | Authority |
|---|---|---|---|---|---|---|---|---|
| **First time** (once) | [A1–A3](#part-1-first-time-get-the-station-and-the-site-ready) | [A4–A8](#part-1-first-time-get-the-station-and-the-site-ready) | [A9](#a9-the-team-gets-ready) | [A9](#a9-the-team-gets-ready) | [A9](#a9-the-team-gets-ready) | — | [A9](#a9-the-team-gets-ready) | [A9](#a9-the-team-gets-ready) |
| **Second time** (first trek day) | — | B1, B2, B12 | B3, B6, B9–B11 | B7, B8 | B4, B5, B10 | B4 | B1, B12 | B12 |
| **Every time after** | [C](#part-3-every-time-after-forever) | [C](#part-3-every-time-after-forever) | [C](#part-3-every-time-after-forever) | [C](#part-3-every-time-after-forever) | [C](#part-3-every-time-after-forever) | [C](#part-3-every-time-after-forever) | [C](#part-3-every-time-after-forever) | [C](#part-3-every-time-after-forever) |

---

## Part 1. First time: get the station and the site ready

### A1. Install the station
*Who: the person setting up. Where: the station computer.* The steps are in
[deploy/field-station/README.md](../../deploy/field-station/README.md). If the station was used for testing, clear
it with `trekker-station reset-data` (type `DELETE`; a backup is made first).
**Meanwhile:** nobody else can do anything yet.

### A2. The first admin logs in
*Who: platform admin. Where: `https://<station>/admin.html`.* Create the first login on the station computer with
`trekker-station first-admin`, then log in. Risky changes ask for the 6-digit code from the authenticator app.

![Login](img/all-01-login.jpg)
![The code check](img/all-02-confirm-code.jpg)

### A3. Add the site and the people
*Who: platform admin.* **Add site**, then each person with their role. A new password is shown **once**: hand it
over face to face. Guides get a **PIN** instead.

![Sites](img/admin-01-sites.jpg)
![Add a person](img/admin-02-add-person.jpg)
![The password is shown once](img/admin-03-login-shown-once.jpg)
![Give a role](img/admin-04-give-role.jpg)
![Trekking companies](img/admin-05-companies.jpg)

**Meanwhile:** each person can now log in, but the site is not live and has no map yet.
More: [Platform admin guide](roles/platform-admin.md).

### A4. Draw the trail
*Who: Asha (site lead). Where: dashboard → Map → Edit the map.* Import the GPX or KML track, split it into zones,
add the entry, exit and checkpoints, then **Check and publish**.

![A draft is started](img/lead-02-map-draft.jpg)
![Import the route](img/lead-03-import-route.jpg)
![What is missing](img/lead-04-what-is-missing.jpg)
![Zones, points and checkpoints](img/lead-05-zones-points-checkpoints.jpg)
![Published](img/lead-05b-published.jpg)

**Meanwhile:** until it is published, nobody else sees the draft. After publishing, the operator's map, the
pilot's zones and the guide's checkpoints all use this version.

### A5. Offline map and drone
*Who: Asha.* **Make the offline map** (needs internet once). **Drones → Add a drone** with the weather limits from
its manual.

![Offline map](img/lead-09-offline-map.jpg)
![Drones](img/lead-10-drones.jpg)

**Meanwhile:** the pilot can now choose this drone on their phone.

### A6. Set up the gate phone
*Who: Asha, with Manju holding the phone. Where: dashboard → Setup → Checkpoint phones.* Press **Set up**; Manju
scans the QR code with the gate phone's camera.

![The QR code for a gate phone](img/lead-06-checkpoint-phone-qr.jpg)
![On the gate phone](img/guide-00-device-code.jpg)

**Meanwhile:** the gate phone appears in Asha's list of checkpoint phones.

### A7. Wildlife, agencies and reference pictures
*Who: Asha. Where: Setup.* Add the forest range office, police and hospital with phone numbers, and the site's
dangerous wildlife.

![Dangerous wildlife](img/lead-07-wildlife.jpg)
![Outside agencies](img/lead-08-outside-agency.jpg)

**Meanwhile:** the operator's incident steps now include these numbers.

### A8. The site goes live
*Who: the platform admin, when Asha says it's ready.* **Make the site live** in `/admin.html`.

### A9. The team gets ready
*Who: everyone with a phone or tablet, once.* Open `http://<station>/station-ca.crt` and install the certificate
([how](README.md#before-anyone-starts)). Then each person logs in once and sets up their authenticator:

| Who | Where | What they see first |
|---|---|---|
| Ravi (operator) | dashboard `/` | ![Overview](img/op-01-overview.jpg) |
| Kiran (pilot) | phone `/pilot.html` | ![Pilot login](img/pilot-01-login.jpg) |
| Manju (guide) | gate phone `/checkpoint.html` | ![Guide login](img/guide-01-login.jpg) |
| Trek Co | `/company.html` | ![Company page](img/company-01-bookings.jpg) |
| Forest department | `/authority.html` | ![Authority page](img/authority-01-desktop.jpg) |

---

## Part 2. Second time: the first trek day, everyone together

### B1. The day before: bookings and the plan
*Who: Trek Co, or Asha.* Bookings come from Trek Co's booking system, from **Upload bookings (CSV)** on the company
page, or from Asha's **Setup → Import bookings (CSV)**. Asha plans the trek and puts the team **on duty**.

![Import bookings](img/lead-13-import-bookings.jpg)
![Plan from the trail list](img/lead-11-plan-from-trail-list.jpg)
![Schedule a trek](img/lead-12-schedule-trek.jpg)
![On duty now](img/lead-14-on-duty.jpg)
![Trek readiness](img/lead-15-trek-readiness.jpg)

**Meanwhile:** Trek Co sees G-1 as **Booked**. Manju's day list will show G-1 tomorrow.

### B2. Morning: the station's health
*Who: Asha and Ravi.* Ravi logs in, takes over the shift and checks **Station health**.

![Take over the shift](img/op-00-shift-take-over.jpg)
![Station health](img/op-00b-station-health.jpg)

**Meanwhile:** if the status line is red, everyone uses the paper pack and radio until it's green.

### B3. Check the group in
*Who: Manju. Where: the gate phone.* Log in with name and PIN, choose G-1, count 8 people and scan their wristbands.
If 9 turn up, Asha approves the extra person with her PIN on Manju's phone.

![The day list](img/guide-02-day-list.jpg)
![Choose the booking](img/guide-03-choose-booking.jpg)
![A supervisor approves](img/guide-04-supervisor-approves.jpg)
![Check in](img/guide-05-check-in.jpg)

**Meanwhile:**
- Ravi's **Overview** shows G-1 on the trail.
- Trek Co's page changes G-1 to **Checked in**.
- The forest department's count goes up by 8 (no names).

### B4. The group leader shares the position
*Who: G-1's leader. Where: their own phone, `/tracker.html`.* Enter the wristband code and press **Start sharing**.

![Wristband code](img/leader-01-wristband-code.jpg)
![Sharing](img/leader-02-sharing.jpg)

**Meanwhile:** G-1's dot moves on Ravi's map.
More: [Group leader guide](roles/group-leader.md).

### B5. Checkpoints along the trail
*Who: a guide at a checkpoint.* Scan the wristbands as the group passes. Without signal, scans wait and send later.

![Scan at a checkpoint](img/guide-06-scan-at-checkpoint.jpg)
![Waiting to send](img/guide-07-waiting-to-send.jpg)

**Meanwhile:** Ravi's map and Trek Co's page show G-1's last checkpoint.

### B6. An alert, and an incident
*Who: Ravi.* "G-1 late at Stream crossing". **Acknowledge**, radio the guide. If nobody answers, **Escalate**: an
incident opens with a radio script, the last position and the next step.

![Alerts](img/op-02-alert-acknowledge.jpg)
![Escalate](img/op-03-alert-escalate.jpg)
![Radio script](img/op-04-incident-radio-script.jpg)
![Next step](img/op-05-incident-next-step.jpg)
![SMS](img/op-06-incident-sms.jpg)

**Meanwhile:**
- Asha sees the incident on her Overview.
- Kiran gets the zone to fly to (B7).
- Trek Co and the forest department see an **incident notice** for G-1 after it opens.

### B7. A drone patrol
*Who: Kiran. Where: phone, `/pilot.html`.* Choose the drone, enter the weather and the battery, and press **Start
patrol**. The station refuses if the weather is outside the drone's limits. Stream from DJI Fly, fly to **Next
check**, press **Start scan**, then **Scan done**.

![Start form](img/pilot-02-start-form.jpg)
![Weather refused](img/pilot-03-weather-refused.jpg)
![Forecast and plan](img/pilot-04-forecast-and-plan.jpg)
![Next check](img/pilot-05-next-check.jpg)
![Scanning](img/pilot-06-scanning.jpg)
![How much was covered](img/pilot-07-how-much-covered.jpg)
![Scan result](img/pilot-08-scan-result.jpg)

**Meanwhile:** Ravi watches the live video and the count on **Drones**.

![Drones, live](img/op-15-drones-live.jpg)

### B8. The station looks again
*Who: the station, by itself, within a minute or two.* It re-reads the recording of the scan more carefully. The
verdict appears on the **Review** page: **Can move on**, **Check again**, **Go there**, or **No recording**.

![Second-look verdicts](img/op-17-second-look-verdicts.jpg)

**Meanwhile:** if it says **Check again** or **Go there**, Ravi radios Kiran. Kiran sees nothing new on the pilot
page; the instruction comes by radio.

### B9. A person checks what the AI found
*Who: Ravi (or Asha). Where: Review.* Answer each close-up: **Person**, **Not a person** or **Can't tell**.

![Review](img/op-16-review-answer.jpg)
![Was the detection right?](img/op-19-was-detection-right.jpg)

**Meanwhile:** **Not a person** removes it from the count at once, on every screen.

### B10. Landing, turn-backs and the exit
- *Kiran:* **Landed: end patrol**, then upload the footage.
  ![Landed](img/pilot-09-landed.jpg)
  ![End patrol](img/pilot-10-end-patrol.jpg)
- *Manju:* if a group splits or turns back, record it; Ravi or Asha approves the turn-back.
  ![Split](img/guide-08-split.jpg)
  ![Turn back](img/guide-10-turn-back.jpg)
  ![Approve the turn-back](img/op-14-approve-turn-back.jpg)
- *Manju at the exit:* scan all 8 wristbands out.
  ![Check out](img/guide-12-check-out.jpg)

**Meanwhile:** G-1's leader's phone stops sharing; Trek Co sees **Finished**.

### B11. Close the trek and hand over
*Who: Ravi (or Asha).* **Close trek** works only when nobody is left on the trail; otherwise it says who is still
out. Then close the incident and hand over the shift.

![Close blocked](img/op-20-close-trek-blocked.jpg)
![Resolve the incident](img/op-08-incident-resolve.jpg)
![Hand over](img/op-07-incident-handover.jpg)

### B12. Reports
*Who: Asha, Trek Co, the forest department.* The day's summary is ready.

![Reports](img/op-21-reports.jpg)
![Authority on a phone](img/authority-01-phone.jpg)
![Evidence exports](img/lead-20-evidence-exports.jpg)

**Meanwhile:** Trek Co sees only its own groups. The forest department sees counts and incidents: no names, no video.
Evidence exports need Asha's approval, and every step is logged.

---

## Part 3. Every time after (forever)

The same day repeats with fewer steps:

| When | Platform admin | Site lead | Operator | Pilot | Guide | Company | Authority |
|---|---|---|---|---|---|---|---|
| Day before | — | Plan treks, on duty | — | — | — | Add bookings | — |
| Morning | — | Check readiness | Take over shift, health | Weather and battery | Log in, day list | — | — |
| On the trail | — | Approve exceptions | Alerts, incidents | Patrols when asked | Check in, checkpoints | Watch progress | Watch counts |
| After a scan | — | Review if needed | Review, answer the AI | Land, upload | — | — | — |
| Evening | — | Close, reports | Close, hand over | — | Check out | Incident notices | Reports, exports |
| Now and then | New people, roles, PINs; Disable leavers | Map changes, new phones, drones | — | — | — | Ask admin for staff logins | Ask for evidence |

**Every night, by itself:** the station backs up the database and pictures. Old pictures, recordings and GPS
positions are deleted after the site's retention periods.

**Support:** if our support team needs access, they ask on your station and Asha approves it
([Other roles](roles/other-roles.md)).

![Support request](img/support-01-request.jpg)
![Approve support](img/lead-21-support-approve.jpg)

---

## If something goes wrong

| What you see | Who | What to do |
|---|---|---|
| Red status line: "System down. Use the paper pack and radio." | Everyone | Switch to paper and radio. Tell the site lead. The station restarts by itself after a power cut |
| "Video stopped arriving" | Pilot | Check the phone's connection to the station Wi-Fi; restart streaming in DJI Fly |
| Second look says "No recording" | Operator | Rely on the live view; check the video was arriving during the scan |
| "The connection is not private" | Anyone on a phone | Install the certificate ([how](README.md#before-anyone-starts)) |
| "N waiting to send" | Guide | Nothing to do: it sends when it has signal |
| Forgot the PIN or password | Anyone | The platform admin presses **New PIN** or **New password and code** |

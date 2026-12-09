# Operator guide

**You:** the person in the control room watching the whole trail. You act on alerts, run incidents, and check the
AI's findings during drone patrols.
**Where:** a laptop on the station's Wi-Fi, at `https://<station>/` (the dashboard). A second screen helps during
drone patrols.
**You need:** your login from the platform admin, the authenticator app, a radio, and the printed paper pack.

[All guides](../README.md) · [Everyone together](../TOGETHER.md)

---

## First time (once)

1. Open the dashboard and log in with your username and password.
   ![Login](../img/all-01-login.jpg)
2. **Click anywhere on the page once.** Browsers keep sounds off until you do; alerts need sound.
3. Learn the **Overview**. Everything important is on one screen:
   - **top:** the status line (is the station healthy?) and a red banner if alerts are waiting;
   - **numbers:** people on the trail, open alerts, open incidents;
   - **map:** the trail, the zones (coloured by status), groups and drone sightings;
   - **right:** the alerts needing attention, and the drone in the air with its video.

   ![The Overview](../img/op-01-overview.jpg)
4. Learn the menu on the left: Alerts, Incidents, Treks, Camps, Drones, **Review**, Shift, Reports.
5. Read the paper pack once, so you know where things are if the station goes down.

---

## Second time: your first shift, step by step

### Start of shift

1. **Shift → take over the shift.** Read what the last operator handed over.
   ![Take over the shift](../img/op-00-shift-take-over.jpg)
2. Check **Station health**: every row should say it's working.
   ![Station health](../img/op-00b-station-health.jpg)
3. Go back to the **Overview** and keep it open.

### When an alert comes

You hear a sound and see a red banner. Each alert says **who, where and why**, e.g. "G-1 is 7 min late at Stream
crossing".

4. **Acknowledge** it, so others know you have it. The sound stops.
   ![Acknowledge an alert](../img/op-02-alert-acknowledge.jpg)
5. Radio the guide or the group. If it was nothing (they were resting), **Dismiss** it with a reason.
6. If it needs action, press **Escalate**. An incident opens.
   ![Escalate](../img/op-03-alert-escalate.jpg)

### Running an incident

7. The incident shows a **radio script** with the landmark and exact coordinates. Read it out on the radio, then press
   **I have read this out**. **Full-screen briefing** shows it large for the ground team.
   ![Radio script](../img/op-04-incident-radio-script.jpg)
8. **Next step** says what to do now. Press it as each step happens (e.g. **Mark: Team on the way**). Every step is
   timed.
   ![Next step](../img/op-05-incident-next-step.jpg)
9. **Tell people:** tick who gets an SMS and press **Queue SMS**. It waits for signal and sends by itself. Press
   **Cancel waiting SMS** if it's no longer needed.
   ![Send SMS](../img/op-06-incident-sms.jpg)
10. **Hand over** to an outside agency (forest office, police) when they take charge: choose the agency and press
    **Record handover**.
    ![Handover](../img/op-07-incident-handover.jpg)
11. When everyone is safe, press **Resolved**.
    ![Resolved](../img/op-08-incident-resolve.jpg)

### When a group turns back

12. If a guide turns trekkers back with no escort, an alert asks you to approve. Press **Approve turn back**, then tell
    the guide by radio.
    ![Approve a turn back](../img/op-14-approve-turn-back.jpg)

### During a drone patrol

13. **Drones** shows the live video with the AI's boxes:
    - **solid boxes** are confirmed people;
    - **thin white boxes** are still being checked. Don't count them yet.

    ![Live patrol](../img/op-15-drones-live.jpg)
14. Open **Review** (on a second screen if you can). Under **Check what the AI found**, answer each close-up:
    - **Person**: it's a person.
    - **Not a person**: it's a rock, a bag, a shadow. It is removed from the count straight away.
    - **Can't tell**: if unsure, press this. A wrong "Not a person" removes a real person from the count.

    ![Answer the AI's findings](../img/op-16-review-answer.jpg)
15. **Second look:** after each zone scan, the station looks again at the recording, more carefully, and gives a
    verdict within a minute or two:
    - **Go there** (red): a possible person lying down, seen twice. **Radio the pilot at once.**
    - **Check again** (amber): fewer people than expected, or the live view and second look disagree. Ask the pilot to
      fly the zone again, lower and slower.
    - **Can move on** (green): the drone can go on.
    - **No recording**: rely on the live view.

    ![Second look verdicts (example)](../img/op-17-second-look-verdicts.jpg)
    Press **Look again at the last 3 min** whenever you want another look.

    **Places to look at:** when the AI saw something like a person but wasn't sure, the look says
    "N places to look at". Press **Replay and look**, then **Show** on each place: the video jumps there at half
    speed with an orange box. Look at the box **and the rest of the picture**; people under trees are easy for a
    person to miss and easier for the AI to miss. If you see someone, press **Person here**: it raises an alert for
    the control room. If not, press **Nobody there**. "Moving" means the shape moved against the ground around it.
    **Another model agrees** means a slower, more careful model also thinks it is a person: those places come first.

    ![Look for people on the replay](../img/op-17b-search-replay.jpg)

    After **Person here**, **drag a box around the person** on the picture and press **Save: person here**. The box
    teaches the next model what it missed. In a hurry? **Save without a box**: the alert still goes out.

    ![Draw a box around the person](../img/op-17c-draw-a-box.jpg)

    **The drone's own recordings.** When the pilot uploads the drone's 4K recording after landing, it appears on
    Review under **The drone's own recordings** once it has been searched (that takes several minutes). Press
    **Replay and look**: the same half-speed replay, places and buttons as above, with more detail. If the video
    won't play, open the dashboard in Safari on the Mac (the drone recorded H.265).
16. On **Alerts**, drone alerts ask **"Was the drone detection right?"**. Answer **Right** or **Wrong**; it teaches
    the next model.
    ![Was the detection right?](../img/op-19-was-detection-right.jpg)
17. **Bad weather:** on the Overview, choose the reason and press **Set no-fly**. Zones then show "No drone check" and
    rely on GPS and checkpoints. Press **Allow flying again** when it clears.
    ![No-fly](../img/op-09-no-fly.jpg)

### Multi-day treks

18. **Camps** shows each camp's kit, the plan with roll calls, and messages from camps by radio or satellite.
    ![Camps](../img/op-13-camps.jpg)

### End of shift

19. **Treks → Close trek** once everyone is out. It refuses while anyone is still on the trail, and says who.
    ![Close trek refused](../img/op-20-close-trek-blocked.jpg)
20. **Shift → hand over** with notes for the next operator.

---

## Every time after (forever)

**Each shift:** take over → check station health → Overview open → acknowledge every alert → Review during patrols →
close treks → hand over.

**Each day:** **Reports** has the daily summary.
![Reports](../img/op-21-reports.jpg)

**Habits that keep people safe:**
- Acknowledge every alert, even ones you think are nothing.
- Never leave an incident without a next step.
- Don't trust a thin white box until it turns solid, or the second look agrees.
- If the status line goes red, switch to paper and radio straight away.

## When something goes wrong

| What you see | What to do |
|---|---|
| No sound for alerts | Click once on the page; check the laptop's volume |
| Red status line "System down" | Paper pack and radio; tell the site lead |
| "Video stopped arriving" | Radio the pilot; their phone may have lost the station's Wi-Fi |
| Second look says "No recording" | Rely on the live view and your own eyes on the video |

## How your work connects to others

- **Guides'** scans and check-ins make the alerts you see ([Guide guide](guide.md)).
- **The pilot** flies where the station says; you tell them what the second look found ([Pilot guide](pilot.md)).
- **Your answers** on Review correct the counts now, and help the site lead test better models later.
- **The site lead** approves what you can't: extra trekkers, evidence exports.

# Guide guide (checkpoint phone)

**You:** the guide at the gate or on the trail. You check groups in and out, give wristbands, and scan them at
checkpoints. The station uses your scans to know where everyone is.
**Where:** the gate phone, at `https://<station>/checkpoint.html`. **It works without signal:** it keeps your work and
sends it when it can.
**You need:** your guide name and PIN (from the platform admin), the gate phone, wristbands, and a radio.

The screens are in **English, ಕನ್ನಡ and हिन्दी**: use **Language** at the top.

[All guides](../README.md) · [Everyone together](../TOGETHER.md)

---

## First time (once)

1. **The site lead sets up the phone.** They show a QR code on the dashboard; you open the phone's camera, point it at
   the code and open the link. (Or type the **device code** they give you, and press **Save**.)
   ![Typing the device code](../img/guide-00-device-code.jpg)
2. Log in with your **guide name** and **PIN**.
   ![Guide login](../img/guide-01-login.jpg)
3. Choose your language if you like.
   ![ಕನ್ನಡ](../img/guide-11-language-kn.jpg) ![हिन्दी](../img/guide-11-language-hi.jpg)
4. Learn the tabs: **Check in**, **Scan**, **Roll call**, **Check out**, **Turn back**, **Split or join**, **New
   wristband**.

---

## Second time: your first trek day, step by step

### Morning

1. Log in. Wait for **"Day list loaded"** and **"Everything sent"**.
   ![Day list loaded](../img/guide-02-day-list.jpg)

### Check a group in (at the entry)

2. **Check in:** choose the **trek** and the **booking**.
   ![Choose the booking](../img/guide-03-choose-booking.jpg)
3. Count the people standing in front of you. **More than booked?** The phone asks for a supervisor: the site lead types
   their name and PIN on your phone and presses **Approve**.
   ![A supervisor approves](../img/guide-04-supervisor-approves.jpg)
4. Give each person a wristband and **scan** it (or use **Fill empty with new codes** and write the codes on blank
   bands). Add the group's GPS tracker if it has one. Press **Check in N people**.
   ![Check in](../img/guide-05-check-in.jpg)

### On the trail (at a checkpoint)

5. **Scan:** choose the trek and the checkpoint. Scan each wristband as the group passes, then press **Record scan**.
   ![Scan at a checkpoint](../img/guide-06-scan-at-checkpoint.jpg)
6. **No signal?** Keep going. The phone shows **"N waiting to send"** and sends by itself later, then shows
   **"Everything sent"**.
   ![Waiting to send](../img/guide-07-waiting-to-send.jpg)

### When plans change

7. **Group splits** (slower walkers): **Split or join** → choose the group, tick who goes, give a reason, press
   **Split off N people**. They become a new group. When they meet again: **Groups are joining** → **Join groups**.
   ![Split a group](../img/guide-08-split.jpg)
8. **Someone turns back** (tired, unwell): **Turn back** → choose the group, tick who, choose the reason, press
   **Turn back N people**. With no escort, the control room must approve; wait for their radio call.
   ![Turn back](../img/guide-10-turn-back.jpg)
9. **Lost wristband:** **New wristband** tab. The new one works, and the old one stops working.
10. **Multi-day treks, at a camp:** **Roll call** → arriving or leaving, the camp and the group, untick anyone not
    here, then press **Record**. Anyone missing raises an alert.
    ![Roll call](../img/guide-09-roll-call.jpg)

### At the exit

11. **Check out:** choose the trek and the exit point, scan each wristband, and press **Check out this person**. Their
    wristband stops working, and the group's sharing stops.
    ![Check out](../img/guide-12-check-out.jpg)

---

## Every time after (forever)

**Every day:** log in → day list loaded → check in at the entry → scan at checkpoints → check out at the exit →
"Everything sent" before you log out.

**Habits:**
- Scan **every** person at **every** checkpoint. A missed scan can look like a missing person.
- Never check in more people than you can count in front of you.
- Before leaving signal for a long time, make sure it says "Everything sent".
- Keep the phone charged; carry a power bank.

## When something goes wrong

| What you see | What to do |
|---|---|
| "1 not accepted (wristband not recognised)" | Check the band; scan again or type its code; give a new wristband if needed |
| "N waiting to send" for a long time | Normal without signal; it sends by itself. Press **Send now** when you have signal |
| The phone was lost | Tell the site lead at once; they revoke it |
| You forgot your PIN | The platform admin makes a new one |

## How your work connects to others

- **Your check-ins** tell the station who should be on the trail; **your scans** say where they are. Late or missing
  scans become the operator's alerts ([Operator guide](operator.md)).
- **The pilot** is told how many people to expect in each zone from your check-ins ([Pilot guide](pilot.md)).
- **The group leader** shares the group's position from their own phone after you check them in
  ([Group leader guide](group-leader.md)).

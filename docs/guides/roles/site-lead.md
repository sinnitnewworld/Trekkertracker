# Site lead guide

**You:** the person in charge of one trail site. You set it up, plan each day, approve exceptions, and can do
everything an operator does.
**Where:** a laptop on the station's Wi-Fi, at `https://<station>/` (the dashboard).
**You need:** your login from the platform admin, the authenticator app on your phone, and a GPX or KML file of the
trail (recorded with a phone GPS app, or drawn in Google Earth).

[All guides](../README.md) · [Everyone together](../TOGETHER.md) · Also read: [Operator guide](operator.md)

---

## First time: set up the site (once, before the season)

Allow about two hours. Changes to the map stay in a **draft** until you publish them, so you can stop at any time.

### 1. Log in

Open the dashboard and log in with your username and password. The first risky change asks for the 6-digit code
from your authenticator app.

![Login](../img/all-01-login.jpg)
![The code check](../img/all-02-confirm-code.jpg)

The **Overview** opens. Its top line shows the station's health; requests waiting for you (for example a support
request) appear as banners.

![The site lead's Overview](../img/lead-01-overview.jpg)

### 2. Draw the trail

**Map → Edit the map.** A draft starts; nothing on the trail changes until you publish.

![A draft is started](../img/lead-02-map-draft.jpg)

Under **Add a route**, type the route's name, choose your **track file** (GPX, KML or GeoJSON), and press
**Import route**.

![Import the route](../img/lead-03-import-route.jpg)

Press **Check and publish** at any time. It lists what is still missing, in plain words, and publishes nothing until
everything is there.

![What is still missing](../img/lead-04-what-is-missing.jpg)

On the route:
1. **Split into zones.** The station cuts the route into zones; these are what the drone checks and what the map colours.
2. **Add a point** for each **Entry** and **Exit** (choose the kind, type a name like "Forest gate", press
   **Add point**).
3. **Add a checkpoint** for each place guides scan wristbands, with the **minutes after the start** a group
   should reach it. Late groups make an alert, so be realistic.

![Zones, points and a checkpoint](../img/lead-05-zones-points-checkpoints.jpg)

Press **Check and publish**. "Version N is published" means treks scheduled from now use this map.

![Published](../img/lead-05b-published.jpg)

### 3. Make the offline map (needs internet once)

On the Map page, **Offline map → Make the offline map**. The station downloads roads, rivers, villages and hill
shading for your area once. After that the detailed map works with no internet.

![Offline map](../img/lead-09-offline-map.jpg)

### 4. Add the drone

**Drones → Add a drone**: its model, registration (not needed for nano drones), and the weather limits from its
manual (wind, temperature, rain). The pilot page refuses take-off outside these limits.

![Add a drone](../img/lead-10-drones.jpg)

### 5. Set up the gate phones

**Setup → Checkpoint phones and tracker gateways.** Choose **Checkpoint phone**, type a name ("Gate phone 1") and
press **Set up**. A QR code appears **once**. Open the phone's camera, point it at the code and open the link:
the phone is set up. Then press **Done**.

![A checkpoint phone's QR code](../img/lead-06-checkpoint-phone-qr.jpg)

(Or on the station computer: `trekker-station add-phone "Gate phone 1"`.) A lost phone: **Revoke (lost or broken)**
on its row stops it working at once.

### 6. The site's lists

On **Setup**:
- **Dangerous wildlife**: the animals to warn about on this trail. Press **Save list**.
  ![Wildlife list](../img/lead-07-wildlife.jpg)
- **Outside agencies**: the forest range office, police and hospital, with phone numbers and radio channels. These
  appear in every incident's handover list.
  ![Add an outside agency](../img/lead-08-outside-agency.jpg)
- **Zone reference pictures**: one photo of each zone helps pilots recognise it.

### 7. Ask the platform admin to make the site live

Once the map is published and the drone is added, tell the platform admin. They press **Make the site live**.

---

## Second time: your first trek day, step by step

### The day before

1. **Treks → Plan a trek from the trail list.** Pick the **organiser** and the **trail**, the **group size** and
   **start time**, and link it to your published route. Press **Schedule trek**.
   ![Plan a trek from the trail list](../img/lead-11-plan-from-trail-list.jpg)
   For your own route without a catalogue entry, use **Schedule a trek** instead.
   ![Schedule a trek](../img/lead-12-schedule-trek.jpg)
2. **Bookings** arrive from companies' booking systems by themselves. To add a spreadsheet of bookings: **Setup →
   Import bookings (CSV)**, choose the company and file, press **Check file**. It shows problems row by row and
   changes nothing. Then press **Import**.
   ![Import bookings](../img/lead-13-import-bookings.jpg)

### In the morning

3. **Setup → On duty now:** choose each person and their duty (operator, pilot, guide, backup) and press
   **Put on duty**. The people on duty receive SMS pages for missed alerts.
   ![On duty now](../img/lead-14-on-duty.jpg)
4. **Treks:** each trek has a **Ready to start?** list showing only what's still to do. Press **Print paper pack**
   and give it to the control room. It holds the radio channels, spare wristband codes and everything needed if
   the station goes down.
   ![Readiness and paper pack](../img/lead-15-trek-readiness.jpg)

### During the day

5. Do what the operator does ([Operator guide](operator.md)). Keep **Review** open while a drone flies.
   ![Review page](../img/lead-16-review-recordings.jpg)
6. **Approvals only you can give:**
   - **More people than booked at the gate:** the guide's phone asks for a supervisor. Type your name and PIN on
     their phone.
   - **Evidence exports:** **Reports → Evidence exports**. Read why it's wanted, then approve or refuse. Every step
     is logged.
     ![Evidence exports](../img/lead-20-evidence-exports.jpg)
   - **Support access:** if our support team asks, a banner appears. **Setup → Support access → Approve** gives
     read-only access for a set time; everyone at the site sees an amber banner while it lasts. Press **End now**
     when they are done.
     ![Support access](../img/lead-21-support-approve.jpg)

### In the evening

7. Every trek must be **closed** (Treks → Close trek). It refuses while anyone is still on the trail, and says who.
8. Make sure the operator has handed over the shift (**Shift**).

---

## Every time after (forever)

**Every trek day:** Plan treks (day before) → On duty → Readiness and paper pack → Approvals → Close treks.

**Every week:**
- **Setup → Detection feedback:** how often the AI was right, by kind of detection. If one kind is often wrong, tell
  us.
  ![Detection feedback](../img/lead-22-detection-feedback.jpg)
- Check that backups are being made: on the station computer, `trekker-station status`.

**When the trail changes** (a landslide, a new checkpoint): **Map → Edit the map**, change it, **Check and publish**.
Treks already scheduled keep the old version; new ones use the new one.

**Each season:**
- Check the drone's registration and weather limits.
- Revoke phones you no longer use.
- Ask the platform admin to disable logins of people who left.
- Optionally, test a better AI model on your own team's answers (station computer):
  ```
  trekker-station admin labels export --out /var/lib/trekker/data/labels-<date>
  trekker-station admin model compare --labels /var/lib/trekker/data/labels-<date> --candidate dfine-m
  ```
  It says plainly which is better. Nothing changes until you install a model yourself
  (`trekker-station model install <name>`).

**Updating the station:** only when no trek is running. It backs up first. `trekker-station update <folder>`.

## When something goes wrong

| What you see | What to do |
|---|---|
| Red status line "System down" | Paper pack and radio. On the station: `trekker-station status`, then `trekker-station restart` |
| "Check and publish" lists problems | Fix each line; nothing is published until all are fixed |
| A gate phone is lost | Setup → Revoke (lost or broken), then set up a new one |
| A trek won't close | It lists who is still out; find them, or record what happened in an incident |

## How your work connects to others

- Your **published map** is what the guides' checkpoints, the operator's alerts and the pilot's zones all use.
- Your **duty roster** decides who gets SMS pages.
- Your **PIN** approves the guide's exceptions at the gate ([Guide guide](guide.md)).
- Your **drone limits** decide when the pilot may fly ([Pilot guide](pilot.md)).

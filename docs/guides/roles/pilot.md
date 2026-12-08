# Pilot guide

**You:** the person flying the drone. The station tells you which zone to check, how high, and for how long, and
counts who it sees.
**Where:** a phone on the station's Wi-Fi, at `https://<station>/pilot.html`, next to the drone's controller.
**You need:** your login, the drone and charged batteries, DJI Fly (or a relay app) on the controller or phone, and
the drone's certificate if it is micro class or bigger.

[All guides](../README.md) · [Everyone together](../TOGETHER.md)

---

## First time (once)

1. Install the station's certificate on your phone (see [Before anyone starts](../README.md#before-anyone-starts)).
2. Open `/pilot.html` and log in with your username and password.
   ![Pilot login](../img/pilot-01-login.jpg)
3. Ask the site lead to check the drone is added on the dashboard, with the weather limits from its manual.
4. In DJI Fly, find **Transmission → Live Streaming Platforms → RTMP**. You'll type the station's short address
   there each patrol (or once, if DJI Fly remembers it).
5. Ask the site lead for the **zone reference pictures**, and walk or fly the trail once to learn the zones.

---

## Second time: your first patrol, step by step

### Before take-off

1. **Start a patrol.** Choose the drone.
   ![Start a patrol](../img/pilot-02-start-form.jpg)
2. **Weather:** the site's forecast shows if one is set up; otherwise enter the wind and temperature you see. If the
   weather is outside the drone's limits, the page refuses and says why. Don't fly.
   ![Refused: wind too strong](../img/pilot-03-weather-refused.jpg)
3. **Battery:** enter the level. **This flight** shows how long you can fly, and which zones this battery covers.
   ![Forecast and flight plan](../img/pilot-04-forecast-and-plan.jpg)
4. **Video to the station:** choose **Stream from DJI Fly or a relay app** and press **Start patrol**. The page shows
   a **short address**. In DJI Fly: Transmission → Live Streaming Platforms → RTMP, then type the short address, or
   scan the QR code. Wait for **"Video is arriving."**

### In the air

5. **Next check** shows the zone to scan: its height, camera angle, how long to scan, how many people are expected,
   and the direction and distance from you.
   ![Next check](../img/pilot-05-next-check.jpg)
6. Fly to the point. Press **Start scan** and fly over the zone for the time shown. (Already somewhere else? **I'm
   elsewhere: scan here**. Can't reach it? **Skip zone**.)
7. When the time is up, press **Scan done**.
   ![Scanning](../img/pilot-06-scanning.jpg)
8. Say how much of the zone you covered: **The whole zone**, or less if trees or wind got in the way.
   ![How much did you cover?](../img/pilot-07-how-much-covered.jpg)
9. Read the result:
   - **"Found 8 of 8 expected"**: go to the next check.
   - **Fewer than expected**: the page says what to do. Usually fly the zone again, lower and slower.
   - **What the AI sees** shows the boxes. Thin white boxes are still being checked.

   ![Scan result](../img/pilot-08-scan-result.jpg)
10. **Possible person lying down:**
    - **"Seen once, not confirmed. Have a look."** Look at your video and fly closer if you can.
    - **"Seen in two looks, with a person there. The control room has been alerted."** Fly there and look.
11. **The control room may call you on the radio.** A minute or two after each scan, the station looks again at the
    recording more carefully. If it says **Go there** or **Check again**, the operator tells you. Do what they say.
12. **Search:** if someone is away from their group, the page shows a search with rings to fly. Press **Found them**
    when you see them, or **Not here, keep searching**.
13. **Battery swap:** enter the new level under **Battery**, so the plan stays right.

### After landing

14. Press **Landed: end patrol**, then **End patrol**. The stream address stops working.
    ![Landed](../img/pilot-09-landed.jpg)
    ![End patrol](../img/pilot-10-end-patrol.jpg)
15. **Upload footage after landing:** choose the video and its **.SRT** file together (same name). The .SRT gives
    exact positions for everything the drone saw.

---

## Every time after (forever)

**Every patrol:** weather and battery → Start patrol → stream → Next check → Start scan → Scan done → coverage →
result → next zone → land → end patrol → upload footage.

**Habits:**
- Fly high enough that a person looks at least 15–20 pixels tall; smaller people are missed. If the station says
  "lower and slower", believe it.
- Never fly when the page refuses the weather.
- Keep the phone on the station's Wi-Fi; if "Video stopped arriving" shows, restart streaming in DJI Fly.
- The **night rule** stops patrols after dark unless the site has permission.

**Each season:** check the drone's registration and certificate dates on the Drones page; update the battery and
weather limits if you change drones.

## When something goes wrong

| What you see | What to do |
|---|---|
| "Wind … is above the … limit" | Don't fly. Tell the control room |
| "Video stopped arriving" | Check Wi-Fi; restart the stream in DJI Fly; the AI boxes come back when video does |
| "No telemetry: sightings get an approximate position" | Normal for a live stream. Upload the .SRT after landing for exact positions |
| You can't reach a zone | **Skip zone**; the control room sees it as not checked |

## How your work connects to others

- **The operator** sees your video and the AI's boxes live, and the second look after each scan
  ([Operator guide](operator.md)).
- **Expected people** come from the guides' check-ins and scans ([Guide guide](guide.md)).
- **The site lead** sets the drone's limits and the zones you fly ([Site lead guide](site-lead.md)).

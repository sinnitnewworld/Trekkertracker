# 12. Test drones: Potensic Atom 2 and DJI Avata 360

Decisions: PRD D62–D65 (D63 updated: off-the-shelf relay apps, no custom app). Requirements: TRD §10.9 (T-TD-*). Replaces the earlier DJI Mini 3 reference rig.

The product stays drone-agnostic (D5). These two drones are what the pilot and all Phase 1 testing are built and tested against, so every Phase 1 feature must work with them.

**Facts below come from public product pages, manuals and reviews (December 2026). Rows marked *verify* must be confirmed on the actual devices before build step 6 (TQ4, TQ8).**

---

## 12.1 The two drones at a glance

| | **Potensic Atom 2** | **DJI Avata 360** |
|---|---|---|
| Type | Small camera drone with a 3-axis gimbal | FPV drone with a 360° camera (also a single-lens mode) |
| Weight | 249 g | 455 g |
| Flight time (maker's figure) | up to 32 min | up to 23 min |
| Camera | 1/2-inch sensor, 48 MP stills, up to 8K video (per retailers) | 360°: 8K/60 fps HDR, 120 MP stills (the 8K is spread over the whole sphere, so detail in any one direction is far lower than 8K suggests); single-lens: 4K/60 fps |
| Live video to the pilot | 1080p/30 fps over PixSync 4.0 to the **Potensic Eve** app on a phone (via cable to the controller) | 1080p/60 fps over O4+ to goggles or the RC 2 screen controller (**DJI Fly**) |
| Built-in live streaming (RTMP) | **None found** | **Yes**, from DJI Fly: the transmission view only, not the 360° picture |
| Location data with video | **None found** in video files. Flight logs with a GPS track are viewable in the Eve app; export *to verify* | `.SRT` subtitle file with GPS latitude/longitude, altitude and camera-angle fields (enable "Video Subtitles" in DJI Fly). Field accuracy *to verify*, especially altitude |
| Recording format | Standard video files | 360° as DJI `.OSV` plus a low-resolution `.LRF` proxy; single-lens as video files. `.OSV` handling *to verify* (TQ8) |
| Developer kit (SDK) | **None found** | **Not supported** by the DJI Mobile SDK |
| Thermal camera | No | No |
| Rain protection | No IP rating found: treat as not rain-proof | No IP rating found: treat as not rain-proof |
| Regulatory class in India (as generally understood; confirm with DGCA before the pilot) | **Nano** (≤ 250 g): lighter registration and pilot-certificate requirements | **Micro** (250 g–2 kg): needs registration (UIN) and, for commercial use, a remote pilot certificate |
| Flying style | Normal line-of-sight flying with the phone screen | **FPV with goggles:** the pilot can't see the drone directly, so a **visual observer** stands beside the pilot to keep line of sight. With the RC 2 screen, normal line-of-sight flying. |

---

## 12.2 Capability profiles (TRD §6.1 format)

```json
{
  "model": "Potensic Atom 2",
  "tier": 1,
  "video_in": ["relay_app", "upload"],
  "relay_mask": "potensic_eve",
  "telemetry": "none",
  "telemetry_fields": [],
  "placement": "instruction_anchored",
  "camera": "perspective",
  "thermal": false, "sdk_control": false, "waypoints": false,
  "max_flight_min": 32,
  "category_in": "nano",
  "limits": { "rain": "none", "max_wind_ms": "verify from manual", "min_temp_c": "verify", "max_temp_c": "verify" }
}
```

```json
{
  "model": "DJI Avata 360",
  "tier": 2,
  "video_in": ["rtmp", "relay_app", "upload"],
  "relay_mask": "dji_fly",
  "live_view": "transmission_view_only",
  "telemetry": "srt_file",
  "telemetry_fields": ["lat", "lon", "alt_rel", "alt_abs", "gimbal"],
  "placement": "georeferenced",
  "camera": "360",
  "single_lens_mode": true,
  "thermal": false, "sdk_control": false, "waypoints": false,
  "max_flight_min": 23,
  "category_in": "micro",
  "fpv_goggles_need_observer": true,
  "limits": { "rain": "none", "max_wind_ms": "verify from manual", "min_temp_c": "verify", "max_temp_c": "verify" }
}
```

The weather limits stay "verify" until they are copied from each drone's user manual. Until then the patrol weather check (T-WX-1) uses conservative defaults: no rain, wind below 8 m/s, 0–40 °C.

---

## 12.3 How video gets to the field station (D63)

We use **existing relay apps**. Trekker Tracker doesn't ship its own phone app in Phase 1. The field station accepts any standard stream (RTMP, RTSP or SRT), so whatever relay app works best with each drone app can be used.

```mermaid
flowchart LR
  subgraph AT2["Potensic Atom 2"]
    A1["Drone"] -->|"PixSync 4.0"| A2["Controller + phone<br/>Potensic Eve app"]
    A2 -->|"screen broadcast"| A3["Relay app on the same phone<br/>(approved list)"]
  end
  subgraph AV["DJI Avata 360"]
    V1["Drone"] -->|"O4+"| V2["RC 2 or goggles<br/>DJI Fly"]
  end
  subgraph LAP["Option: via a laptop or iPad"]
    M1["Screen mirroring<br/>(AirPlay, Miracast, USB)"] --> M2["OBS or the field<br/>station's window capture"]
  end
  A3 -->|"RTMP / SRT over site Wi-Fi"| MTX["Field station media server<br/>+ crop mask per drone app"]
  V2 -->|"RTMP from DJI Fly<br/>(flying view)"| MTX
  A2 -.-> M1
  V2 -.-> M1
  M2 -.-> MTX
  A2 -.->|"after landing: video files"| UP["Upload"]
  V2 -.->|"after landing: .OSV 360 + .SRT"| UP
  UP --> FS["Field station<br/>periodic analysis"]
```

| Path | Atom 2 | Avata 360 |
|---|---|---|
| **Live (first choice)** | A **screen-broadcast relay app** on the phone running Potensic Eve, streaming RTMP or SRT to the patrol's stream address; or the phone **cabled to the laptop** (iPhone: macOS screen capture over USB; Android: scrcpy over USB) | **HDMI out → USB capture card → laptop** (confirmed available). The laptop captures the card and feeds the field station; no internet, no app in between. |
| **Live (backup)** | Mirror the phone to a laptop or iPad and forward with OBS, or let the field station capture the mirrored window directly | RTMP from DJI Fly (flying view), or the relay options used for the Atom 2 |
| **After landing** | Video files uploaded from the drone's card or the phone | `.OSV` 360° file + `.SRT` uploaded; the 360° file is analysed in full (D65) |
| **Location of detections** | **Instruction-anchored, coarse** (§12.4) | **Georeferenced** from `.SRT` on uploads. Live: instruction-anchored like the Atom 2's; uploads later refine them. |

**What the field station adds, so no custom app is needed:**
- **Crop mask per drone app** (`relay_mask`): blanks out the drone app's on-screen buttons, numbers and maps before analysis, so the AI doesn't read them as objects. Masks are kept for Potensic Eve and DJI Fly, and can be added for others.
- **Stream key per patrol**: the dashboard shows the patrol's stream address (and a QR code to scan into the relay app). The key stops working when the patrol ends.
- **Window capture input**: when the drone feed is mirrored onto the field station laptop itself, the station can read that window directly, with no extra app.

**Approved relay apps.** A relay app is approved for use only after testing (check V2) that it:
1. streams to a **local address** on the site Wi-Fi with no cloud account or cloud relay (privacy, D12; offline, D9);
2. works with the Eve app or DJI Fly (some apps may block screen capture);
3. adds acceptable delay and keeps 1080p;
4. has a licence that allows business use.

Candidates to test include screen-broadcast apps such as Larix Broadcaster, PRISM Live Studio and Streamlabs, and mirroring options such as AirPlay to a Mac or iPad, Miracast, and scrcpy for Android over USB, with OBS (free) on the laptop. The approved list is kept in site settings.

**If no relay app works well enough** with a drone app, a custom Trekker Tracker relay app is the fallback. It's not part of the Phase 1 build.

---

## 12.4 Instruction-anchored placement (drones without location data)

Without telemetry, detections can't be placed on the map exactly. The planner already tells the pilot where to fly, for example: "Zone 4, hover at this point, 40 m, camera −60°". When the drone is in position, someone presses **Start scan**: the pilot on the **pilot web page** (any phone, tablet or laptop), a helper standing beside the pilot, or the operator on the dashboard when the pilot radios "on station". The system then assumes the drone is at that point, height and angle, and places detections with a **wide error radius** (`geo_quality = coarse`, TRD T-GEO-2).

- Counts and zone checks work normally.
- Off-route and restricted-area alerts fire only when a detection is clearly outside even with the wide radius, which avoids false alarms.
- The operator sees "Approximate position" on these detections.
- If the drone isn't at the instructed point, **I'm elsewhere** lets the pilot or operator tag the zone by hand (Tier 1 behaviour, T-DRN-2).
- For an FPV pilot wearing goggles, the visual observer (who already stands beside the pilot) presses Start scan.

---

## 12.5 360° video (Avata 360, D65)

```mermaid
flowchart LR
  OSV[".OSV 360 recording"] --> CONV["Convert to<br/>equirectangular frames<br/>(TQ8)"]
  CONV --> VC["Cut into 6–8 virtual<br/>camera views per frame"]
  VC --> DET["Person detector<br/>(same model as live)"]
  DET --> TRK["Track across views<br/>and frames"]
  SRT[".SRT telemetry"] --> GEO
  TRK --> GEO["Georeference each view's<br/>ray using drone attitude"]
  GEO --> OBS["Observations<br/>+ zone checks"]
```

| Rule | Detail |
|---|---|
| Live | Only the transmission view streams (DJI limitation), so live AI runs on that normal view, like any other drone. |
| After landing | The 360° recording is analysed as **extra coverage near the drone**. It does **not** check every direction: an 8K frame spread over a full sphere has few pixels in any one direction, so people more than a short distance away are too small to detect, and trees, ridges and terrain block the view. Each zone's coverage counts only the part that was in line of sight **and** within the effective detection range. That range will be measured on real footage (V5); as a rough expectation, a standing person may only be detectable within a few tens of metres. |
| How | Each 360° frame is cut into several ordinary "virtual camera" views. The standard person detector runs on each, so no special 360° model is needed. Detections are merged across views and frames by the tracker. |
| Time stamps | Zone checks from a 360° upload use the **capture time** from the `.SRT`, not the upload time (E-VID-3). |
| Format | `.OSV` is DJI's own 360° format. Converting it to standard frames (with DJI's desktop software, or directly if the container allows) is open item **TQ8**. Until it's solved, the Avata 360 is flown in **single-lens mode** for patrols, and its recordings are analysed like any perspective video. |
| Privacy | 360° footage shows more of the surroundings, so it follows the same evidence rules (D23, D60): only clips around alerts are kept beyond the raw-video period. |

---

## 12.6 What changes in the product because of these drones

| Area | Before (Mini 3 plan) | Now |
|---|---|---|
| Phase 1 phone app | DJI SDK "Pilot Companion" (Phase 1b) | **No custom app.** Off-the-shelf relay apps for live video, and the pilot web page for instructions and Start scan (D63). The Pilot Companion and autonomous waypoint missions move to Phase 2 (D64). |
| Tiers exercised in Phase 1 | 1–3 | **1 (Atom 2) and 2 (Avata 360)**, plus 360° video |
| Telemetry rate | 5 Hz from the SDK | `.SRT` lines (roughly once per frame or second, *verify*) on uploads; none live |
| Patrol planning | Battery from SDK telemetry | Flight time from the profile (32 / 23 min), shortened in cold (T-WX-2); the pilot enters the battery level at start (no live battery feed) |
| Night | Thermal recommended | Neither drone has thermal: aerial checks at night are always "No drone check (night)" (T-MD-9) |
| Rain | — | Neither drone is rain-proof: any rain blocks patrols (T-WX-1) |
| Regulation | Mini 3 is nano | Atom 2 nano; **Avata 360 micro**: needs registration (UIN) and a remote pilot certificate; **FPV goggle flying needs a visual observer** |
| AI evaluation | Mini 3 footage | Footage from **both** drones at the pilot site, including Avata 360 single-lens and 360° footage (T-AI-7) |
| Lens | Mini 3 standard lens | Per-drone lens profile (field of view and distortion) for georeferencing; Avata single-lens footage is wide-angle and needs undistortion |

---

## 12.7 To verify on the real devices (before build step 6)

| # | Check | Drone | Affects |
|---|---|---|---|
| V1 | Avata 360 live feed via **HDMI capture card** into the laptop: resolution and frame rate, whether the drone app's on-screen indicators appear in the HDMI picture (crop mask needed?), and the delay. DJI Fly RTMP as backup | Avata 360 | Live path (TQ4) |
| V2 | Which off-the-shelf relay apps can capture the Eve app (and DJI Fly as backup) without being blocked, stream to a local address with no cloud, and their delay and quality; result = the approved relay list | Both | Live path (TQ4) |
| V3 | Whether Eve flight logs can be exported (format, GPS rate) | Atom 2 | Could upgrade the Atom 2 to Tier 2 for uploads |
| V4 | `.SRT` fields, rate and accuracy (especially altitude and camera angle) | Avata 360 | Georeferencing quality |
| V5 | `.OSV` conversion to standard frames, and the **effective person-detection range** in 360° and single-lens footage at typical patrol heights | Avata 360 | 360° analysis (TQ8), coverage rules |
| V6 | Wind, temperature limits and any water resistance from both manuals | Both | Weather limits (T-WX-1) |
| V7 | Whether Potensic offers a developer kit on request | Atom 2 | Possible future Tier 3 |

### Sources
- [DJI Fly livestream guide (DJI Support)](https://support.dji.com/help/content?customId=en-us03400006727&spaceId=34&re=US&lang=en&documentType=artical&paperDocType=paper)
- [DJI Avata 360 announcement coverage (DroneLife)](https://dronelife.com/2026/03/26/new-dji-avata-360-brings-8k-360-degree-fpv-flying-to-creators/) · [CineD](https://www.cined.com/dji-avata-360-drone-introduced-8k60-360-video-and-o4-transmission/) · [heliguy review](https://www.heliguy.com/blogs/posts/dji-avata-360-review/)
- [Avata 360 SRT telemetry (open-source parser thread)](https://mavicpilots.com/threads/open-source-srt-telemetry-tool-needs-sample-files-from-new-dji-models-mini-5-pro-mavic-4-pro-neo-flip-avata-360.156404/) · [DJI SRT formats](https://callmarcus.github.io/dji-drone-metadata-embedder/SRT_FORMATS/)
- [Potensic ATOM 2 user manual](https://www.bhphotovideo.com/lit_files/1206814.pdf) · [Potensic ATOM 2 FAQ](https://www.potensic.com/atom-2-faq.html) · [Potensic Eve app](https://apps.apple.com/zm/app/potensic-eve/id6478535830)
- DJI Mobile SDK product compatibility list (as cited in the original discovery conversation)

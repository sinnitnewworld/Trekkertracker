# Trekker Tracker — Use-case scenarios review

| | |
|---|---|
| **Date** | 2 December 2026 |
| **Purpose** | Check the current design (PRD v0.3, TRD v0.2, architecture, APIs) against the full range of real treks, before making further changes |
| **Status** | All gaps decided on 2 Dec 2026 as PRD D40–D60 (see section 0), except 12 (international), which is out of scope under D50. |

## 0. Decisions made

| Gap | Decision | PRD | TRD |
|---|---|---|---|
| 1 Shared trail sections | Zones are drawn per site and shared by routes; expected people per zone add up across routes and companies | D40 | T-SITE-1 |
| 2a People who aren't our trekkers | Each site is a closed or open trail | D41 | T-SITE-2 |
| 2b Villages, shrines, stalls | Populated areas: not counted, no person alerts | D42 | T-SITE-3 |
| 2c Staff with groups | Anonymous group members with a role and wristband; counted, not billed | D43 | T-SITE-4 |
| 2d Animals | One fixed list of dangerous wildlife; all other animals ignored | D44 | T-SITE-5 |
| 3a What companies see | Per-company view in Phase 1, own bookings only | D45 | T-SITE-6 |
| 3b Incident notice to companies | Short notice after escalation, no evidence | D46 | T-SITE-7 |
| 4 Route shapes | Several entry and exit points, optional turnaround | D47 | T-SITE-8 |
| 5a Walk-ins and permit systems | On-site registration as a normal flow; import adapters per site | D48 | T-SITE-9 |
| 5b Who pays without a company | Set per site contract | D49 | T-SITE-10 |
| 6 Sites without drones | **Out of scope for now:** only sites with drone permission are taken on; no site types | D50 | T-SITE-12 |
| (clarification) Group codes | System-generated and unique per trek | — | T-SITE-11 |

| 7 Multi-day, camps, several control points | Stages and camps, roll calls, base + camp kits | D54, D55 | T-MD-1–6, 9, 10 |
| 8 Remote links | Radio, LoRa, satellite messenger per camp (amends D16 for camps) | D56 | T-MD-7, 8 |
| 9 Crowd mode | Not now | D53 | — |
| 10 Weather and power | Drone limits + live forecast when online; power decided per site | D57, D58 | T-WX-1–4, T-PWR-1 |
| 11 Outside rescue agencies | Contacts per site, handover summary, record of who was told | D59 | T-RES-1–3 |
| 13 Minors | Yes/no flag, partner consent confirmation, shortest retention | D60 | T-MIN-1, 2 |
| S29 Turning back | Turn back with escort; unwell or injured raises an alert | D51, D52 | T-TB-1–5 |

Because of D50, these scenarios are out of scope for now: S37 (drones not allowed), and the GPS-first parts of border areas, US national parks, Nepal and most international parks. Section 5 (site types) is not adopted.

Status used throughout:
- ✅ **Covered:** the current design handles it.
- 🟡 **Partly:** the design mostly handles it, but a rule or detail is missing.
- 🔴 **Gap:** the design doesn't handle it yet.

Regional facts (permits, regulations, crowd sizes) are typical patterns as generally reported. They change often and must be checked before entering each market.

---

## 1. What actually varies between treks

These are the things that change from one trek to another and affect the product:

| Dimension | Range |
|---|---|
| **Duration** | 3-hour day hike → 2-week expedition with camps |
| **Scale** | 1 solo trekker → tens of thousands of pilgrims a day |
| **Who is on the trail** | Only our registered trekkers → mixed with locals, porters, vendors, pilgrims, other companies' groups, independent trekkers |
| **Route shape** | Out-and-back · loop · one-way traverse (ends elsewhere) · routes that share sections · multiple exits |
| **Vegetation** | Open grassland and alpine → dense rainforest canopy where a drone sees nothing below |
| **Altitude and weather** | Sea level to 5,000 m+ · monsoon rain · fog · snow · strong wind · −20 °C |
| **Time of day** | Daytime · night treks · pre-dawn summit pushes |
| **Connectivity** | Patchy 4G → no signal for days |
| **Power at the control point** | Grid power → generator → solar only |
| **Drone rules** | Allowed with permission · restricted near borders, airports and military areas · banned in some parks and countries |
| **Booking source** | Trekking company platforms · government permit portals · walk-ins with no booking at all · pilgrim RFID registration |
| **Animals** | None · wildlife (elephant, leopard, bear) · pack animals (mules, ponies, yaks) · stray dogs following groups |
| **Rescue system** | Own ground team · forest staff · State/National Disaster Response Force · ITBP/Army · helicopter · foreign mountain rescue |
| **Law and locale** | India (DPDP Act, DGCA rules) · EU (GDPR, EASA) · US (FAA, park rules) · Nepal · different languages, units, time zones |

---

## 2. Regional profiles

| Region | Typical treks | What dominates | Drone usefulness | Best-fit mode (section 5) |
|---|---|---|---|---|
| **South India: Western Ghats** (Karnataka, Kerala, Tamil Nadu) | Kumara Parvatha, Kudremukh, Tadiandamol, Netravati, Chembra, Meesapulimala | Day treks, forest-department online booking with daily caps, weekend crowds, monsoon closures, dense canopy in shola forests and open grassland on ridges, elephants and gaur, mist, leeches | **Good on open grassland ridges, poor under forest canopy** | Full (ridges) + GPS-first (forest sections) |
| **South India: pilgrim treks** | Sabarimala, MM Hills, Tirumala footpath | Very large crowds, night walking, leopard and elephant risk, temple and police administration | Crowd density yes, individual tracking no | Crowd |
| **West India: Sahyadri** (Maharashtra) | Harishchandragad, Kalsubai, Rajmachi, fort treks | Monsoon weekend surges from Mumbai and Pune, very large single-company groups, night treks to see sunrise, slippery rock, waterfalls and stream crossings, cliffs | Good in open areas, rain often grounds consumer drones | Full / GPS-first in heavy rain |
| **North India: lower Himalaya** (Himachal, Uttarakhand) | Triund, Kedarkantha, Har Ki Dun, Valley of Flowers | Mostly 1–5 days, winter snow treks, camps, mules carrying loads, stray dogs following groups, shared trail sections between routes | Good in open terrain, battery loss in cold | Full + Expedition (multi-day) |
| **North India: mass pilgrimage** | Kedarnath, Vaishno Devi, Hemkund Sahib, Amarnath | Tens of thousands a day, government registration (Char Dham registration, RFID cards on some yatras), ponies, palanquins and porters, helicopter shuttles nearby, heavy security | Crowd density yes, flying near helicopter routes restricted | Crowd |
| **High Himalaya** (Ladakh, Sikkim, Uttarakhand, Himachal high passes) | Roopkund, Goechala, Pin Parvati, Chadar (frozen river), Stok region | Multi-day, altitude sickness, early turnarounds, pre-dawn summits, extreme cold and wind, no signal for days, camp-to-camp, helicopter evacuation | Limited range (line of sight), wind and cold limits, border restrictions | Expedition |
| **Border and protected areas** (Ladakh, Arunachal, Sikkim, parts of J&K) | Many high-altitude and North-east treks | Inner Line / Protected Area permits, army presence, drone flying usually not allowed near international borders | **Often none** | GPS-first |
| **North-east** (Meghalaya, Nagaland, Manipur, Arunachal) | Dzükou Valley, Nongriat root bridges, Sandakphu, Tawang area | Very heavy rain, steep stairs, community-managed trails with village entry fees and **no booking platform**, local guides, landslides, many local languages | Rain and canopy limit flying | GPS-first, walk-in registration |
| **Nepal** | Everest Base Camp, Annapurna Circuit, Langtang | Multi-week, teahouse-to-teahouse, trekking permits, licensed guides required for foreign trekkers in many areas, helicopter rescue with insurance, drone permits hard to get | Usually none | Expedition (GPS-first) |
| **Europe** (Alps, Pyrenees, Dolomites) | Tour du Mont Blanc, hut-to-hut routes | Cross-border routes, mountain rescue services, GDPR, EASA drone rules and protected areas | Restricted, permission-based | GPS-first / Full where allowed |
| **North America** | US national parks, Canadian parks | Drones generally banned in US national parks, strong privacy expectations, imperial units | **None in national parks** | GPS-first |
| **Africa and South America** | Kilimanjaro, Inca Trail, Torres del Paine | Fixed daily permit caps that include porters, large porter teams (often several porters per trekker), park authorities | Permission-based | Expedition / GPS-first |
| **Oceania** | New Zealand Great Walks, Australian alpine parks | Hut bookings via park authority, strict drone permits, search and rescue with AI drones already in use | Permission-based | GPS-first / Full |

**What this shows:** the current design assumes a **day trek in India where drones are allowed, with one control point**. That fits the Western Ghats ridges, Sahyadri and lower-Himalaya day treks well. Pilgrimage routes, multi-day Himalayan treks, border areas, the North-east and most international markets need things the design doesn't have yet.

---

## 3. Scenario catalogue

Statuses below are as found in the review, before the decisions in section 0. See section 0 for how each gap was resolved.

### 3.1 Groups and bookings

| # | Scenario | Status | Current handling / what's missing |
|---|---|---|---|
| S1 | Two or more trekking companies on the same trek at the same time | 🟡 | Data model supports it (shared trek, separate registrations, per-company billing and APIs). Missing: who sees what on the shared dashboard; company not told about its own incidents; group codes must be system-generated and unique; drone counts must compare zone totals across groups. |
| S2 | Independent trekkers who booked directly with the forest department, not through a company | 🟡 | Possible if the forest department is an operator account sending bookings. Not stated. Billing model (per trekker, paid by the company, D17) doesn't fit when no company exists. |
| S3 | Walk-ins with no booking at all (community trails, North-east villages, small forts) | 🔴 | Provisional registration (D38) exists only as an offline fallback. These sites need on-site registration as the **normal** flow, plus a way to bill it. |
| S4 | Government permit or pilgrim registration systems (forest portals, Char Dham registration, yatra RFID cards, Nepal permits) | 🔴 | Booking API assumes partners push to us. Government systems rarely will. Needs import or read-only integrations, and possibly reading existing RFID cards instead of issuing wristbands. |
| S5 | Solo trekker (group of one) | ✅ | A group of size 1. Overdue and stationary rules work the same. |
| S6 | Very large single group (100–300 people, corporate or college) | 🟡 | Model works. Check-in throughput at one phone is the bottleneck; needs several check-in devices working in parallel (supported) and batch QR printing (supported). Visual counting of large clusters is unreliable (E-AI-3). |
| S7 | Guides, porters, cooks and mule handlers travelling with the group | 🔴 | Bookings count trekkers only. Staff aren't counted, so the drone always sees "more than expected" and a missing porter is never noticed. Needs a staff count per group (still anonymous). |
| S8 | Minors (school groups) | 🟡 | No personal data is stored. But video of children may need parental consent under DPDP and similar laws. Needs a consent rule per booking and possibly stricter evidence retention. |
| S9 | Booking changes on the day (people swap, extra people, no-shows) | ✅ | Supervisor override (D28), no-shows not billed, counts from check-in. |
| S10 | Trekker joins a different group on the trail (friends meet) | 🟡 | Group split (D29) exists, merge exists in the API. Moving one trekker between groups of different companies isn't defined. |

### 3.2 Routes and geography

| # | Scenario | Status | Current handling / what's missing |
|---|---|---|---|
| S11 | Out-and-back route (same path up and down) | 🟡 | Corridor works. Checkpoints are scanned twice; the expected-presence engine assumes one direction. Needs a "turnaround point" in the route model. |
| S12 | Loop route | ✅ | Ordered checkpoints and zones. |
| S13 | One-way traverse ending at a different trailhead | 🔴 | Check-out assumes the starting base. Needs multiple exits per route, each with check-out. |
| S14 | Two different routes sharing a section of trail (e.g. a short and a long trek on the same ridge) | 🔴 | Zones belong to one route. A drone check of the shared section counts people from both routes, and each route's numbers look wrong. **Zones should be site-level geography that several routes pass through, with expected presence added up across routes.** |
| S15 | Several entry points to the same trail | 🔴 | Same as S13: base check-in assumed to be one place. |
| S16 | Dense canopy where drones can't see people | 🟡 | GPS and scans still work. Zones under canopy should be marked "not visible from the air" so they never turn amber for missing drone checks and the planner skips them. Not defined. |
| S17 | Stream crossings, waterfalls, cliffs, frozen river | 🟡 | Hazard areas exist on the map. No rule for "group must cross here, alert if stationary at a crossing", and no hazard state that changes with weather (e.g. a stream in flood). |
| S18 | Landslide or trail blocked mid-trek | 🟡 | Obstruction detection (A10, P1) and manual alerts. No way to close a zone, reroute groups or tell trekkers to turn back. |
| S19 | Villages, farms, shrines, tea stalls along the trail | 🔴 | Locals there trigger off-route and count alerts. Needs "populated area" polygons where detections are ignored for counts and off-route. |

### 3.3 Time, duration and weather

| # | Scenario | Status | Current handling / what's missing |
|---|---|---|---|
| S20 | Multi-day trek with overnight camps | 🔴 | Treks are modelled as one day. Overnight at camp looks like "stationary for 12 hours". Needs multi-day treks with planned camp stops (allowed areas with overnight dwell), and daily roll calls at camp. |
| S21 | Trek spread over a long distance (beyond drone range from one control point) | 🔴 | One field station per site assumed. Long or multi-day routes need **several control points** along the route, or a **portable kit** that moves with the groups, with handover between them. |
| S22 | Night trek or pre-dawn summit push | 🟡 | Thermal drones (P1) help. With RGB-only drones, aerial checks at night should be marked unreliable automatically, not left to fail (E-AI-4 defines the warning, not the switch). |
| S23 | Monsoon rain, fog, strong wind, extreme cold | 🟡 | Site no-fly flag (D34) and battery warnings. Missing: weather limits per drone (most consumer drones aren't rain-proof and lose battery fast below freezing), seasonal closures in the site calendar. |
| S24 | Trek runs late into the night (lost group, slow group) | ✅ | Treks keyed by ID, not date (E-TIM-1). |
| S25 | Season closures and permit quotas | 🟡 | Not modelled. Needs a site calendar (closed dates, daily caps), mainly so bookings are refused early. |

### 3.4 People and animals on the trail

| # | Scenario | Status | Current handling / what's missing |
|---|---|---|---|
| S26 | Locals, vendors, shepherds, forest staff, pilgrims not on our list | 🔴 | The drone counts everyone. "More people than expected" is already not an alert (D36 only flags fewer), but off-route and stationary alerts will fire on them. Needs a site setting: **closed trail** (only registered people expected) vs **open trail** (many others; rely more on GPS and scans for our people, use the drone for crowding, hazards and searches). |
| S27 | Pack animals (mules, ponies, yaks) and stray dogs following groups | 🔴 | Wildlife detection (A8) would alert on them, or people detection may confuse riders. Needs per-site animal classes: "expected, ignore" vs "alert". |
| S28 | Dangerous wildlife (elephant, leopard, bear) near the trail | 🟡 | A8 (P1). Alert targets need to be per site, and should include which groups are nearby and moving towards the animal. |
| S29 | Trekker turns back early with a guide (altitude sickness, injury, fatigue) | 🟡 | Group split (D29) covers it. Missing: an "early exit" status so the person isn't overdue for the rest of the route. |
| S30 | Helicopter or mule evacuation | 🟡 | Incident can be resolved with a note. Missing: "evacuated" as a trekker outcome, and flying our drone near helicopter operations must be stopped (no-fly flag, but not linked). |
| S31 | Mass pilgrimage crowds (thousands an hour) | 🔴 | Per-person check-in and wristbands don't scale; individual tracking from the air is unreliable in dense crowds. Needs a **crowd mode**: counts at gates, density per zone, flow rates, and stampede-risk alerts, built on existing pilgrim registration. Pricing per trekker doesn't fit either. |
| S32 | Elderly or disabled pilgrims on ponies, palanquins or carried | ✅ | Expected presence uses each group's own pace. |

### 3.5 Connectivity, power and hardware

| # | Scenario | Status | Current handling / what's missing |
|---|---|---|---|
| S33 | No mobile signal at all for days | 🟡 | Offline-first design works. But D16 excluded satellite communication, and in the high Himalaya, Nepal and remote North-east, satellite messengers are often the **only** way to get positions and SOS out. D16 should be reconsidered for remote sites. |
| S34 | Control point without grid power | 🔴 | Not addressed. Power budget matters: a GPU laptop draws far more than an edge AI box, so it affects O3. Needs a solar and battery spec per kit. |
| S35 | Wearables with no mobile network | 🟡 | Device adapter is generic (D25). The device choice (O2) should favour LoRa or satellite trackers for remote sites, and mobile-network trackers only where there's signal. |
| S36 | Radio dead zones in deep valleys | 🟡 | Radio is the main alert channel (D16). Repeaters and radio coverage aren't in the site setup checklist. |

### 3.6 Rules, law and locale

| # | Scenario | Status | Current handling / what's missing |
|---|---|---|---|
| S37 | Drone flying not allowed at all (border red zones, US parks, many countries) | 🟡 | L3 "no aerial" exists, but as a failure state. Needs a **GPS-first site type** where no drone is normal: no red "no aerial" banner, no drone panels, and pricing that reflects it. |
| S38 | Rescue handled by outside agencies (forest staff, disaster response forces, police, army, foreign mountain rescue) | 🟡 | Escalation goes to our ground team only. Needs per-site escalation contacts for outside agencies, still triggered by a human, and an incident hand-over summary. |
| S39 | Operating outside India | 🔴 | Hosting is India-only (D20); GDPR and other laws; drone rules per country; currency; units (imperial in the US); emergency numbers; local languages. Needs a per-country profile and regional hosting. |
| S40 | Languages: Kannada, Malayalam, Tamil, Telugu, Marathi, Hindi, Nepali, Khasi, Nagamese, plus English and international languages | 🟡 | UI text is ready for translation, and Noto fonts cover most scripts. Radio scripts and SMS templates need translating per site; some North-east languages use Latin script, others need checking. |
| S41 | Authorities want their own view (forest department control room) | 🟡 | Phase 2 roles. Ties to S1 visibility. |

---

## 4. What the current design already gets right for every region

- **Offline first:** a site keeps working with no internet for any length of time.
- **No personal data:** fits strict privacy laws everywhere, and makes international expansion easier.
- **Drone-agnostic, with drones optional:** the same software works with any drone, or none.
- **A human decides every escalation:** acceptable to authorities everywhere.
- **Edge cases already handled:** degraded modes, backups, provisional bookings, group splits, allowed areas.

---

## 5. Suggested idea: four site types

Most gaps cluster into four ways of operating. Instead of one design that tries to fit everything, each site could be set up as one of these. **This is a recommendation for discussion, not a decision.**

| Site type | For | Main signals | Drone role | Check-in |
|---|---|---|---|---|
| **Day trek (current design)** | Western Ghats, Sahyadri, lower-Himalaya day treks | Drone + scans + GPS | Regular patrols | Wristband per person |
| **GPS-first** | Border areas, US/EU parks, canopy-heavy North-east, Nepal | GPS trackers + scans | None, or search only | Wristband + tracker per person or group |
| **Expedition** | Multi-day Himalaya, Nepal, Kilimanjaro | GPS/satellite trackers + camp roll calls | From camps where allowed | Per person, with camp check-ins |
| **Crowd** | Sabarimala, Vaishno Devi, Kedarnath, Amarnath | Gate counts + drone density | Crowd density, hazards | Use existing pilgrim registration; no individual tracking |

---

## 6. Gaps to decide, in priority order

| Priority | Gap | Scenarios | Recommendation | Needs your decision? |
|---|---|---|---|---|
| **1** | Shared trail sections: zones should be site-level, shared by routes, with expected presence added up across routes and companies | S1, S14 | Change the data model now, before any code is written | Yes |
| **2** | People who aren't our trekkers: open vs closed trails, populated areas, staff counts per group, animals to ignore | S7, S19, S26, S27 | Add an open/closed trail setting, "populated area" polygons, staff counts, per-site animal classes | Yes |
| **3** | Company visibility and incident notice (from the previous question) | S1, S41 | Companies get their own updates and reports only in Phase 1; send a details-free incident notice after escalation | Yes |
| **4** | Routes with several exits, one-way traverses, out-and-back turnarounds | S11, S13, S15 | Add exits and turnaround points to the route model | Yes |
| **5** | Walk-in sites and government permit systems | S2, S3, S4 | On-site registration as a normal flow; import from permit portals; pricing for non-company trekkers | Yes |
| **6** | Site types (section 5), especially GPS-first as a normal mode | S16, S37 | Adopt the site types; mark zones "not visible from the air" | Yes |
| **7** | Multi-day treks and multiple control points | S20, S21, S29 | Plan for Phase 1b/2: multi-day treks, camps, roll calls, several stations per site, early exits | Yes (phase) |
| **8** | Remote communication: satellite trackers and messengers | S33, S35 | Revisit D16 for remote sites; steer O2 towards LoRa/satellite-capable trackers | Yes |
| **9** | Crowd mode for mass pilgrimages | S31 | A separate product mode, likely Phase 2, priced as a government contract | Yes (phase) |
| **10** | Weather and power | S23, S25, S34 | Per-drone weather limits, site calendar, power spec per kit | Mostly design detail |
| **11** | Outside rescue agencies | S30, S38 | Per-site escalation contacts and a hand-over summary | Yes |
| **12** | International | S39, S40 | Country profiles and regional hosting; decide target countries first | Yes (phase) |
| **13** | Minors | S8 | Consent flag per booking, stricter retention for groups with minors | Yes |

Items 1–6 are now decided (section 0). They affected the data model and had to be settled before build step 1. Items 7–13 can be scheduled into later phases without blocking the start of the build, as long as the data model leaves room for them.

# Consistency check — 2 December 2026

A full cross-check of every document and the UI library against the latest decisions (D1–D61).

## What was checked

| Area | How |
|---|---|
| PRD, TRD, architecture (docs 01–11), data flows, API specs, scenarios review, design system and `packages/ui` | Read against each decision from D28 onwards, looking for places that still describe the old behaviour |
| Every cited ID: decisions (D), product requirements (F-), technical requirements (T-), edge cases (E-), data flows (DF-), decision records (ADR-) | Automated: each reference must exist where it's defined |
| Links between documents | Automated: every relative link must point to an existing file |
| Diagrams | All 39 Mermaid diagrams rendered in a browser |
| Booking API | OpenAPI 3.1 validation |
| UI library | Build, type check, contrast check of every colour pair in both themes, all previews rendered in both themes |
| Published design system vs the repository | File-by-file comparison |

## Result

| Item | Count | Status |
|---|---|---|
| Decisions | 61 (D1–D61) | All referenced IDs exist |
| Product requirements | 100 | All referenced IDs exist |
| Technical requirements | 149 | All referenced IDs exist |
| Edge cases | 79 | All referenced IDs exist |
| Data flows | 29 (DF-01–DF-29) | All referenced IDs exist |
| Architecture decision records | 21 | All referenced IDs exist |
| Diagrams | 39 | All render |
| Booking API | — | Valid (one cosmetic licence-URL warning) |
| Design system | 22 previews | All render; published copy now matches the repository |

## What was out of sync, and fixed

**PRD**
1. Decision table out of order (D38 listed after D61).
2. Requirement sections numbered 9.8 → 9.10 (no 9.9); renumbered and all TRD references updated.
3. Roadmap (§13) still had role-specific views in Phase 2 and missed everything from D40–D61. Rewritten so Phase 1a = all P0 requirements, 1b = P1, 2 = P2.
4. Build order (§16) predated D40–D61; now points to the TRD build plan.
5. Security line still said "role-ready, one dashboard"; non-goals still said "one dashboard plus a company view". Both updated for D61.
6. Offline architecture (§10) didn't mention camp kits or camp links (D55, D56).
7. D2 now notes it was amended by D45 and D61.

**TRD**
8. Out-of-scope list still excluded satellite entirely; amended for camps (D56).
9. Component list lacked camp kits, the company view and the authority view (C9–C11 added).
10. Data model rows for `user` (single role), `trek` (no multi-day dates), `trek_group` (no direction, exit or system code) and `scan_event` (`base_in`/`base_out` only) predated D43–D61. Updated.
11. A6 overdue rule and T-ID-5 check-out still assumed one base. Updated for entry/exit points and stages.
12. "No drone check" (no-fly, weather, night) had no single defined zone status. Defined as `aerial_unavailable` with a reason.
13. Build plan (§18) predated D40–D61. Rewritten as 12 steps covering everything in Phase 1a.
14. New open item TQ7 (LoRa radios and satellite service), tied to the wearable choice (O2).

**Architecture and APIs**
15. Security doc still said "Phase 1 has one role".
16. Container list (doc 01), single-writer map (doc 02), integration adapters (doc 06), runbooks (doc 07) and seams table (doc 08) lacked camp kits, camp links, weather, roles and agency data.
17. Trekker state diagram (doc 03) had no camp, returning or evacuated states, and still used `base_in`/`base_out`.
18. Data flows (doc 09) still said "base" for check-in/out; added DF-26 to DF-29 (camp link, turn back and roll calls, weather, agency handover). Architecture index updated to DF-01–DF-29.
19. Realtime API lacked turn-back, roll-call, camp-status and weather messages. Sync API didn't explain camp kits. Event catalogue lacked weather, handover, camp and role events.
20. Booking API: the registration response didn't return the minors fields, and the webhook payload couldn't carry incident notices (D46). Both fixed in the OpenAPI file.
21. App API check-out still said `base_out`. API index lacked the company/authority views and trek operations.

**Design system and UI library**
22. `StatusBadge` said "No-fly" for every reason a drone check is impossible. Default is now "No drone check", with the reason ("No-fly", "Weather", "Night") as the label. Republished.
23. Added a mapping of the plain-language UI labels to API and state names (Look again = `reinspect`, Team told = `team_notified`, and so on).

**Scenarios review**
24. Section 3 statuses are now marked "as found before the decisions", pointing to section 0.

## Known gaps (not out of sync, but not designed yet)

| Gap | Why it matters | Suggested handling |
|---|---|---|
| Forest canopy zones (scenario S16) | Zones under dense canopy can't be checked from the air even at permitted sites; today they would turn amber "Check overdue" | Add `aerial_unavailable` reason `canopy` for zones the site lead marks as hidden from the air |
| UI components for the newer screens | The design system covers the operator dashboard, but has no components yet for the company view, authority view, camp status, turn-back and roll-call screens | Design them when those screens are built (build steps 5, 9, 10) |
| Camp kit sizing | Data volumes and disk sizes (architecture doc 2 §2.5) were estimated for a base station only | Size during build step 10 |

## Still open (unchanged)

O1 pilot trail · O2 wearable · O3 field hardware · O5 price and default retention · O6 first booking partners · TQ1 SMS provider · TQ3 cloud provider · TQ4 Mini 3 streaming · TQ6 weather provider · TQ7 camp links.

## Update: test drones changed (D62–D65)

After this check, the Phase 1 test drones were set to the **Potensic Atom 2** and **DJI Avata 360**, replacing the DJI Mini 3 reference rig. All documents were re-aligned (architecture doc 12, TRD §10.9); TQ4 now covers both drones' live paths, and TQ8 (Avata 360 `.OSV` 360° files) was added. The cross-reference check was re-run: 65 decisions, 104 product requirements, 158 technical requirements, 23 decision records; all references resolve, and all 41 diagrams render.

D63 was then revised: live video uses **off-the-shelf relay apps** (no custom app in Phase 1), with Start scan on the pilot web page. All documents were re-aligned again.

Later: D65 corrected (360° footage is extra coverage near the drone, not all directions) and D66 added (delivery in releases R0–R4, then Phase 2).

## Re-check: 4 December 2026 (after D67–D73)

After the build, the QA pass (D67–D71), the offline map pack (D72) and the trail list (D73), every document was checked again against the code.

| Item | Count | Status |
|---|---|---|
| Decisions | 73 (D1–D73) | All referenced IDs exist |
| Product requirements | 106 (F-UI-11 added for D73) | All referenced IDs exist |
| Technical requirements | 162 (T-UI-11 added for D73) | All referenced IDs exist; T-RULE-1 is defined in TRD §7.3 text |
| Architecture decision records | 29 (ADR-029 added for D73) | All referenced IDs exist |
| Links between documents | — | All point to existing files |
| Trail list | 16 organisers, 40 trails, 14 without points | Matches `catalogue/trails.json`; PRD D73, TRD T-UI-11, API docs 02 and 06, architecture docs 2, 6 and 8, record of processing, QA report §4b, traceability and UAT A16 agree |
| Tests | 173 server, 55 browser checks | As in the QA report |

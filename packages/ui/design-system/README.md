Trekker Tracker is a safety command centre for trekking routes. Operators watch a map, live drone video and alerts on a laptop at the trail's control point. Guides use phones and tablets outdoors. Night patrols use the dark theme. The interface has one job: show whether everyone is where they should be, and make the uncertain parts impossible to miss.

## Principles

- **Unknown is never shown as safe.** Use `status-unknown` (dashed) for "not checked yet" and `status-stale` (hatched) for "not confirmed within the patrol interval". Never render either with a solid fill or near `status-clear`.
- **Status is icon + word + colour.** Every status uses `StatusPill`, `SeverityTag` or a `ZoneStrip` cell. Colour alone never carries meaning.
- **One loud colour.** `status-alert` means an open alert, an incident, a restricted-area breach or the Escalate action. Use it for nothing else, including decoration and brand moments.
- **Legibility over density.** Body text is never smaller than `text-small` (13px). Anything read aloud uses `text-script` (20px).
- **Calm by default.** Panels sit on `surface` with `border` hairlines. Colour appears only where state lives.
- **Built for offline.** Fonts are self-hosted files in `fonts/`. Never load fonts, icons or scripts from the internet at runtime.

## Content fundamentals

Write like a calm, experienced control-room operator talking on the radio: short, plain and specific.

- **Voice:** direct and imperative. "Mark as read out", "Re-inspect", "Escalate". Not "Would you like to escalate this alert?"
- **Casing:** sentence case for titles, buttons and messages. Uppercase only through `text-label` (panel bars, pills, table headers).
- **Say what was seen, not what the model thinks.** "Person 82 m outside the corridor, not moving for 11 minutes", not "Anomaly detected".
- **Errors say how to fix it.** "Looks like a name and phone number. Enter the booking reference only." No apologies, no "Oops".
- **Units and formats:**
  - Distance in metres with a space: `82 m`. Kilometres only for route length: `7.4 km`.
  - 24-hour local time: `10:58`. Durations: `11 min`, `2 h 05 min`.
  - Coordinates in decimal degrees: 4 places on screens (`13.2123, 75.2551`), 5 places in radio scripts (`13.21230, 75.25510`).
  - IDs are set in `text-data`: trekker `T-1847`, group `G-12`, zone `Z4`, incident `INC-0412`, drone `DR-01`.
  - Counts as seen / expected: `14 / 16`.
- **No emoji, no exclamation marks, no jokes.** This is a safety tool.
- **People are never named.** The system holds no personal data. Refer to people by group, trekker code or description ("red jacket").

Real copy from the product:

> Possible lost or injured trekker · Zone 3 · 82 m outside the corridor. Group G-12 expected nearby.

> Offline. Everything on site still works · 132 queued · oldest 14 min

> 1 item must be fixed before the trek can start

## Visual foundations

### Colour

| Role | Tokens | Rules |
|---|---|---|
| Ground | `surface`, `surface-raised`, `surface-sunken` | Dashboard on `surface`; panels and cards on `surface-raised`; panel bars, wells and table headers on `surface-sunken`. |
| Text | `ink`, `ink-muted` | Both meet 4.5:1 on all three surfaces in both themes. |
| Lines | `border`, `border-strong` | `border` for hairlines; `border-strong` for anything that must be seen (inputs, secondary buttons, unknown outlines; 3:1). |
| Brand | `brand`, `brand-hover`, `on-brand` | Pine. Primary actions, header bar, selection, links. Never a status. |
| Status | `status-clear`, `-warning`, `-alert`, `-stale`, `-unknown`, `-aerial`, each with `on-…` and `-tint` | Text in a status colour sits on its `-tint` or on `surface-raised`. Text on a solid status fill uses its `on-…` token. |
| Map | `map-trail`, `map-corridor`, `map-restricted`, `map-allowed`, `map-drone` | Map layers only. Outline restricted areas in `status-alert` and allowed areas in `status-clear`. |
| Focus | `focus` | A 2px solid outline, offset 2px, on every interactive element. |

`status-clear` is blue, not green, and every status carries an icon and a word, so the set works for people with red–green colour blindness. Stale is a hatched rose, and no-fly is a striped slate, so neither can be read as clear or as an alert.

### Type

- `display` family (Barlow Semi Condensed): `text-display`, `text-title`, `text-heading`, `text-label`. Condensed signage letterforms fit zone names and labels into narrow panels.
- `body` family (Atkinson Hyperlegible): `text-script`, `text-body`, `text-body-strong`, `text-small`. It was designed for low-vision readers, has a slashed zero, and makes `0`/`O`, `1`/`l`/`I` unmistakable on coordinates and codes.
- `mono` family (JetBrains Mono): `text-data`, `text-data-lg` for coordinates, times, IDs and counts. Always use tabular figures.
- Localisation: Kannada and Hindi need Noto Sans Kannada and Noto Sans Devanagari added to the `body` stack as self-hosted files. The current faces cover Latin only.

### Space, shape, depth

- Spacing is a 4px scale, `space-1` to `space-7`. Dense dashboard panels use `space-3` inside, `space-4` between.
- Radii are small and technical: `radius-md` for buttons, inputs and panels; `radius-sm` for zone cells and tags; `radius-lg` only for dialogs and briefing sheets; `radius-pill` for status pills.
- Borders, not shadows. `shadow-overlay` is only for things floating over the map (popovers, dialogs, the attention banner).
- Controls: `control-md` (40px) by default, `control-sm` (32px) in dense tables, `control-lg` (48px) on tablets and for Escalate.

### Layout

- The command centre is a grid of `Panel`s on `surface`, `SystemBanner` always on top, minimum 1366×768. The map gets the largest panel.
- The Checkpoint App and pilot views are single-column, `control-lg` throughout, readable in sunlight (use the light theme outdoors).
- Full-screen radio scripts and briefings use `radius-lg`, `space-7` margins and `text-script`.

### Motion

No decorative motion. State changes are instant. Respect `prefers-reduced-motion` everywhere.

## Iconography

- Icons come from Lucide (ISC licence): 24px grid, 2px stroke, round caps, `currentColor`. Use them at 14px in pills, 16px in buttons, 18–20px in banners and large buttons.
- The library ships only the icons the product uses, through the `Icon` component (`check`, `warning`, `alert`, `stale`, `unknown`, `noFly`, `drone`, `radio`, `offline`, `sync`, `battery`, `users`, `checkpoint`, `route`, `eye`, `siren`, `x`, `tick`, `mapPin`, `info`, `timer`, `crosshair`, `footprints`, `failed`).
- **Substitution:** Lucide has no drone glyph, so `drone` uses Lucide's `radar`. Replace it if a licensed drone icon is chosen.
- An icon next to text is decorative (`aria-hidden`). An icon on its own needs a `label`.
- No logo exists yet. Set the product name in `text-display`, using the `display` family, in `ink` or `on-brand`.

## Status at a glance

| State | Component | Look | Word |
|---|---|---|---|
| Clear | `StatusPill status="clear"` | Blue tint, check icon | Clear |
| Warning | `status="warning"` | Amber tint, triangle | Warning / Count mismatch |
| Alert | `status="alert"` | Solid vermilion, circle-alert | Alert |
| Stale | `status="stale"` | Hatched rose, clock | No confirmation |
| Unknown | `status="unknown"` | Dashed grey outline, question mark | Unknown |
| No-fly | `status="aerial_unavailable"` | Striped slate, ban | No-fly |

## Accessibility

- Every text pair meets WCAG 4.5:1 in both themes. Borders, focus rings and status marks meet 3:1.
- Every control is reachable by keyboard and shows the `focus` ring.
- `SystemBanner` is a live `status` region. `ConfidenceMeter` is a `meter` with its value as a number beside it.
- Touch targets on tablets are `control-lg` (48px).

## Using the system in code

The source is `packages/ui` in the Trekker Tracker repository. Apps import components from `@trekker-tracker/ui`, and load `src/tokens.css` (generated from `tokens.json`) and `src/styles.css`. Set `data-theme="light"` or `"dark"` on `<html>`, or leave it unset to follow the device setting. Fonts are served from the app's own `fonts/` folder.

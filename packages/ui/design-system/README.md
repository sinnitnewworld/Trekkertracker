Trekker Tracker shows a control room whether everyone on a trekking route is safe. It runs on a laptop in the control room, on tablets and on phones in the field. It must be readable at a glance by anyone, including someone using it for the first time.

## The four rules

1. **Use the colours everyone already knows.** Green `status-ok` means all clear. Amber `status-warning` means needs attention soon. Red `status-alert` means act now. Grey `status-neutral` means no information.
2. **Never rely on colour alone.** Every status shows an icon and a word as well (`StatusBadge`), so it works for colour-blind people and in sunlight.
3. **"Not checked" is never shown as "all clear".** Grey "Not checked" and amber "Check overdue" exist so a gap in information is always visible.
4. **Red is only for things that need action now:** open alerts, incidents and the Escalate button. It is never used for decoration.

## Status colours at a glance

| What it means | Colour | Icon | Word | Component |
|---|---|---|---|---|
| Zone checked, everyone where expected | Green (`status-ok`) | Check | All clear | `StatusBadge status="clear"` |
| Something to look at soon | Amber (`status-warning`) | Triangle | Needs attention | `status="warning"` |
| Zone not checked within its time | Amber (`status-warning`) | Clock | Check overdue | `status="stale"` |
| Act now | Red (`status-alert`), solid | Alert circle | Alert | `status="alert"` |
| Not checked yet today | Grey (`status-neutral`) | Dashed circle | Not checked | `status="unknown"` |
| No drone check possible (no-fly order, weather or night) | Grey (`status-neutral`) | Ban | No drone check, or the reason: No-fly / Weather / Night | `status="aerial_unavailable"` |

Text in a status colour sits on its matching `-tint` background, or on `surface-raised`. Text on a solid status colour uses the matching `on-…` token.

## Writing

Write like a calm, experienced radio operator: short, plain and specific.

- **Plain words.** "Look again", not "Re-inspect". "Team told", not "Team notified". "Not checked", not "Unknown".
- **Say what was seen.** "One person 82 m off the trail, not moving for 11 minutes." Not "Anomaly detected".
- **Sentence case everywhere.** "Zones along the route", not "ZONES ALONG THE ROUTE".
- **Buttons say what happens.** "Start patrol", "Escalate", "I have read this out".
- **Errors say how to fix it.** "Looks like a name and phone number. Enter the booking reference only."
- **No emoji, no exclamation marks, no jokes.**
- **Never name people.** The system holds no personal data. Use the group (G-12), the trekker code (T-1847) or a description ("red jacket").
- **Formats:**
  - Distance: `82 m`, `7.4 km`.
  - Time: 24-hour, `10:58`. Durations: `11 min`.
  - Counts: `96 of 100`.
  - Coordinates in decimal degrees: `13.2123, 75.2551` (5 decimal places in radio messages).

## Look and feel

- **Calm by default.** White cards (`surface-raised`) on a light grey page (`surface`), thin `border` lines and a barely visible `shadow-card`. Colour appears only where there is a status.
- **Brand colour.** Mountain blue (`brand`) is for buttons, links and the selected menu item. It never means a status.
- **Type.** One family, Noto Sans (`sans`), for everything. Noto Sans Mono (`mono`) is used only for codes and coordinates (`text-data`). Noto has matching Kannada and Hindi fonts, so the app can be translated without changing its look.
  - Page title: `text-display`. Card titles: `text-heading`. Text: `text-body`. Captions: `text-small`. Big numbers: `text-number`.
- **Spacing.** A 4px scale (`space-1` to `space-6`). Cards have `space-4` padding and `space-4` gaps.
- **Corners.** `radius-md` (8px) for cards, buttons and inputs; `radius-sm` for badges; `radius-lg` for dialogs.
- **Dark mode.** Every colour has a dark value for night operations. Set `data-theme="dark"`, or follow the device setting.

## Screens on every device

The layout follows the usual breakpoints:

| Device | Width | Navigation | Grid |
|---|---|---|---|
| Phone | under 640px | Bottom tab bar, 5 items | One column |
| Tablet | 640–1023px | Icon rail on the left | Summary numbers three across, other cards full width |
| Desktop | 1024px and up | Side menu | 12 columns: cards span a third, a half, two thirds or the full width |

- Use `AppShell` for the frame, `DashboardGrid` and `Card` for the content, and `MetricCard` for the summary numbers.
- On touch screens every button, input and menu item is at least 44px (`control-touch`).
- The page never scrolls sideways. Long rows (like zones) wrap instead.

## Loading, empty and offline

- **Loading:** show a `Skeleton` in the shape of what is coming (`Card loading`), never a blank card or a spinner over the whole page. Buttons that start an action show a spinner (`Button loading`).
- **Empty:** show an `EmptyState` that says what is missing and what to do ("No drone in the air", with a Start patrol button).
- **Offline:** `SystemBanner` is always at the top of the page. It says in plain words whether everything is working and how much is waiting to sync.
- **Fast on weak connections:** fonts and icons ship with the app (no internet needed). The component bundle is under 30 KB before compression.

## Icons

Icons come from Lucide (ISC licence): outline style, 2px stroke, in the text colour. Use 14px in badges, 16px in buttons and 20px in navigation.

There is no drone icon in Lucide, so `drone` uses Lucide's radar icon for now. There is no logo yet, so the product name is set in `text-heading`.

## Accessibility

- All text meets WCAG AA contrast (4.5:1) in light and dark mode. Borders, focus rings and icons meet 3:1. An automated check runs on every token change.
- Every control works with a keyboard and shows a blue `focus` outline.
- Animations (skeleton shimmer, spinner) stop when the device asks for reduced motion.

## Using it in code

The source is `packages/ui` in the Trekker Tracker repository. Import components from `@trekker-tracker/ui`, and load `src/tokens.css` and `src/styles.css`. Change colours and sizes only in `tokens.json`.

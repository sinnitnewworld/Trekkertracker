# @trekker-tracker/ui

Design tokens and React components for every Trekker Tracker interface: the command-centre dashboard, Checkpoint App, Tracker App, pilot view and replica.

- **Brand book and component guidelines:** [`design-system/README.md`](design-system/README.md) and `design-system/components/<Name>/README.md`
- **Published design system** (live previews of every component, both themes): https://claude.ai/artifact/Lqu4mbG1rojEPXGH2GbyPk

## What's inside

| Path | What |
|---|---|
| `src/tokens.json` | **Single source of truth** for colours (light + dark), type, spacing, radii, control sizes, shadow |
| `src/tokens.css` | Generated from `tokens.json` (`npm run tokens`). Never edit by hand. |
| `src/styles.css` | Component styles; every value is a token |
| `src/components.tsx` | 18 components. Layout: AppShell, DashboardGrid, Card, MetricCard. Status: SystemBanner, StatusBadge, Badge, ZoneStrip. Safety: AlertCard, ConfidenceMeter, IncidentTimeline, RadioScript, ReadinessChecklist. Actions: Button, TextField. Feedback: Skeleton, EmptyState, Icon |
| `src/icons.ts` | Generated Lucide icon subset (`node scripts/build-icons.mjs`) |
| `fonts/` | Noto Sans and Noto Sans Mono, self-hosted (SIL OFL) for offline use |
| `design-system/` | Brand book, component guidelines, previews, cover and the example Overview screen (`examples/dashboard.js`) |

## Breakpoints

Phone under 640px (bottom tab bar, one column) · tablet 640–1023px (icon rail, cards stack) · desktop 1024px and up (side menu, 12-column grid). On touch screens every control is at least 44px.

## Use in an app

```tsx
import '@trekker-tracker/ui/src/tokens.css';
import '@trekker-tracker/ui/src/styles.css';
import { AppShell, DashboardGrid, MetricCard, StatusBadge } from '@trekker-tracker/ui';

<html data-theme="light">  {/* or "dark", or omit to follow the device */}
<StatusBadge status="stale" />   {/* amber, clock icon, "Check overdue" */}
```

## Scripts

| Command | Does |
|---|---|
| `npm run tokens` | Regenerate `src/tokens.css` |
| `npm run fonts` | Copy font files from `@fontsource` into `fonts/` |
| `npm run build` | Tokens + browser bundle (`dist/bundle.js`, `window.TT`) |
| `npm run typecheck` | TypeScript check |
| `node scripts/check-contrast.mjs` | WCAG contrast check of every token pair in both themes (fails the build on any miss) |
| `node scripts/build-design-system.mjs <out> <index.d.ts>` | Assemble the published design system's files |

## Rules
- Change a colour, size or font in `tokens.json` only, then run `npm run tokens` and the contrast check.
- No runtime requests to the internet: fonts and icons ship with the app (the field station works offline).

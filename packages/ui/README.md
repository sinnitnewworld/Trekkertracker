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
| `src/components.tsx` | 14 components: Icon, Button, TextField, StatusPill, SeverityTag, ZoneStrip, ConfidenceMeter, SystemBanner, Panel, StatTile, AlertCard, IncidentTimeline, RadioScript, ReadinessChecklist |
| `src/icons.ts` | Generated Lucide icon subset (`node scripts/build-icons.mjs`) |
| `fonts/` | Self-hosted fonts (SIL OFL) for offline use |
| `design-system/` | Brand book, component guidelines, previews and cover for the published design system |

## Use in an app

```tsx
import '@trekker-tracker/ui/src/tokens.css';
import '@trekker-tracker/ui/src/styles.css';
import { StatusPill, AlertCard, ZoneStrip } from '@trekker-tracker/ui';

<html data-theme="light">  {/* or "dark", or omit to follow the device */}
<StatusPill status="stale" />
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

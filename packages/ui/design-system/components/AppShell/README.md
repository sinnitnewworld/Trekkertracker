The frame of every operator screen: top bar with the product and route name, navigation, a system banner and the page content. It adapts to the device on its own.

## Props
- `site` (required): route and date, e.g. "Route A · 14 Dec 2026"
- `nav` (required): `{ id, label, icon, count? }[]`. Up to 6 items; phones show the first 5.
- `activeId`, `onNavigate(id)`
- `banner`: usually a `SystemBanner`
- `actions`: top-bar buttons on the right
- `children`: the page

## How it adapts
- Desktop (1024px and up): side menu with labels.
- Tablet (640–1023px): narrow icon rail with short labels.
- Phone (under 640px): tab bar fixed to the bottom of the screen.

## Do
- Keep the most used pages first: Overview, Map, Alerts.
- Show the open-alert count on Alerts.

## Don't
- Don't add more than 6 navigation items.

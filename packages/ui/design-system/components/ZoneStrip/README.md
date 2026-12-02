The route as a row of zones from start to finish. Each cell shows its status pattern, its label and people seen against people expected. It is the fastest way to see where attention is needed.

## Props
- `zones`: `{ id, label, status, seen?, expected? }[]` in route order
- `selectedId`: the zone shown in detail
- `onSelect(id)`: called when a cell is clicked

## Do
- Show every zone, including ones with nobody expected (`0/0`).
- Keep labels short (`Z4`, `CP2`).
- Link selection to the map and the zone's checks.

## Don't
- Don't hide stale or unknown zones to save space. The strip scrolls sideways instead.

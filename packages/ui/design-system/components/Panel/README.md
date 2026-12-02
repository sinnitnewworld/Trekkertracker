The frame for every dashboard region: map, video, zones, treks, alerts, drones, sync. A sunken title bar with an uppercase label, optional actions on the right, and a body.

## Props
- `title` (required)
- `actions`: a count, `StatusPill` or ghost `Button`s
- `flush`: removes body padding for tables and lists
- `children`

## Do
- Use one panel per region and let the layout grid size them.

## Don't
- Don't nest panels. Don't add shadows to panels.

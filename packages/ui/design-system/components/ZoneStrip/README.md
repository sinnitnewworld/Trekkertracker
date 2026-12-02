Every zone of the route in order, with its status and how many people were seen against how many are expected. The quickest way to see where to look. Wraps onto more rows on small screens.

## Props
- `zones`: `{ id, label, status, seen?, expected? }[]` in route order
- `selectedId`, `onSelect(id)`

## Do
- Show every zone, including zones where nobody is expected.
- Link the selected zone to the map.

## Don't
- Don't hide zones that are Not checked or Check overdue.

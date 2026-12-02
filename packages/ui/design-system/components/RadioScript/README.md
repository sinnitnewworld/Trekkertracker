The message the operator reads over handheld radio after escalating. Large type, location set apart and selectable, and a button to confirm it was read out (which moves the incident to Team notified).

## Props
- `incidentId`, `lines`, `coords` (required)
- `grid`: site grid reference
- `readOut`, `onReadOut`

## Do
- Write lines in the order they're spoken: who, what, where, landmark, what to look for.
- Give coordinates to 5 decimal places.

## Don't
- Don't include booking references or any personal detail.
- Don't shrink the text to fit. Scroll instead.

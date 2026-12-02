Shows the status of a zone, group or item with a colour, an icon and a word: green all clear, amber needs attention, red alert, grey no information.

## Props
- `status`: `clear` | `warning` | `stale` | `alert` | `unknown` | `aerial_unavailable`
- `label`: a more specific word, e.g. "Count mismatch", "Late 18 min", or the reason a drone check isn't possible: "No-fly", "Weather", "Night"

## Do
- Use `stale` (Check overdue) when a zone hasn't been checked in time.
- Use `unknown` (Not checked) before the first check of the day.

## Don't
- Don't show All clear just because nothing was detected. All clear needs a recent check.

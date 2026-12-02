Shows a zone or item status as icon, word and colour together. The six states come from the zone status model.

## Props
- `status`: `clear` | `warning` | `alert` | `stale` | `unknown` | `aerial_unavailable`
- `label`: optional shorter or more specific word, e.g. "Count mismatch", "Overdue 18 min"

## Do
- Use `stale` (hatched, "No confirmation") when a zone hasn't been checked within its interval.
- Use `unknown` (dashed) before the first check of the day.
- Keep custom labels to three words.

## Don't
- Don't show a zone as `clear` because nothing was detected. Clear needs a fresh check with good coverage.
- Don't recolour pills or use them as decoration.

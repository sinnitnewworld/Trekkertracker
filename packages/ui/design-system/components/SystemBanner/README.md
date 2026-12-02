The always-visible strip at the top of the dashboard. It shows the site's degradation level (L0 full operation to L4 manual procedure), why, and the sync state.

## Props
- `level`: `L0` | `L1` | `L2` | `L3` | `L4`
- `reasons`: short strings, e.g. "Drone video lost 40 s"
- `sync`: `{ online, queued, oldestMin? }`

## Do
- Keep it at the top of every operator screen.
- Show the reason in the operator's words.

## Don't
- Don't hide the banner at L0. "Full operation" is information too.

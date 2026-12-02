The line at the top of every screen that says, in plain words, whether the system is fully working and whether data is waiting to sync.

## Props
- `level`: `L0` all working · `L1` no internet · `L2` drone view limited · `L3` no drone · `L4` system down
- `reasons`: short reasons, e.g. "Internet lost at 10:41"
- `sync`: `{ online, queued, oldestMin? }`

## Do
- Keep it on every operator screen, even when everything works.

## Don't
- Don't use technical terms in reasons. Say "Internet lost", not "Uplink timeout".

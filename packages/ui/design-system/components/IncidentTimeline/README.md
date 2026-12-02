The progress of an incident, step by step: Opened, Team told, On the way, Arrived, Resolved. Each done step shows when and how.

## Props
- `steps`: `{ label, at?, by?, note?, state: 'done' | 'current' | 'pending' }[]`

## Do
- Record how each step happened (radio, SMS, in person).

## Don't
- Don't hide the steps still to come.

## Labels and system states
The screen uses plain words; the API and database use state names (TRD §9.3): Opened = `open`, Team told = `team_notified`, On the way = `en_route`, Arrived = `on_scene`, Resolved = `resolved`, False alarm = `false_alarm`.

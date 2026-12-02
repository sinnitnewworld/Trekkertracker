Shows an incident's progress through Open, Team notified, En route, On scene and Resolved, with who moved it and when.

## Props
- `steps`: `{ label, at?, by?, note?, state: 'done' | 'current' | 'pending' }[]`

## Do
- Record who made each move (operator, radio, SMS).
- Show False alarm as a final step with its note when it applies.

## Don't
- Don't skip steps visually. Pending steps stay visible.

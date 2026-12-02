A single number with its label, optionally against an expected value and with a status. Use for counts that the operator checks repeatedly.

## Props
- `label`, `value` (required)
- `expected`: shown as "/ expected"
- `status`: a `StatusPill` in the corner
- `caption`: one line of context

## Do
- Show numbers against what's expected: "96 / 100 on trail".

## Don't
- Don't use stat tiles for numbers that don't need attention.

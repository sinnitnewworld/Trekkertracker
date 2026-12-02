The checklist before a trek starts. Each item is Ready, Check or Must fix. Any "Must fix" item stops the trek from starting.

## Props
- `items`: `{ label, state: 'ok' | 'warn' | 'fail', detail? }[]`

## Do
- Give the detail needed to fix it: "Clock is 94 seconds fast".

## Don't
- Don't allow Start trek while an item says Must fix.
